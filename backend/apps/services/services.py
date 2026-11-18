"""
Workflow engine.

Rules:
* Only the authority at the current step's level, covering the applicant's
  village, may act on that step (``at_level``): a sector officer cannot
  short-circuit a cell decision.
* ``approve`` moves to the next step; on the last step it closes the request
  as approved, unless the service is a referral service, which must be
  ``refer``-red to its competent institution.
* ``reject`` and ``refer`` close the request and need a comment.
* Every action is written to the append-only history, audited and notified.
* A repeated ``client_reference`` returns the original request (offline sync
  never creates duplicates and never loses a submission).
"""
from __future__ import annotations

import hashlib

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.access import policy
from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.notifications.services import notify_citizen, notify_user, staff_covering

from .models import Document, DocumentReview, Referral, RequestStatusHistory, ServiceRequest, ServiceType

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
SIGNATURES = {
    b"%PDF-": ("application/pdf", ".pdf"),
    b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
    b"\xff\xd8\xff": ("image/jpeg", ".jpg"),
}


def _history(req, action, actor, frm, to, step=None, comment=""):
    RequestStatusHistory.objects.create(request=req, action=action, from_status=frm, to_status=to, step=step,
                                        actor=actor, comment=comment)


def _is_own_citizen(actor, citizen) -> bool:
    return actor is not None and citizen.user_id is not None and citizen.user_id == actor.pk


def _alert_step_handlers(req):
    step = req.current_step
    if step is None:
        return
    for user in staff_covering(req.village, step.required_capability):
        # Alerts are informational, so MFA-protected officers are told too; acting still requires MFA.
        if policy.has_capability(policy.assume_mfa(user), step.required_capability, req.village,
                                 at_level=step.handling_level):
            notify_user(user, "New request awaiting your decision",
                        f"{req.reference}: {req.service_type.name}", related=req)


# --- submission ----------------------------------------------------------------------------
def submit_request(*, actor, service_type: ServiceType, applicant, form_data: dict | None = None,
                   channel: str = ServiceRequest.Channel.OFFICE, client_reference=None) -> tuple[ServiceRequest, bool]:
    if client_reference:
        existing = ServiceRequest.objects.filter(client_reference=client_reference).first()
        if existing:
            if existing.submitted_by_id != actor.pk:
                raise PermissionDenied("This client reference belongs to another submission.")
            return existing, False

    own = _is_own_citizen(actor, applicant)
    if own:
        if not service_type.citizen_can_apply:
            raise ValidationError("This service must be requested at an administrative office.")
    elif not policy.has_capability(actor, "services.submit_on_behalf", applicant.village):
        record("services.submit", actor=actor, outcome=AuditLog.Outcome.DENIED, target=applicant)
        raise PermissionDenied("You cannot submit requests for residents of this area.")

    if not service_type.is_active or not service_type.workflow.is_active:
        raise ValidationError("This service is not currently available.")
    if applicant.status != "active":
        raise ValidationError("The applicant's record is not active.")
    if service_type.requires_verified_identity and applicant.verification_status != "verified":
        raise ValidationError("This service requires the applicant's identity to be verified first.")
    form_data = form_data or {}
    missing = [f["label"] for f in service_type.form_fields if f.get("required") and not form_data.get(f["name"])]
    if missing:
        raise ValidationError({"form_data": f"Missing required information: {', '.join(missing)}"})
    allowed = {f["name"] for f in service_type.form_fields}
    unknown = set(form_data) - allowed
    if unknown:
        raise ValidationError({"form_data": f"Unexpected fields: {', '.join(sorted(unknown))}"})

    first = service_type.workflow.first_step()
    if first is None:
        raise ValidationError("This service has no workflow steps configured.")
    with transaction.atomic():
        req = ServiceRequest.objects.create(
            service_type=service_type, applicant=applicant, village=applicant.village, submitted_by=actor,
            channel=channel, client_reference=client_reference, form_data=form_data, current_step=first,
        )
        _history(req, "submit", actor, "", req.status, step=first)
        record("services.submit", actor=actor, target=req,
               details={"service": service_type.code, "channel": channel})
    notify_citizen(applicant, "Request received",
                   f"Your request {req.reference} for {service_type.name} was received.", related=req)
    _alert_step_handlers(req)
    return req, True


# --- workflow actions --------------------------------------------------------------------------
def can_act(user, req: ServiceRequest) -> bool:
    step = req.current_step
    return (req.is_open and step is not None
            and policy.has_capability(user, step.required_capability, req.village, at_level=step.handling_level)
            and (not req.service_type.is_sensitive
                 or policy.has_capability(user, "cases.view_sensitive", req.village)))


def act(*, actor, req: ServiceRequest, action: str, comment: str = "", institution: str = "") -> ServiceRequest:
    if action not in ("approve", "reject", "refer"):
        raise ValidationError({"action": "Action must be approve, reject or refer."})
    if not req.is_open:
        raise ValidationError("This request is already closed.")
    step = req.current_step
    if not can_act(actor, req):
        record("services.act", actor=actor, outcome=AuditLog.Outcome.DENIED, target=req,
               details={"action": action, "step": step.code if step else None})
        raise PermissionDenied(
            f"This step is decided at {step.handling_level} level by an authorised officer for the applicant's area.")
    st = req.service_type
    if action in ("reject", "refer") and not comment.strip():
        raise ValidationError({"comment": "Explain the decision."})
    next_step = step.next_step() if action == "approve" else None
    if action == "approve" and next_step is None and st.outcome == ServiceType.Outcome.REFERRAL:
        raise ValidationError("This service is issued by another institution: use 'refer' at the final step.")
    if action == "refer" and not (step.can_refer or step.next_step() is None):
        raise ValidationError("Referral is only allowed at the final step or at steps marked as able to refer.")

    with transaction.atomic():
        old = req.status
        if action == "approve" and next_step is not None:
            req.current_step, req.status = next_step, ServiceRequest.Status.IN_PROGRESS
            req.assigned_to = None
        else:
            req.status = {"approve": ServiceRequest.Status.APPROVED, "reject": ServiceRequest.Status.REJECTED,
                          "refer": ServiceRequest.Status.REFERRED}[action]
            req.current_step = None
            req.closed_at = timezone.now()
            req.decision_note = comment
        req.save()
        if action == "refer":
            Referral.objects.create(request=req, institution=institution or st.competent_institution,
                                    reason=comment, referred_by=actor)
        _history(req, action, actor, old, req.status, step=step, comment=comment)
        record("services.act", actor=actor, target=req,
               details={"action": action, "step": step.code, "to": req.status})

    if req.is_open:
        _alert_step_handlers(req)
        notify_citizen(req.applicant, f"Update on {req.reference}",
                       f"Your request moved to the next stage: {req.current_step.name}.", related=req, sms=False)
    else:
        text = {
            "approved": "was approved.",
            "rejected": f"was not approved. Reason: {comment}",
            "referred": f"was verified and forwarded to {institution or st.competent_institution}, which "
                        f"issues the final decision.",
        }[req.status]
        notify_citizen(req.applicant, f"Decision on {req.reference}", f"Your request {req.reference} {text}",
                       related=req)
    return req


def cancel(*, actor, req: ServiceRequest, reason: str) -> ServiceRequest:
    if not (_is_own_citizen(actor, req.applicant) or actor.pk == req.submitted_by_id):
        raise PermissionDenied("Only the applicant or the person who submitted it can cancel this request.")
    if not req.is_open:
        raise ValidationError("This request is already closed.")
    with transaction.atomic():
        old = req.status
        req.status, req.current_step, req.closed_at, req.decision_note = (
            ServiceRequest.Status.CANCELLED, None, timezone.now(), reason)
        req.save()
        _history(req, "cancel", actor, old, req.status, comment=reason)
        record("services.cancel", actor=actor, target=req)
    return req


def assign(*, actor, req: ServiceRequest, assignee) -> ServiceRequest:
    if not can_act(actor, req):
        raise PermissionDenied("You cannot assign this request.")
    if not can_act(policy.assume_mfa(assignee), req):
        raise ValidationError({"assignee": "This person cannot decide the current step."})
    with transaction.atomic():
        req.assigned_to = assignee
        req.save(update_fields=["assigned_to", "updated_at"])
        _history(req, "assign", actor, req.status, req.status, step=req.current_step, comment=assignee.username)
        record("services.assign", actor=actor, target=req, details={"assignee": assignee.username})
    notify_user(assignee, "Request assigned to you", f"{req.reference}: {req.service_type.name}", related=req)
    return req


def update_referral(*, actor, referral: Referral, status: str, external_reference: str = "",
                    notes: str = "") -> Referral:
    subject_village = referral.request.village if referral.request_id else referral.case.village
    if not policy.has_capability(actor, "services.process", subject_village):
        raise PermissionDenied("You cannot update this referral.")
    referral.status = status
    referral.external_reference = external_reference or referral.external_reference
    referral.notes = notes or referral.notes
    referral.save()
    record("services.update_referral", actor=actor, target=referral, details={"status": status})
    return referral


# --- documents ------------------------------------------------------------------------------------
def _sniff(head: bytes):
    for sig, info in SIGNATURES.items():
        if head.startswith(sig):
            return info
    return None


def upload_document(*, actor, uploaded_file, req: ServiceRequest | None = None, case=None,
                    kind: str = Document.Kind.SUPPORTING, description: str = "") -> Document:
    village = req.village if req is not None else case.village
    owner = req.applicant if req is not None else case.reporter
    allowed = (owner is not None and _is_own_citizen(actor, owner)) or policy.has_capability(
        actor, "services.view" if req is not None else "cases.manage", village)
    if not allowed:
        record("services.upload", actor=actor, outcome=AuditLog.Outcome.DENIED,
               target=req if req is not None else case)
        raise PermissionDenied("You cannot add documents to this record.")
    if uploaded_file.size > MAX_UPLOAD_BYTES:
        raise ValidationError({"file": "Files must be 5 MB or smaller."})
    head = uploaded_file.read(16)
    uploaded_file.seek(0)
    info = _sniff(head)
    if info is None:
        raise ValidationError({"file": "Only PDF, PNG and JPEG files are accepted."})
    digest = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        digest.update(chunk)
    uploaded_file.seek(0)
    doc = Document(request=req, case=case, kind=kind, description=description,
                   original_name=uploaded_file.name[:255], content_type=info[0], size=uploaded_file.size,
                   sha256=digest.hexdigest(), uploaded_by=actor)
    doc.extension = info[1]
    doc.file.save("upload", uploaded_file, save=False)
    doc.save()
    record("services.upload", actor=actor, target=doc,
           details={"subject": str((req or case).public_id), "sha256": doc.sha256})
    return doc


def can_read_document(user, doc: Document) -> bool:
    if doc.request_id:
        r = doc.request
        return _is_own_citizen(user, r.applicant) or policy.has_capability(user, "services.view", r.village)
    c = doc.case
    return (c.reporter is not None and _is_own_citizen(user, c.reporter)) or policy.has_capability(
        user, "cases.view", c.village)


def review_document(*, actor, doc: Document, outcome: str, comment: str = "") -> DocumentReview:
    village = doc.request.village if doc.request_id else doc.case.village
    if not policy.has_capability(actor, "services.process", village):
        raise PermissionDenied("You cannot review this document.")
    review = DocumentReview.objects.create(document=doc, reviewer=actor, outcome=outcome, comment=comment)
    record("services.review_document", actor=actor, target=doc, details={"outcome": outcome})
    return review
