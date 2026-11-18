"""Phase 8: sector modules and the integration framework."""
import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings

from apps.health import services as health
from apps.health.models import MutuelleVerification
from apps.infrastructure.models import InfrastructureAsset
from apps.integrations.models import IntegrationLog
from apps.integrations.providers import IntegrationProvider, IntegrationResult
from apps.registry.services import create_household
from apps.social.models import bootstrap_programmes

from .conftest import PURPOSE

pytestmark = pytest.mark.django_db
NID = "1199080012345678"


@pytest.fixture
def ctx(roles, geo, officer, make_citizen):
    village = geo.villages[(1, 1, 1)]
    return dict(
        geo=geo, village=village,
        citizen=make_citizen(village, identifiers=[{"id_type": "national_id", "value": NID}]),
        leader=officer("village_leader", village),
        cell=officer("cell_executive", geo.cells[(1, 1)]),
        cell2=officer("cell_executive", geo.cells[(1, 1)]),
        other_cell=officer("cell_executive", geo.cells[(1, 2)]),
    )


# --- Integration doubles (test-only; NOT real government APIs) -----------------------------------
class PaidProvider(IntegrationProvider):
    def perform(self, operation, payload):
        return IntegrationResult("success", {"status": "paid"}, external_reference="TEST-REF-1")


class UnpaidProvider(IntegrationProvider):
    def perform(self, operation, payload):
        return IntegrationResult("success", {"status": "unpaid"}, external_reference="TEST-REF-2")


class BrokenProvider(IntegrationProvider):
    def perform(self, operation, payload):
        raise TimeoutError("synthetic timeout")


class UnreferencedProvider(IntegrationProvider):
    def perform(self, operation, payload):
        return IntegrationResult("success", {"status": "unpaid"})  # no reference: not authoritative


# --- Health / Mutuelle (Workflow B) ------------------------------------------------------------------
def test_no_integration_means_unknown_never_unpaid(ctx):
    v = health.verify_via_integration(actor=ctx["cell"], citizen=ctx["citizen"], coverage_period="2026-2027")
    assert v.status == "unknown"
    assert "No approved Mutuelle integration" in v.explanation
    assert IntegrationLog.objects.get().status == "not_configured"


@pytest.mark.parametrize("provider,expected", [
    ("PaidProvider", "paid"), ("UnpaidProvider", "unpaid"),
    ("BrokenProvider", "unknown"), ("UnreferencedProvider", "unknown"),
])
def test_integration_outcomes(ctx, provider, expected):
    with override_settings(IMBONI_INTEGRATIONS={"mutuelle": f"tests.test_phase8_sectors.{provider}"}):
        v = health.verify_via_integration(actor=ctx["cell"], citizen=ctx["citizen"], coverage_period="2026-2027")
    assert v.status == expected
    log = IntegrationLog.objects.get()
    assert NID not in log.subject_hash and len(log.subject_hash) == 64  # identifier never stored in clear


def test_manual_check_without_receipt_is_unknown(ctx):
    v = health.record_manual_check(actor=ctx["cell"], citizen=ctx["citizen"], coverage_period="2026-2027",
                                   receipt_seen=False)
    assert v.status == "unknown"
    v = health.record_manual_check(actor=ctx["cell"], citizen=ctx["citizen"], coverage_period="2026-2027",
                                   receipt_seen=True, receipt_reference="RCPT-77")
    assert v.status == "paid"


def test_database_refuses_unpaid_without_authoritative_source(ctx):
    with pytest.raises(IntegrityError), transaction.atomic():
        MutuelleVerification.objects.create(citizen=ctx["citizen"], coverage_period="2026-2027", status="unpaid",
                                            method="manual_receipt", source="manual", verified_by=ctx["cell"])
    with pytest.raises(IntegrityError), transaction.atomic():
        MutuelleVerification.objects.create(citizen=ctx["citizen"], coverage_period="2026-2027", status="unpaid",
                                            method="integration", source="x", reference="", verified_by=ctx["cell"])


def test_village_leader_cannot_see_health_data(ctx, api):
    api.force_authenticate(ctx["leader"])
    r = api.post("/api/v1/health/mutuelle/verify/", {"citizen": str(ctx["citizen"].public_id),
                                                     "coverage_period": "2026-2027", "method": "integration"},
                 format="json")
    assert r.status_code == 404  # citizen not visible under health.verify_mutuelle


def test_household_coverage_defaults_to_unknown(ctx, api):
    hh = create_household(actor=None, village=ctx["village"], head=ctx["citizen"])
    api.force_authenticate(ctx["cell"])
    r = api.get(f"/api/v1/health/mutuelle/households/{hh.public_id}/", {"period": "2026-2027"},
                HTTP_X_IMBONI_PURPOSE="health_coverage")
    assert r.status_code == 200
    assert r.json()["members"][0]["status"] == "unknown"


# --- Education -----------------------------------------------------------------------------------------
def test_enrolment_rules(ctx, api):
    api.force_authenticate(ctx["cell"])
    school = api.post("/api/v1/education/schools/", {"code": "SYN-001", "name": "Synthetic Primary School",
                                                     "level": "primary", "village_code": ctx["village"].code},
                      format="json")
    assert school.status_code == 201, school.json()
    base = {"student": str(ctx["citizen"].public_id), "academic_year": "2026-2027", "method": "school_contact"}
    assert api.post("/api/v1/education/enrolments/", {**base, "status": "not_enrolled"},
                    format="json").status_code == 400  # definitive answer without reference
    ok = api.post("/api/v1/education/enrolments/",
                  {**base, "status": "enrolled", "school": school.json()["id"], "reference": "Head teacher call"},
                  format="json")
    assert ok.status_code == 201, ok.json()


# --- Social protection -------------------------------------------------------------------------------------
def test_social_referrals_are_restricted_and_follow_transitions(ctx, api):
    bootstrap_programmes()
    hh = create_household(actor=None, village=ctx["village"], head=ctx["citizen"])
    api.force_authenticate(ctx["leader"])
    assert api.get("/api/v1/social/referrals/", **PURPOSE).status_code == 403

    api.force_authenticate(ctx["cell"])
    r = api.post("/api/v1/social/referrals/", {"household": str(hh.public_id), "programme": "demo-direct-support",
                                              "reason": "Synthetic assessment"}, format="json")
    assert r.status_code == 201, r.json()
    rid = r.json()["id"]
    assert api.post(f"/api/v1/social/referrals/{rid}/status/", {"status": "accepted"},
                    format="json").status_code == 400  # must be referred first
    assert api.post(f"/api/v1/social/referrals/{rid}/status/", {"status": "referred"},
                    format="json").status_code == 200
    api.force_authenticate(ctx["other_cell"])
    assert api.get(f"/api/v1/social/referrals/{rid}/", HTTP_X_IMBONI_PURPOSE="social_protection").status_code == 404


# --- Payments ------------------------------------------------------------------------------------------------
def test_payment_reference_needs_second_person_and_receipt(ctx, api):
    api.force_authenticate(ctx["cell"])
    created = api.post("/api/v1/payments/references/", {"payer": str(ctx["citizen"].public_id),
                                                        "purpose": "Synthetic fee", "amount": "2000"}, format="json")
    assert created.status_code == 201, created.json()
    pid = created.json()["id"]
    assert created.json()["reference"].startswith("PAY-")
    assert api.post(f"/api/v1/payments/references/{pid}/verify/",
                    {"outcome": "verified", "receipt_number": "R1"}, format="json").status_code == 403

    api.force_authenticate(ctx["cell2"])
    assert api.post(f"/api/v1/payments/references/{pid}/verify/", {"outcome": "verified"},
                    format="json").status_code == 400
    ok = api.post(f"/api/v1/payments/references/{pid}/verify/", {"outcome": "verified", "receipt_number": "R1"},
                  format="json")
    assert ok.status_code == 200 and ok.json()["status"] == "verified"
    recon = api.get("/api/v1/payments/references/reconciliation/").json()
    assert recon["rows"][0]["status"] == "verified"


# --- Infrastructure (Workflow D) -------------------------------------------------------------------------------
def test_water_point_report_flow(ctx, api):
    from apps.cases import services as cases

    api.force_authenticate(ctx["leader"])
    asset = api.post("/api/v1/infrastructure/assets/", {
        "asset_type": "water_point", "name": "Synthetic tap 1", "village_code": ctx["village"].code,
        "latitude": "-1.950000", "longitude": "30.060000"}, format="json")
    assert asset.status_code == 201, asset.json()
    aid = asset.json()["id"]
    issue = api.post(f"/api/v1/infrastructure/assets/{aid}/issues/",
                     {"title": "Tap broken", "description": "No water since Monday"}, format="json")
    assert issue.status_code == 201 and issue.json()["asset_status"] == "damaged"

    case = InfrastructureAsset.objects.get(public_id=aid).issues.get()
    cases.escalate(actor=ctx["leader"], case=case, reason="Needs cell technician")
    cases.resolve(actor=ctx["cell"], case=case, resolution="Valve replaced")
    api.force_authenticate(ctx["cell"])
    done = api.post(f"/api/v1/infrastructure/assets/{aid}/status/",
                    {"status": "operational", "note": "Repaired", "case": str(case.public_id)}, format="json")
    assert done.status_code == 200 and done.json()["open_issues"] == 0


def test_coordinates_must_be_inside_rwanda(ctx, api):
    api.force_authenticate(ctx["leader"])
    r = api.post("/api/v1/infrastructure/assets/", {
        "asset_type": "road", "name": "Somewhere", "village_code": ctx["village"].code,
        "latitude": "48.85", "longitude": "2.35"}, format="json")
    assert r.status_code == 409  # rejected by the database constraint


# --- Community ----------------------------------------------------------------------------------------------------
def test_meeting_attendance_only_for_residents(ctx, api, make_citizen):
    outsider = make_citizen(ctx["geo"].village_b)
    api.force_authenticate(ctx["leader"])
    m = api.post("/api/v1/community/meetings/", {
        "meeting_type": "inteko_rusange", "title": "Monthly assembly", "scheduled_for": "2026-12-01T15:00:00Z",
        "location": "Village office", "unit_code": ctx["village"].code}, format="json")
    assert m.status_code == 201, m.json()
    mid = m.json()["id"]
    ok = api.post(f"/api/v1/community/meetings/{mid}/attendance/",
                  {"records": [{"citizen": str(ctx["citizen"].public_id), "present": True}]}, format="json")
    assert ok.json() == {"saved": 1, "recorded": 1, "present": 1}
    bad = api.post(f"/api/v1/community/meetings/{mid}/attendance/",
                   {"records": [{"citizen": str(outsider.public_id), "present": True}]}, format="json")
    assert bad.status_code == 404


def test_project_progress(ctx, api):
    api.force_authenticate(ctx["cell"])
    p = api.post("/api/v1/community/projects/", {"name": "Synthetic road works", "unit_code": ctx["geo"].cells[(1, 1)].code},
                 format="json")
    assert p.status_code == 201, p.json()
    done = api.post(f"/api/v1/community/projects/{p.json()['id']}/progress/",
                    {"progress_percent": 100, "note": "Finished"}, format="json")
    assert done.json()["status"] == "completed"
    api.force_authenticate(ctx["leader"])  # visible to a village inside the cell
    assert api.get("/api/v1/community/projects/").json()["count"] == 1


def test_integration_status_lists_all_unconfigured(ctx, api):
    api.force_authenticate(ctx["leader"])
    systems = api.get("/api/v1/integrations/status/").json()
    assert systems and all(s["configured"] is False for s in systems)
