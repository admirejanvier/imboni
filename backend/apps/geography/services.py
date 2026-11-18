"""
Changes to the administrative structure. Each one is permission-checked,
transactional, recorded as an AdministrativeChange and audited.

``actor=None`` means a trusted system process (seed or import command).
"""
from __future__ import annotations

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.audit.models import AuditLog
from apps.audit.services import record

from .models import UNIT_MODELS, AdministrativeChange, AdministrativeUnit

MANAGE = "geography.manage"


def _authorise(actor, action: str, code: str) -> None:
    if actor is None:
        return
    from apps.access import policy  # local import: access depends on geography

    if not policy.has_capability(actor, MANAGE, None):  # structure changes are a national function
        record(action, actor=actor, outcome=AuditLog.Outcome.DENIED, target_type="geography", target_id=code)
        raise PermissionDenied("Only national administrators may change the administrative structure.")


def _log(change_type, unit: AdministrativeUnit, effective_date, legal_reference, actor, details=None):
    AdministrativeChange.objects.create(
        change_type=change_type, level=unit.level, unit_code=unit.code, effective_date=effective_date,
        legal_reference=legal_reference, recorded_by=actor, details=details or {},
    )
    record(f"geography.{change_type}", actor=actor, target=unit,
           details={"code": unit.code, "name": unit.name, **(details or {})})


# Each function authorises BEFORE opening its transaction so that the audit
# record of a denied attempt is committed rather than rolled back.


def create_unit(*, level: str, code: str, name: str, parent=None, valid_from=None,
                legal_reference: str = "", actor=None) -> AdministrativeUnit:
    _authorise(actor, "geography.created", code)
    with transaction.atomic():
        return _create_unit(level, code, name, parent, valid_from, legal_reference, actor)


def _create_unit(level, code, name, parent, valid_from, legal_reference, actor):
    model = UNIT_MODELS[level]
    unit = model(code=code, name=name)
    if model.parent_field:
        if parent is None:
            raise ValidationError({model.parent_field: "A parent unit is required."})
        setattr(unit, model.parent_field, parent)
    if valid_from is not None:
        unit.valid_from = valid_from
    unit.save()
    _log(AdministrativeChange.ChangeType.CREATED, unit, unit.valid_from, legal_reference, actor)
    return unit


def rename_unit(unit: AdministrativeUnit, *, new_name: str, effective_date,
                legal_reference: str = "", actor=None) -> AdministrativeUnit:
    _authorise(actor, "geography.renamed", unit.code)
    if not unit.is_active:
        raise ValidationError("A retired unit cannot be renamed.")
    with transaction.atomic():
        old_name = unit.name
        unit.name = new_name
        unit.save()
        _log(AdministrativeChange.ChangeType.RENAMED, unit, effective_date, legal_reference, actor,
             {"old_name": old_name, "new_name": new_name})
    return unit


def retire_unit(unit: AdministrativeUnit, *, effective_date, legal_reference: str = "",
                actor=None) -> AdministrativeUnit:
    """Retire a unit. All of its children must already be retired."""
    _authorise(actor, "geography.retired", unit.code)
    with transaction.atomic():
        return _retire_unit(unit, effective_date, legal_reference, actor)


def _retire_unit(unit, effective_date, legal_reference, actor):
    if not unit.is_active:
        raise ValidationError("This unit is already retired.")
    child_relation = {"province": "districts", "district": "sectors", "sector": "cells", "cell": "villages"}.get(
        unit.level
    )
    if child_relation and getattr(unit, child_relation).filter(valid_to__isnull=True).exists():
        raise ValidationError(
            "This unit still has active child units. Retire or replace them first."
        )
    unit.valid_to = effective_date
    unit.save()
    _log(AdministrativeChange.ChangeType.RETIRED, unit, effective_date, legal_reference, actor)
    return unit
