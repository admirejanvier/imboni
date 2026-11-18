"""Phase 4: citizen & household registry. All people here are synthetic."""
import datetime

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.audit.models import DataAccessLog
from apps.registry import services
from apps.registry.models import (
    Citizen,
    CitizenIdentifier,
    DuplicateCandidate,
    Household,
    HouseholdMembership,
    RecordCorrection,
    ResidencyRecord,
)

from .conftest import PURPOSE

pytestmark = pytest.mark.django_db
NID = "1199080012345678"
CITIZENS = "/api/v1/registry/citizens/"


@pytest.fixture
def v1(geo):
    return geo.villages[(1, 1, 1)]


@pytest.fixture
def v2(geo):
    return geo.villages[(1, 1, 2)]  # sibling village, same cell


# --- registration & identifiers --------------------------------------------------------
def test_register_creates_residency_and_masks_identifier(roles, v1, officer, api):
    leader = officer("village_leader", v1)
    api.force_authenticate(leader)
    response = api.post(CITIZENS, {
        "village_code": v1.code, "given_name": "Aline", "family_name": "Synthetic", "sex": "female",
        "date_of_birth": "1990-05-01", "identifiers": [{"id_type": "national_id", "value": NID}],
        "contacts": [{"kind": "phone", "value": "0788000001"}],
    }, format="json")
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["identifiers"][0]["value"] == "••••••••••••5678"  # village leader sees masked ID
    assert body["contacts"][0]["value"] == "+250788000001"
    citizen = Citizen.objects.get(public_id=body["id"])
    assert ResidencyRecord.objects.filter(citizen=citizen, end_date__isnull=True, village=v1).exists()


def test_sector_executive_sees_full_identifier(roles, geo, v1, officer, make_citizen, api):
    make_citizen(v1, identifiers=[{"id_type": "national_id", "value": NID}])
    api.force_authenticate(officer("sector_executive", geo.sectors[1]))
    results = api.get(CITIZENS, **PURPOSE).json()["results"]
    assert results[0]["identifiers"][0]["value"] == NID


def test_identifier_must_be_unique_and_valid(v1, make_citizen):
    make_citizen(v1, identifiers=[{"id_type": "national_id", "value": NID}])
    with pytest.raises(ValidationError):
        make_citizen(v1, identifiers=[{"id_type": "national_id", "value": "1199 0800 1234 5678"}])
    with pytest.raises(ValidationError):
        make_citizen(v1, identifiers=[{"id_type": "national_id", "value": "12345"}])
    with pytest.raises(IntegrityError), transaction.atomic():
        CitizenIdentifier.objects.create(citizen=Citizen.objects.first(), id_type="national_id", value=NID)


def test_registration_outside_scope_is_denied(roles, v1, v2, officer):
    leader = officer("village_leader", v1)
    with pytest.raises(PermissionDenied):
        services.register_citizen(actor=leader, village=v2, given_name="X", family_name="Y")


# --- scope, purpose and data-access logging ----------------------------------------------
def test_village_leader_sees_only_own_village(roles, v1, v2, officer, make_citizen, api):
    mine = make_citizen(v1)
    make_citizen(v2)
    api.force_authenticate(officer("village_leader", v1))
    results = api.get(CITIZENS, **PURPOSE).json()["results"]
    assert [r["id"] for r in results] == [str(mine.public_id)]


def test_detail_outside_scope_is_404(roles, v1, v2, officer, make_citizen, api):
    other = make_citizen(v2)
    api.force_authenticate(officer("village_leader", v1))
    assert api.get(f"{CITIZENS}{other.public_id}/", **PURPOSE).status_code == 404


def test_reading_personal_data_requires_purpose_and_is_logged(roles, v1, officer, make_citizen, api):
    citizen = make_citizen(v1)
    leader = officer("village_leader", v1)
    api.force_authenticate(leader)
    assert api.get(CITIZENS).status_code == 400  # no purpose
    assert api.get(f"{CITIZENS}{citizen.public_id}/", HTTP_X_IMBONI_PURPOSE="curiosity").status_code == 400
    assert api.get(f"{CITIZENS}{citizen.public_id}/", **PURPOSE).status_code == 200
    log = DataAccessLog.objects.get(actor=leader, action="view")
    assert log.purpose == "service_delivery"
    assert log.record_ids == [str(citizen.public_id)]


def test_technical_and_national_admins_cannot_read_citizens(roles, v1, officer, make_citizen, api):
    make_citizen(v1)
    for role in ("technical_administrator", "national_administrator"):
        api.force_authenticate(officer(role))
        assert api.get(CITIZENS, **PURPOSE).status_code == 403, role


def test_search_by_name_and_identifier(roles, v1, officer, make_citizen, api):
    a = make_citizen(v1, given_name="Mukamana", family_name="Synthetic",
                     identifiers=[{"id_type": "national_id", "value": NID}])
    make_citizen(v1, given_name="Habimana", family_name="Synthetic")
    api.force_authenticate(officer("village_leader", v1))
    by_name = api.get(CITIZENS, {"search": "mukamána"}, **PURPOSE).json()["results"]
    by_id = api.get(CITIZENS, {"search": NID}, **PURPOSE).json()["results"]
    assert [r["id"] for r in by_name] == [str(a.public_id)]
    assert [r["id"] for r in by_id] == [str(a.public_id)]


# --- households ---------------------------------------------------------------------------
def test_household_rules(roles, v1, v2, officer, make_citizen):
    leader = officer("village_leader", v1)
    head, child, outsider = make_citizen(v1), make_citizen(v1), make_citizen(v2)
    hh = services.create_household(actor=leader, village=v1, head=head)
    services.add_member(actor=leader, household=hh, citizen=child, relationship="child")
    assert hh.head == head

    with pytest.raises(ValidationError):  # already in a household
        services.add_member(actor=leader, household=hh, citizen=child, relationship="child")
    with pytest.raises(ValidationError):  # lives in another village
        services.add_member(actor=leader, household=hh, citizen=outsider, relationship="other_relative")
    with pytest.raises(ValidationError):  # head cannot leave while others remain
        services.end_membership(actor=leader, membership=head.active_membership, reason="left")


def test_database_allows_only_one_active_head(roles, v1, make_citizen):
    a, b = make_citizen(v1), make_citizen(v1)
    hh = services.create_household(actor=None, village=v1, head=a)
    with pytest.raises(IntegrityError), transaction.atomic():
        HouseholdMembership.objects.create(household=hh, citizen=b, relationship="head")


def test_change_head_preserves_history(roles, v1, officer, make_citizen):
    leader = officer("village_leader", v1)
    mother, son = make_citizen(v1), make_citizen(v1)
    hh = services.create_household(actor=leader, village=v1, head=mother)
    services.add_member(actor=leader, household=hh, citizen=son, relationship="child")
    services.change_head(actor=leader, household=hh, new_head=son, former_head_relationship="parent")
    assert hh.head == son
    assert mother.active_membership.relationship == "parent"
    assert hh.memberships.count() == 4  # two ended + two new


def test_last_member_leaving_dissolves_household(roles, v1, make_citizen):
    solo = make_citizen(v1)
    hh = services.create_household(actor=None, village=v1, head=solo)
    services.end_membership(actor=None, membership=solo.active_membership, reason="Moved abroad")
    hh.refresh_from_db()
    assert hh.status == Household.Status.DISSOLVED


# --- residency ------------------------------------------------------------------------------
def test_move_is_recorded_by_current_village_authority(roles, geo, v1, officer, make_citizen):
    citizen = make_citizen(v1)
    destination = geo.village_b
    destination_leader = officer("village_leader", destination)
    with pytest.raises(PermissionDenied):  # cannot pull someone in from elsewhere
        services.move_citizen(actor=destination_leader, citizen=citizen, new_village=destination, reason="x")

    services.move_citizen(actor=officer("village_leader", v1), citizen=citizen, new_village=destination,
                          reason="Relocated for work")
    citizen.refresh_from_db()
    assert citizen.village == destination
    history = list(citizen.residency_history.order_by("start_date", "id"))
    assert [r.village for r in history] == [v1, destination]
    assert history[0].end_date is not None and history[1].end_date is None


def test_move_household_moves_all_members(roles, geo, v1, make_citizen):
    a, b = make_citizen(v1), make_citizen(v1)
    hh = services.create_household(actor=None, village=v1, head=a)
    services.add_member(actor=None, household=hh, citizen=b, relationship="spouse")
    services.move_household(actor=None, household=hh, new_village=geo.village_b, reason="New house")
    assert set(Citizen.objects.filter(pk__in=[a.pk, b.pk]).values_list("village", flat=True)) == {geo.village_b.pk}


# --- verification & corrections ----------------------------------------------------------
def test_verification_requires_cell_level(roles, geo, v1, officer, make_citizen):
    citizen = make_citizen(v1)
    with pytest.raises(PermissionDenied):
        services.record_verification(actor=officer("village_leader", v1), citizen=citizen,
                                     method="document_check", outcome="verified")
    services.record_verification(actor=officer("cell_executive", geo.cells[(1, 1)]), citizen=citizen,
                                 method="document_check", outcome="verified", reference="ID inspected")
    citizen.refresh_from_db()
    assert citizen.verification_status == "verified"


def test_correction_needs_a_second_person(roles, geo, v1, officer, make_citizen):
    citizen = make_citizen(v1, given_name="Jeanne", date_of_birth=datetime.date(1990, 1, 1))
    cell_exec = officer("cell_executive", geo.cells[(1, 1)])
    correction = services.request_correction(actor=cell_exec, citizen=citizen, field_name="date_of_birth",
                                             new_value="1991-01-01", reason="Birth certificate shows 1991")
    with pytest.raises(PermissionDenied):  # same person cannot approve
        services.review_correction(actor=cell_exec, correction=correction, approve=True)

    other = officer("cell_executive", geo.cells[(1, 1)])
    services.review_correction(actor=other, correction=correction, approve=True)
    citizen.refresh_from_db()
    assert citizen.date_of_birth == datetime.date(1991, 1, 1)
    assert RecordCorrection.objects.get(pk=correction.pk).status == "approved"


def test_four_eyes_rule_enforced_by_database(roles, v1, make_user, make_citizen):
    user = make_user()
    c = RecordCorrection.objects.create(citizen=make_citizen(v1), field_name="given_name", new_value="X",
                                        reason="r", requested_by=user)
    with pytest.raises(IntegrityError), transaction.atomic():
        RecordCorrection.objects.filter(pk=c.pk).update(reviewed_by=user)


def test_stale_correction_is_rejected(roles, geo, v1, officer, make_citizen):
    citizen = make_citizen(v1, given_name="Eric")
    a, b = officer("cell_executive", geo.cells[(1, 1)]), officer("cell_executive", geo.cells[(1, 1)])
    first = services.request_correction(actor=a, citizen=citizen, field_name="given_name", new_value="Erick",
                                        reason="Spelling")
    second = services.request_correction(actor=a, citizen=citizen, field_name="given_name", new_value="Erik",
                                         reason="Spelling")
    services.review_correction(actor=b, correction=first, approve=True)
    with pytest.raises(ValidationError):
        services.review_correction(actor=b, correction=second, approve=True)


# --- duplicates ---------------------------------------------------------------------------------
def test_possible_duplicate_flagged_and_merged(roles, geo, v1, v2, officer, make_citizen):
    dob = datetime.date(1985, 3, 3)
    a = make_citizen(v1, given_name="Claudine", family_name="Uwase", sex="female", date_of_birth=dob,
                     identifiers=[{"id_type": "national_id", "value": NID}])
    b = make_citizen(v2, given_name="Claudine", family_name="Uwase", sex="female", date_of_birth=dob)
    candidate = DuplicateCandidate.objects.get()
    assert {candidate.citizen_a, candidate.citizen_b} == {a, b}

    with pytest.raises(PermissionDenied):
        services.resolve_duplicate(actor=officer("cell_executive", geo.cells[(1, 1)]), candidate=candidate,
                                   is_duplicate=True, keep=a)
    sector = officer("sector_executive", geo.sectors[1])
    services.resolve_duplicate(actor=sector, candidate=candidate, is_duplicate=True, keep=b)
    a.refresh_from_db()
    assert a.status == "merged" and a.merged_into == b
    assert b.identifiers.filter(normalised_value=NID).exists()


def test_different_people_not_flagged(v1, make_citizen):
    make_citizen(v1, given_name="Patrick", family_name="Nkurunziza", date_of_birth=datetime.date(1980, 1, 1))
    make_citizen(v1, given_name="Diane", family_name="Mukeshimana", date_of_birth=datetime.date(1980, 1, 1))
    assert DuplicateCandidate.objects.count() == 0


# --- API: households and corrections -------------------------------------------------------------
def test_household_api_flow(roles, v1, officer, make_citizen, api):
    head, child = make_citizen(v1), make_citizen(v1)
    api.force_authenticate(officer("village_leader", v1))
    created = api.post("/api/v1/registry/households/",
                       {"village_code": v1.code, "head": str(head.public_id)}, format="json")
    assert created.status_code == 201, created.json()
    hh_id = created.json()["id"]
    added = api.post(f"/api/v1/registry/households/{hh_id}/members/",
                     {"citizen": str(child.public_id), "relationship": "child"}, format="json")
    assert added.status_code == 200
    assert added.json()["member_count"] == 2
    detail = api.get(f"/api/v1/registry/households/{hh_id}/", HTTP_X_IMBONI_PURPOSE="household_management")
    assert {m["relationship"] for m in detail.json()["members"]} == {"head", "child"}


def test_service_errors_become_clean_400s(roles, v1, officer, make_citizen, api):
    citizen = make_citizen(v1)
    services.create_household(actor=None, village=v1, head=citizen)
    api.force_authenticate(officer("village_leader", v1))
    response = api.post("/api/v1/registry/households/",
                        {"village_code": v1.code, "head": str(citizen.public_id)}, format="json")
    assert response.status_code == 400
    assert "already belongs" in str(response.json())
