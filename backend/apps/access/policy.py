"""
The Imboni access policy: the one place where permission decisions are made.

Every check answers: does this *user* hold this *capability* through a
*current* role assignment whose *administrative scope* covers the target?

Rules:
* Deny by default. No assignment -> no access.
* ``is_superuser`` and ``is_staff`` are ignored. They only affect the Django
  admin console, never Imboni data access.
* A national assignment covers everything. Any other assignment covers its own
  unit and every unit beneath it, never siblings or parents.
* Revoked, expired and not-yet-valid assignments and inactive users grant nothing.
* Roles with ``requires_mfa`` grant nothing unless the session passed MFA.
"""
from __future__ import annotations

from django.db.models import Q, QuerySet

from apps.geography.models import AdministrativeLevel

from .models import RoleAssignment


def _assignments_with(user, capability: str):
    if user is None or not user.is_authenticated or not user.is_active:
        return RoleAssignment.objects.none()
    qs = RoleAssignment.objects.active().filter(user=user, role__capabilities__code=capability)
    if not mfa_satisfied(user):
        qs = qs.filter(role__requires_mfa=False)
    return qs.distinct()


def mfa_satisfied(user) -> bool:
    """
    True if the current session passed multi-factor verification.

    Set per request by ``MfaAwareSessionAuthentication``. Anything that did not
    go through it (a stray user object, a future background job) is treated as
    NOT verified, so privileged roles fail closed.
    """
    return getattr(user, "mfa_verified", False) is True


def holds_capability(user, capability: str) -> bool:
    """True if the user holds the capability anywhere. Use before scoping a list."""
    return _assignments_with(user, capability).exists()


def has_capability(user, capability: str, unit, *, at_level: str | None = None) -> bool:
    """
    True if the user holds the capability in a scope that covers ``unit``.

    ``unit=None`` means a national-level target, which only a national
    assignment covers. ``at_level`` restricts the check to assignments held at
    exactly that level (e.g. "this workflow step is decided by the cell").
    """
    lineage = unit.lineage() if unit is not None else {}
    for assignment in _assignments_with(user, capability):
        if at_level is not None and assignment.level != at_level:
            continue
        if assignment.level == AdministrativeLevel.NATIONAL:
            return True
        if unit is not None and lineage.get(assignment.level) == assignment.scope_unit_id:
            return True
    return False


def scope_filter(user, capability: str, queryset: QuerySet, paths: dict[str, str | list[str]]) -> QuerySet:
    """
    Restrict ``queryset`` to records inside the user's scope for ``capability``.

    ``paths`` maps an administrative level to the ORM lookup that reaches that
    level's primary key from the queryset's model. For example, for a model
    with a ``village`` foreign key::

        {"province": "village__cell__sector__district__province",
         "district": "village__cell__sector__district",
         "sector":   "village__cell__sector",
         "cell":     "village__cell",
         "village":  "village"}

    A level missing from ``paths`` is wider than the model, so an assignment at
    that level grants nothing for it (e.g. a cell officer listing districts).
    A value may be a list of lookups, any of which may match.
    """
    condition = Q(pk__in=[])  # matches nothing
    for assignment in _assignments_with(user, capability):
        if assignment.level == AdministrativeLevel.NATIONAL:
            return queryset
        path = paths.get(assignment.level)
        if path is None:
            continue
        for lookup in ([path] if isinstance(path, str) else path):
            condition |= Q(**{lookup: assignment.scope_unit_id})
    return queryset.filter(condition).distinct()


def assume_mfa(user):
    """
    A copy of ``user`` treated as MFA-verified, for ELIGIBILITY checks only
    ("could this officer handle this if they signed in properly?"), e.g. when
    choosing whom to assign or alert. Never use it to authorise an action.
    """
    import copy

    clone = copy.copy(user)
    clone.mfa_verified = True
    return clone


def covering_assignment(user, capability: str, unit, *, at_level: str | None = None):
    """The first current assignment that grants ``capability`` over ``unit`` (or None)."""
    lineage = unit.lineage() if unit is not None else {}
    for assignment in _assignments_with(user, capability).select_related("role"):
        if at_level is not None and assignment.level != at_level:
            continue
        if assignment.level == AdministrativeLevel.NATIONAL:
            return assignment
        if unit is not None and lineage.get(assignment.level) == assignment.scope_unit_id:
            return assignment
    return None


def require(user, capability: str, unit, *, at_level: str | None = None, message: str | None = None) -> None:
    """Raise PermissionDenied unless ``has_capability`` holds."""
    from django.core.exceptions import PermissionDenied

    if not has_capability(user, capability, unit, at_level=at_level):
        raise PermissionDenied(message or "You are not authorised to do this in this administrative area.")
