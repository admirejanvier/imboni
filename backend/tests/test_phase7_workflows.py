"""Phase 7: service requests, workflow engine, documents, referrals, notifications."""
import uuid

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.notifications.models import Notification
from apps.services import services
from apps.services.bootstrap import bootstrap_services
from apps.services.models import Referral, ServiceRequest, ServiceType

from .conftest import PURPOSE

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.4\n% synthetic test document\n"


@pytest.fixture
def catalogue(db):
    bootstrap_services()
    return {t.code: t for t in ServiceType.objects.all()}


@pytest.fixture
def setting(roles, geo, officer, make_citizen):
    village = geo.villages[(1, 1, 1)]
    return dict(
        village=village,
        applicant=make_citizen(village, contacts=[{"kind": "phone", "value": "0788000002"}]),
        leader=officer("village_leader", village),
        cell=officer("cell_executive", geo.cells[(1, 1)]),
        other_cell=officer("cell_executive", geo.cells[(1, 2)]),
        sector=officer("sector_executive", geo.sectors[1]),
    )


def submit(ctx, catalogue, code="demo-residence-confirmation", **kw):
    req, _ = services.submit_request(actor=ctx["leader"], service_type=catalogue[code],
                                     applicant=ctx["applicant"], form_data=kw.pop("form_data", {"purpose": "Bank"}),
                                     **kw)
    return req


# --- Workflow A: citizen service request -------------------------------------------------------
def test_request_moves_through_levels_and_is_approved(catalogue, setting):
    req = submit(setting, catalogue)
    assert req.current_step.handling_level == "village"

    services.act(actor=setting["leader"], req=req, action="approve", comment="Known resident")
    assert req.status == "in_progress" and req.current_step.handling_level == "cell"

    with pytest.raises(PermissionDenied):  # village leader cannot take the cell decision
        services.act(actor=setting["leader"], req=req, action="approve")
    with pytest.raises(PermissionDenied):  # a sector officer cannot short-circuit the cell step
        services.act(actor=setting["sector"], req=req, action="approve")
    with pytest.raises(PermissionDenied):  # another cell's officer has no authority here
        services.act(actor=setting["other_cell"], req=req, action="approve")

    services.act(actor=setting["cell"], req=req, action="approve", comment="Confirmed")
    req.refresh_from_db()
    assert req.status == "approved" and req.closed_at is not None and req.current_step is None
    assert [h.action for h in req.history.all()] == ["submit", "approve", "approve"]
    assert Notification.objects.filter(related_id=str(req.public_id), channel="sms").exists()


def test_reject_requires_reason_and_closes(catalogue, setting):
    req = submit(setting, catalogue)
    with pytest.raises(ValidationError):
        services.act(actor=setting["leader"], req=req, action="reject", comment="")
    services.act(actor=setting["leader"], req=req, action="reject", comment="Applicant not resident")
    assert req.status == "rejected"
    with pytest.raises(ValidationError):
        services.act(actor=setting["leader"], req=req, action="approve")


def test_required_form_fields_and_unknown_fields(catalogue, setting):
    with pytest.raises(ValidationError):
        submit(setting, catalogue, form_data={})
    with pytest.raises(ValidationError):
        submit(setting, catalogue, form_data={"purpose": "x", "salary": "1"})


def test_verified_identity_required_where_configured(catalogue, setting):
    with pytest.raises(ValidationError):
        submit(setting, catalogue, code="demo-education-support",
               form_data={"student_name": "A", "school": "B", "support_needed": "C"})


def test_staff_cannot_submit_for_residents_elsewhere(catalogue, setting, geo, make_citizen):
    elsewhere = make_citizen(geo.village_b)
    with pytest.raises(PermissionDenied):
        services.submit_request(actor=setting["leader"], service_type=catalogue["demo-residence-confirmation"],
                                applicant=elsewhere, form_data={"purpose": "x"})


def test_offline_resubmission_is_idempotent(catalogue, setting):
    ref = uuid.uuid4()
    first = submit(setting, catalogue, client_reference=ref)
    again, created = services.submit_request(actor=setting["leader"],
                                             service_type=catalogue["demo-residence-confirmation"],
                                             applicant=setting["applicant"], form_data={"purpose": "Bank"},
                                             client_reference=ref)
    assert again.pk == first.pk and created is False
    assert ServiceRequest.objects.count() == 1


# --- Workflow C: document request that must be referred ------------------------------------------------
def test_referral_service_cannot_be_issued_locally(catalogue, setting):
    req = submit(setting, catalogue, code="demo-civil-document-referral",
                 form_data={"document_requested": "Birth certificate"})
    services.act(actor=setting["leader"], req=req, action="approve", comment="Resident confirmed")
    with pytest.raises(ValidationError):  # Imboni must not "issue" it
        services.act(actor=setting["cell"], req=req, action="approve")
    services.act(actor=setting["cell"], req=req, action="refer", comment="Identity verified")
    assert req.status == "referred"
    referral = Referral.objects.get(request=req)
    assert "IremboGov" in referral.institution
    services.update_referral(actor=setting["cell"], referral=referral, status="completed",
                             external_reference="EXT-123")
    referral.refresh_from_db()
    assert referral.status == "completed"


# --- documents ------------------------------------------------------------------------------------------
def test_document_upload_validates_type_and_is_private(catalogue, setting, api):
    req = submit(setting, catalogue)
    doc = services.upload_document(actor=setting["leader"], req=req,
                                   uploaded_file=SimpleUploadedFile("id.pdf", PDF, content_type="application/pdf"))
    assert doc.content_type == "application/pdf" and len(doc.sha256) == 64
    assert "id.pdf" not in doc.file.name  # original name never used in storage path

    with pytest.raises(ValidationError):  # an executable renamed to .pdf
        services.upload_document(actor=setting["leader"], req=req,
                                 uploaded_file=SimpleUploadedFile("x.pdf", b"MZ\x90\x00fake",
                                                                  content_type="application/pdf"))

    api.force_authenticate(setting["leader"])
    ok = api.get(f"/api/v1/services/documents/{doc.public_id}/download/", **PURPOSE)
    assert ok.status_code == 200 and b"".join(ok.streaming_content) == PDF

    api.force_authenticate(setting["other_cell"])
    assert api.get(f"/api/v1/services/documents/{doc.public_id}/download/", **PURPOSE).status_code == 404


# --- API -------------------------------------------------------------------------------------------------
def test_request_api_scoping_and_actions(catalogue, setting, api):
    req = submit(setting, catalogue)
    api.force_authenticate(setting["other_cell"])
    assert api.get("/api/v1/services/requests/", **PURPOSE).json()["count"] == 0

    api.force_authenticate(setting["leader"])
    detail = api.get(f"/api/v1/services/requests/{req.public_id}/", **PURPOSE).json()
    assert detail["can_act"] is True
    r = api.post(f"/api/v1/services/requests/{req.public_id}/act/", {"action": "approve"}, format="json")
    assert r.status_code == 200 and r.json()["current_step"]["handling_level"] == "cell"
    r = api.post(f"/api/v1/services/requests/{req.public_id}/act/", {"action": "approve"}, format="json")
    assert r.status_code == 403


def test_sensitive_service_hidden_without_sensitive_capability(catalogue, setting, api):
    services.submit_request(actor=setting["cell"], service_type=catalogue["demo-social-support-referral"],
                            applicant=setting["applicant"], form_data={"situation": "synthetic"})
    api.force_authenticate(setting["leader"])  # village leader lacks cases.view_sensitive
    assert api.get("/api/v1/services/requests/", **PURPOSE).json()["count"] == 0
    api.force_authenticate(setting["cell"])
    assert api.get("/api/v1/services/requests/", **PURPOSE).json()["count"] == 1


def test_officers_are_alerted_for_their_step(catalogue, setting):
    submit(setting, catalogue)
    assert Notification.objects.filter(recipient=setting["leader"], title__contains="awaiting").exists()
    assert not Notification.objects.filter(recipient=setting["cell"], title__contains="awaiting").exists()
