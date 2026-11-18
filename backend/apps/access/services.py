"""Granting and revoking role assignments. Always use these, never raw ORM writes."""
from __future__ import annotations

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services import record

from . import policy
from .models import Role, RoleAssignment

MANAGE_ASSIGNMENTS = "access.manage_assignments"


# Permission checks run BEFORE the transaction opens, so the audit record of a
# denied attempt is committed instead of being rolled back with the error.
# (A caller that wraps these in its own outer transaction would still roll it
# back; audit writes on a separate connection are planned - see ADR 0004.)


def assign_role(
    *, assigned_by, user, role: Role, unit=None, reference: str = "", valid_until=None, request=None
) -> RoleAssignment:
    """
    Grant ``role`` to ``user`` in ``unit`` (None for a national role).

    The assigner must hold ``access.manage_assignments`` in a scope that covers
    the target unit, and may never grant roles to themselves.
    """
    target_label = f"{role.code}@{unit.code if unit is not None else 'national'}"
    if assigned_by is not None and assigned_by.pk == user.pk:
        record("access.assign_role", actor=assigned_by, outcome=AuditLog.Outcome.DENIED, target=user,
               request=request, details={"assignment": target_label, "reason": "self-assignment"})
        raise PermissionDenied("You cannot assign roles to yourself.")
    if assigned_by is not None and not policy.has_capability(assigned_by, MANAGE_ASSIGNMENTS, unit):
        record("access.assign_role", actor=assigned_by, outcome=AuditLog.Outcome.DENIED, target=user,
               request=request, details={"assignment": target_label, "reason": "out of scope"})
        raise PermissionDenied("You are not authorised to assign roles in this administrative area.")
    return _create_assignment(assigned_by, user, role, unit, reference, valid_until, request, target_label)


@transaction.atomic
def _create_assignment(assigned_by, user, role, unit, reference, valid_until, request, target_label):
    assignment = RoleAssignment(
        user=user, role=role, reference=reference, valid_until=valid_until, assigned_by=assigned_by
    )
    assignment.set_scope(unit)
    assignment.full_clean()
    assignment.save()
    record("access.assign_role", actor=assigned_by, target=user, request=request,
           details={"assignment": target_label, "assignment_id": str(assignment.public_id),
                    "reference": reference})
    return assignment


def revoke_assignment(*, revoked_by, assignment: RoleAssignment, reason: str, request=None) -> RoleAssignment:
    if not reason.strip():
        raise ValueError("A reason is required to revoke a role assignment.")
    if revoked_by is not None and not policy.has_capability(revoked_by, MANAGE_ASSIGNMENTS, assignment.scope_unit):
        record("access.revoke_role", actor=revoked_by, outcome=AuditLog.Outcome.DENIED, target=assignment,
               request=request)
        raise PermissionDenied("You are not authorised to revoke roles in this administrative area.")
    return _revoke(revoked_by, assignment, reason, request)


@transaction.atomic
def _revoke(revoked_by, assignment, reason, request):
    if assignment.revoked_at is not None:
        return assignment
    assignment.revoked_at = timezone.now()
    assignment.revoked_by = revoked_by
    assignment.revocation_reason = reason
    assignment.save(update_fields=["revoked_at", "revoked_by", "revocation_reason", "updated_at"])
    record("access.revoke_role", actor=revoked_by, target=assignment, request=request,
           details={"user": assignment.user.get_username(), "reason": reason})
    return assignment
