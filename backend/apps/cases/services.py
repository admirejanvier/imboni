"""
Case handling. Who may act on a case:
  holds ``cases.manage`` over the case's village through an assignment at the
  case's CURRENT level or ANY WIDER level.
So after escalation from village to cell, the village leader can still see the
case (it is in their area) but can no longer act on it.
Sensitive cases additionally require ``cases.view_sensitive``.
"""
from __future__ import annotations

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.access import policy
from apps.access.models import RoleAssignment
from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.geography.models import LEVEL_ORDER, AdministrativeLevel
from apps.notifications.services import notify_citizen, notify_user, staff_covering

from .models import ESCALATION_ORDER, Case, CaseEvent, CaseNote


def _wider_or_equal(level_a: str, level_b: str) -> bool:
    return LEVEL_ORDER.index(level_a) <= LEVEL_ORDER.index(level_b)


def can_handle(user, case: Case) -> bool:
    if case.is_sensitive and not policy.has_capability(user, "cases.view_sensitive", case.village):
        return False
    lineage = case.village.lineage()
    for a in policy._assignments_with(user, "cases.manage"):
        covers = a.level == AdministrativeLevel.NATIONAL or lineage.get(a.level) == a.scope_unit_id
        if covers and _wider_or_equal(a.level, case.current_level):
            return True
    return False


def _require_handler(actor, case, action):
    if actor is None:
        return
    if not can_handle(actor, case):
        record(action, actor=actor, outcome=AuditLog.Outcome.DENIED, target=case)
        raise PermissionDenied("You cannot act on this case at its current level.")


def _require_open(case):
    if not case.is_open:
        raise ValidationError("This case is closed.")


def _event(case, kind, actor, *, frm="", to="", comment="", visible=True):
    CaseEvent.objects.create(case=case, kind=kind, actor=actor, from_value=frm, to_value=to, comment=comment,
                             visible_to_reporter=visible)


def _tell_reporter(case, title, body):
    if case.reporter_id:
        notify_citizen(case.reporter, title, body, related=case)


def _alert_handlers(case, title):
    """Tell the officers at the case's current level (not every wider level) that it needs attention."""
    for user in staff_covering(case.village, "cases.manage"):
        at_level = RoleAssignment.objects.active().filter(
            user=user, role__capabilities__code="cases.manage", level=case.current_level).exists()
        if at_level and (not case.is_sensitive or policy.has_capability(
                policy.assume_mfa(user), "cases.view_sensitive", case.village)):
            notify_user(user, title, f"{case.reference}: {case.title}", related=case)


def open_case(*, actor, village, case_type: str, title: str, description: str, reporter=None,
              priority: str = "normal", parcel_reference: str = "", client_reference=None,
              start_level: str = AdministrativeLevel.VILLAGE, asset=None) -> tuple[Case, bool]:
    """
    Open a case. ``actor`` is a staff member (with ``cases.manage`` over the
    village) or the reporter's own citizen account. Returns (case, created);
    a repeated ``client_reference`` returns the existing case (offline sync).
    """
    if client_reference:
        existing = Case.objects.filter(client_reference=client_reference).first()
        if existing:
            if existing.reported_by_id != getattr(actor, "pk", None):
                raise PermissionDenied("This client reference belongs to another submission.")
            return existing, False
    is_reporter = actor is not None and reporter is not None and reporter.user_id == actor.pk
    if actor is not None and not is_reporter and not policy.has_capability(actor, "cases.manage", village):
        record("cases.open", actor=actor, outcome=AuditLog.Outcome.DENIED, details={"village": village.code})
        raise PermissionDenied("You cannot open cases in this area.")
    if start_level not in ESCALATION_ORDER:
        raise ValidationError({"start_level": "Invalid level."})
    with transaction.atomic():
        case = Case(village=village, case_type=case_type, title=title, description=description, reporter=reporter,
                    reported_by=actor, priority=priority, parcel_reference=parcel_reference,
                    client_reference=client_reference, current_level=start_level)
        if asset is not None:
            case.asset = asset
        case.full_clean(exclude=["reference"])
        case.save()
        _event(case, CaseEvent.Kind.CREATED, actor, to=start_level)
        record("cases.open", actor=actor, target=case, details={"type": case_type, "village": village.code})
    _alert_handlers(case, "New case in your area")
    _tell_reporter(case, "We received your report", f"Reference {case.reference}. We will keep you informed.")
    return case, True


def add_note(*, actor, case: Case, body: str, is_internal: bool = True) -> CaseNote:
    _require_handler(actor, case, "cases.note")
    with transaction.atomic():
        note = CaseNote.objects.create(case=case, author=actor, body=body, is_internal=is_internal)
        _event(case, CaseEvent.Kind.NOTE, actor, comment="" if is_internal else body, visible=not is_internal)
    if not is_internal:
        _tell_reporter(case, f"Update on {case.reference}", body)
    return note


def assign(*, actor, case: Case, assignee) -> Case:
    _require_handler(actor, case, "cases.assign")
    _require_open(case)
    if not can_handle(policy.assume_mfa(assignee), case):
        raise ValidationError({"assignee": "This person cannot handle the case at its current level."})
    with transaction.atomic():
        old = case.assigned_to.username if case.assigned_to else ""
        case.assigned_to = assignee
        case.status = Case.Status.IN_PROGRESS
        case.save(update_fields=["assigned_to", "status", "updated_at"])
        _event(case, CaseEvent.Kind.ASSIGNED, actor, frm=old, to=assignee.username, visible=False)
        record("cases.assign", actor=actor, target=case, details={"assignee": assignee.username})
    notify_user(assignee, "Case assigned to you", f"{case.reference}: {case.title}", related=case)
    return case


def escalate(*, actor, case: Case, reason: str) -> Case:
    _require_handler(actor, case, "cases.escalate")
    _require_open(case)
    if not reason.strip():
        raise ValidationError({"reason": "A reason is required to escalate."})
    target = case.next_level
    if target is None:
        raise ValidationError("This case is already at the highest level.")
    with transaction.atomic():
        old = case.current_level
        case.current_level = target
        case.assigned_to = None
        case.status = Case.Status.OPEN
        case.save(update_fields=["current_level", "assigned_to", "status", "updated_at"])
        _event(case, CaseEvent.Kind.ESCALATED, actor, frm=old, to=target, comment=reason)
        record("cases.escalate", actor=actor, target=case, details={"from": old, "to": target})
    _alert_handlers(case, f"Case escalated to {target} level")
    _tell_reporter(case, f"Update on {case.reference}", f"Your case was forwarded to the {target} level.")
    return case


def resolve(*, actor, case: Case, resolution: str) -> Case:
    _require_handler(actor, case, "cases.resolve")
    _require_open(case)
    if not resolution.strip():
        raise ValidationError({"resolution": "Describe how the case was resolved."})
    with transaction.atomic():
        old = case.status
        case.status = Case.Status.RESOLVED
        case.resolution = resolution
        case.resolved_at = timezone.now()
        case.save(update_fields=["status", "resolution", "resolved_at", "updated_at"])
        _event(case, CaseEvent.Kind.STATUS, actor, frm=old, to=case.status, comment=resolution)
        record("cases.resolve", actor=actor, target=case)
    _tell_reporter(case, f"{case.reference} resolved", resolution)
    return case


def reject(*, actor, case: Case, reason: str) -> Case:
    _require_handler(actor, case, "cases.reject")
    _require_open(case)
    if not reason.strip():
        raise ValidationError({"reason": "A reason is required."})
    with transaction.atomic():
        old = case.status
        case.status = Case.Status.REJECTED
        case.resolution = reason
        case.resolved_at = timezone.now()
        case.save(update_fields=["status", "resolution", "resolved_at", "updated_at"])
        _event(case, CaseEvent.Kind.STATUS, actor, frm=old, to=case.status, comment=reason)
        record("cases.reject", actor=actor, target=case)
    _tell_reporter(case, f"{case.reference} closed", reason)
    return case


def close(*, actor, case: Case) -> Case:
    _require_handler(actor, case, "cases.close")
    if case.status != Case.Status.RESOLVED:
        raise ValidationError("Only resolved cases can be closed.")
    with transaction.atomic():
        case.status = Case.Status.CLOSED
        case.save(update_fields=["status", "updated_at"])
        _event(case, CaseEvent.Kind.STATUS, actor, frm=Case.Status.RESOLVED, to=Case.Status.CLOSED)
        record("cases.close", actor=actor, target=case)
    return case
