from __future__ import annotations

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.access import policy
from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.integrations import providers
from apps.registry.models import IdentifierType

from .models import CoverageStatus, MutuelleVerification


def _require(actor, citizen, action):
    if not policy.has_capability(actor, "health.verify_mutuelle", citizen.village):
        record(action, actor=actor, outcome=AuditLog.Outcome.DENIED, target=citizen)
        raise PermissionDenied("You cannot verify health coverage for residents of this area.")


def verify_via_integration(*, actor, citizen, coverage_period: str) -> MutuelleVerification:
    """
    Workflow B. Ask the approved integration. Anything other than an explicit,
    referenced paid/unpaid answer is recorded as UNKNOWN with the reason.
    """
    _require(actor, citizen, "health.verify_mutuelle")
    ident = citizen.identifiers.filter(id_type=IdentifierType.NATIONAL_ID).first()
    if ident is None:
        raise ValidationError("An authorised identity reference (national ID) is required for verification.")
    result = providers.call("mutuelle", "coverage_status",
                            {"national_id": ident.normalised_value, "period": coverage_period},
                            subject=ident.normalised_value, actor=actor)
    log = result.log
    answer = result.data.get("status") if result.ok else None
    if answer in (CoverageStatus.PAID, CoverageStatus.UNPAID) and result.external_reference:
        status, explanation = answer, ""
    else:
        status = CoverageStatus.UNKNOWN
        explanation = {
            "not_configured": "No approved Mutuelle integration is configured. Status cannot be determined.",
            "unavailable": "The verification service could not be reached. Status cannot be determined.",
        }.get(result.status, "The verification service did not return a definitive, referenced answer.")
    with transaction.atomic():
        v = MutuelleVerification.objects.create(
            citizen=citizen, coverage_period=coverage_period, status=status,
            method=MutuelleVerification.Method.INTEGRATION, source=f"integration:{result.status}",
            reference=result.external_reference, explanation=explanation, integration_log=log, verified_by=actor)
        record("health.verify_mutuelle", actor=actor, target=citizen,
               details={"period": coverage_period, "status": status, "integration": result.status})
    return v


def record_manual_check(*, actor, citizen, coverage_period: str, receipt_seen: bool,
                        receipt_reference: str = "") -> MutuelleVerification:
    """
    Manual fallback, clearly labelled. Seeing an official receipt proves PAID;
    NOT seeing one proves nothing, so the result is UNKNOWN (never UNPAID).
    """
    _require(actor, citizen, "health.verify_mutuelle")
    if receipt_seen and not receipt_reference.strip():
        raise ValidationError({"receipt_reference": "Record the receipt or card number you inspected."})
    with transaction.atomic():
        v = MutuelleVerification.objects.create(
            citizen=citizen, coverage_period=coverage_period,
            status=CoverageStatus.PAID if receipt_seen else CoverageStatus.UNKNOWN,
            method=MutuelleVerification.Method.MANUAL_RECEIPT, source="manual: officer inspection",
            reference=receipt_reference.strip(),
            explanation="" if receipt_seen else "No receipt was presented; coverage could not be confirmed.",
            verified_by=actor)
        record("health.manual_check", actor=actor, target=citizen,
               details={"period": coverage_period, "status": v.status})
    return v


def latest_status(citizen, coverage_period: str):
    return citizen.mutuelle_checks.filter(coverage_period=coverage_period).first()
