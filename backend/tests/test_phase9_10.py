"""Phase 9 (citizen portal, offline sync) and Phase 10 (reports)."""
import uuid

import pytest

from apps.accounts.models import User
from apps.services.bootstrap import bootstrap_services

from .conftest import PASSWORD, PURPOSE

pytestmark = pytest.mark.django_db
NID = "1199080099990001"


@pytest.fixture
def ctx(roles, geo, officer, make_citizen):
    bootstrap_services()
    village = geo.villages[(1, 1, 1)]
    return dict(
        geo=geo, village=village,
        citizen=make_citizen(village, given_name="Aline", date_of_birth="1992-02-02",
                             identifiers=[{"id_type": "national_id", "value": NID}]),
        neighbour=make_citizen(village, given_name="Neighbour"),
        leader=officer("village_leader", village),
        other_leader=officer("village_leader", geo.village_b),
    )


def register(api, village, **over):
    data = {"username": "aline.s", "password": "a-long-synthetic-pass", "phone": "0788000099",
            "national_id": NID, "given_name": "Aline", "family_name": "Testperson",
            "date_of_birth": "1992-02-02", "village_code": village.code, **over}
    return api.post("/api/v1/portal/register/", data, format="json")


def link(ctx, api):
    assert register(api, ctx["village"]).status_code == 201
    user = User.objects.get(username="aline.s")
    api.force_authenticate(ctx["leader"])
    req_id = api.get("/api/v1/portal/link-requests/").json()["results"][0]["id"]
    r = api.post(f"/api/v1/portal/link-requests/{req_id}/review/",
                 {"approve": True, "citizen": str(ctx["citizen"].public_id), "identity_confirmed_in_person": True},
                 format="json")
    assert r.status_code == 200, r.json()
    api.force_authenticate(user)
    return user


# --- registration and linking ----------------------------------------------------------------------------
def test_registration_does_not_grant_access_until_linked(ctx, api):
    assert register(api, ctx["village"]).status_code == 201
    user = User.objects.get(username="aline.s")
    assert user.account_type == "citizen" and not user.is_staff
    api.force_authenticate(user)
    assert api.get("/api/v1/portal/me/").json()["linked"] is False
    assert api.get("/api/v1/portal/requests/").status_code == 403


def test_link_requires_in_person_confirmation_and_matching_id(ctx, api):
    register(api, ctx["village"])
    api.force_authenticate(ctx["leader"])
    req_id = api.get("/api/v1/portal/link-requests/").json()["results"][0]["id"]
    url = f"/api/v1/portal/link-requests/{req_id}/review/"
    no_confirm = api.post(url, {"approve": True, "citizen": str(ctx["citizen"].public_id)}, format="json")
    assert no_confirm.status_code == 400
    wrong_person = api.post(url, {"approve": True, "citizen": str(ctx["neighbour"].public_id),
                                  "identity_confirmed_in_person": True}, format="json")
    assert wrong_person.status_code == 400  # national ID does not match
    api.force_authenticate(ctx["other_leader"])
    assert api.get("/api/v1/portal/link-requests/").json()["count"] == 0  # other village cannot see it


def test_staff_endpoints_closed_to_citizens(ctx, api):
    link(ctx, api)
    for url in ("/api/v1/registry/citizens/", "/api/v1/services/requests/", "/api/v1/cases/",
                "/api/v1/reports/summary/", "/api/v1/audit/logs/"):
        assert api.get(url, **PURPOSE).status_code == 403, url


# --- self-service ---------------------------------------------------------------------------------------------
def test_citizen_sees_own_record_and_limited_household(ctx, api):
    from apps.registry.services import add_member, create_household

    hh = create_household(actor=None, village=ctx["village"], head=ctx["citizen"])
    add_member(actor=None, household=hh, citizen=ctx["neighbour"], relationship="sibling")
    link(ctx, api)
    me = api.get("/api/v1/portal/me/").json()
    assert me["linked"] and me["identifiers"][0]["value"] == NID
    members = api.get("/api/v1/portal/household/").json()["household"]["members"]
    assert {m["relationship"] for m in members} == {"head", "sibling"}
    assert all(set(m) == {"full_name", "relationship"} for m in members)  # no DOB or IDs of others


def test_citizen_applies_tracks_and_cannot_see_others(ctx, api, geo, officer):
    from apps.services.services import submit_request
    from apps.services.models import ServiceType

    other_req, _ = submit_request(actor=ctx["leader"], applicant=ctx["neighbour"],
                                  service_type=ServiceType.objects.get(code="demo-residence-confirmation"),
                                  form_data={"purpose": "x"})
    link(ctx, api)
    r = api.post("/api/v1/portal/requests/", {"service_type": "demo-residence-confirmation",
                                              "form_data": {"purpose": "School registration"}}, format="json")
    assert r.status_code == 201, r.json()
    listed = api.get("/api/v1/portal/requests/").json()["results"]
    assert [x["id"] for x in listed] == [r.json()["id"]]
    assert api.get(f"/api/v1/portal/requests/{other_req.public_id}/").status_code == 404
    detail = api.get(f"/api/v1/portal/requests/{r.json()['id']}/").json()
    assert detail["history"][0]["action"] == "submit"
    assert api.post(f"/api/v1/portal/requests/{r.json()['id']}/cancel/", {}, format="json").json()["status"] == \
        "cancelled"


def test_office_only_service_refused_on_portal(ctx, api):
    link(ctx, api)
    r = api.post("/api/v1/portal/requests/", {"service_type": "demo-social-support-referral",
                                              "form_data": {"situation": "x"}}, format="json")
    assert r.status_code == 400


def test_citizen_complaint_hides_internal_notes(ctx, api):
    from apps.cases import services as cases
    from apps.cases.models import Case

    link(ctx, api)
    created = api.post("/api/v1/portal/cases/", {"case_type": "complaint", "title": "Slow service",
                                                 "description": "Waited 3 weeks"}, format="json")
    assert created.status_code == 201, created.json()
    case = Case.objects.get(public_id=created.json()["id"])
    cases.add_note(actor=ctx["leader"], case=case, body="SECRET internal remark")
    cases.add_note(actor=ctx["leader"], case=case, body="We will call you", is_internal=False)
    timeline = api.get(f"/api/v1/portal/cases/{case.public_id}/").json()["timeline"]
    text = str(timeline)
    assert "SECRET" not in text and "We will call you" in text


def test_offline_sync_is_idempotent_and_reportable(ctx, api):
    link(ctx, api)
    ref = str(uuid.uuid4())
    body = {"service_type": "demo-residence-confirmation", "form_data": {"purpose": "x"}, "client_reference": ref}
    first = api.post("/api/v1/portal/requests/", body, format="json")
    retry = api.post("/api/v1/portal/requests/", body, format="json")  # e.g. connection dropped, client retried
    assert first.status_code == 201 and retry.status_code == 200
    assert first.json()["id"] == retry.json()["id"]
    unknown = str(uuid.uuid4())
    status = api.get("/api/v1/portal/sync/status/", {"refs": f"{ref},{unknown}"}).json()
    assert status[ref]["received"] is True and status[unknown]["received"] is False


def test_citizen_sees_announcements_for_own_area(ctx, api, officer):
    from apps.notifications.services import publish_announcement

    sector_exec = officer("sector_executive", ctx["geo"].sectors[1])
    publish_announcement(actor=sector_exec, unit=ctx["geo"].sectors[1], title="Vaccination day", body="b")
    publish_announcement(actor=ctx["other_leader"], unit=ctx["geo"].village_b, title="Elsewhere", body="b")
    link(ctx, api)
    assert [a["title"] for a in api.get("/api/v1/portal/announcements/").json()] == ["Vaccination day"]


# --- reports ----------------------------------------------------------------------------------------------------
def test_reports_are_scoped_and_suppress_small_numbers(ctx, api, officer, make_citizen):
    for _ in range(6):
        make_citizen(ctx["village"], sex="female")
    api.force_authenticate(ctx["leader"])
    s = api.get("/api/v1/reports/summary/").json()
    assert s["area"]["code"] == ctx["village"].code
    assert s["population"]["residents"] == 8
    assert s["population"]["by_sex"]["unknown"] == "<5"  # 2 people: suppressed
    assert s["population"]["by_sex"]["female"] == 6
    assert "health_coverage_latest" not in s  # village leader lacks health.view

    assert api.get("/api/v1/reports/summary/", {"unit_code": ctx["geo"].village_b.code}).status_code == 403
    assert api.get("/api/v1/reports/breakdown.csv", {"unit_code": ctx["village"].code}).status_code == 403


def test_district_breakdown_and_csv_export(ctx, api, officer):
    district = officer("district_administrator", ctx["geo"].district_a)
    api.force_authenticate(district)
    rows = api.get("/api/v1/reports/breakdown/").json()["rows"]
    assert [r["code"] for r in rows] == ["9101", "9102"]
    csv = api.get("/api/v1/reports/breakdown.csv")
    assert csv.status_code == 200
    content = csv.content.decode()
    assert content.splitlines()[0].startswith("code,name,level,residents")
    assert "Aline" not in content  # aggregated only


def test_cell_officer_sees_health_aggregate(ctx, api, officer):
    from apps.health.services import record_manual_check

    cell = officer("cell_executive", ctx["geo"].cells[(1, 1)])
    record_manual_check(actor=cell, citizen=ctx["citizen"], coverage_period="2026-2027", receipt_seen=True,
                        receipt_reference="R-1")
    api.force_authenticate(cell)
    s = api.get("/api/v1/reports/summary/").json()
    assert s["health_coverage_latest"]["paid"] == "<5"
