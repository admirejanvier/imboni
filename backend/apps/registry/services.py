"""
Registry business operations. Every write is permission-checked against the
actor's administrative scope, transactional and audited.

Permission checks run before each transaction opens so that a denied attempt
is still audited (see ADR 0004).
"""
from __future__ import annotations

import datetime
from decimal import Decimal
from difflib import SequenceMatcher

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.access import policy
from apps.audit.models import AuditLog
from apps.audit.services import record

from .models import (
    CORRECTABLE_FIELDS,
    Citizen,
    CitizenContact,
    CitizenIdentifier,
    CitizenVerification,
    DuplicateCandidate,
    Household,
    HouseholdMembership,
    RecordCorrection,
    Relationship,
    ResidencyRecord,
    normalise_identifier,
    normalise_name,
    validate_identifier,
)

DUPLICATE_THRESHOLD = Decimal("0.800")


def _require(actor, capability, unit, action, target=None, at_level=None):
    if actor is None:  # trusted system process (seed / import)
        return
    if not policy.has_capability(actor, capability, unit, at_level=at_level):
        record(action, actor=actor, outcome=AuditLog.Outcome.DENIED, target=target,
               target_type="" if target else "registry", details={"capability": capability})
        raise PermissionDenied("You are not authorised to do this in this administrative area.")


# --- registration ------------------------------------------------------------------
def register_citizen(*, actor, village, given_name, family_name, other_names="", sex="unknown",
                     date_of_birth=None, date_of_birth_estimated=False, nationality="RW",
                     identifiers=(), contacts=()) -> tuple[Citizen, list[DuplicateCandidate]]:
    """
    Register a resident. ``identifiers`` is a list of ``{"id_type", "value"}``;
    ``contacts`` a list of ``{"kind", "value"}``. Returns the citizen and any
    possible duplicates flagged for review (registration is not blocked by a
    fuzzy match; it IS blocked by an identifier already in use).
    """
    _require(actor, "registry.manage", village, "registry.register_citizen")
    for ident in identifiers:
        validate_identifier(ident["id_type"], ident["value"])
        existing = CitizenIdentifier.objects.filter(
            id_type=ident["id_type"], normalised_value=normalise_identifier(ident["id_type"], ident["value"])
        ).first()
        if existing:
            raise ValidationError({"identifiers": "This identifier is already registered to another record. "
                                                  "If it is the same person, update that record instead."})
    with transaction.atomic():
        citizen = Citizen(
            village=village, given_name=given_name.strip(), family_name=family_name.strip(),
            other_names=other_names.strip(), sex=sex, date_of_birth=date_of_birth,
            date_of_birth_estimated=date_of_birth_estimated, nationality=nationality, created_by=actor,
        )
        citizen.full_clean(exclude=["search_name"])
        citizen.save()
        ResidencyRecord.objects.create(citizen=citizen, village=village, reason="Initial registration",
                                       recorded_by=actor)
        for ident in identifiers:
            CitizenIdentifier.objects.create(citizen=citizen, id_type=ident["id_type"], value=ident["value"])
        for i, contact in enumerate(contacts):
            c = CitizenContact(citizen=citizen, kind=contact["kind"], value=contact["value"],
                               is_primary=(i == 0))
            c.full_clean(exclude=["citizen"])
            c.save()
        candidates = flag_duplicates(citizen)
        record("registry.register_citizen", actor=actor, target=citizen,
               details={"village": village.code, "possible_duplicates": len(candidates)})
    return citizen, candidates


# --- duplicates ----------------------------------------------------------------------
def score_pair(a: Citizen, b: Citizen) -> tuple[Decimal, list[str]]:
    reasons = []
    name_ratio = SequenceMatcher(None, a.search_name, b.search_name).ratio()
    # Names are often recorded in different orders.
    swapped = SequenceMatcher(None, normalise_name(a.family_name, a.given_name), b.search_name).ratio()
    ratio = max(name_ratio, swapped)
    score = Decimal(str(round(ratio * 0.7, 3)))
    if ratio >= 0.85:
        reasons.append(f"similar names ({ratio:.0%})")
    if a.date_of_birth and a.date_of_birth == b.date_of_birth:
        score += Decimal("0.2")
        reasons.append("same date of birth")
    if a.sex == b.sex and a.sex != "unknown":
        score += Decimal("0.1")
        reasons.append("same sex")
    return min(score, Decimal("1.000")), reasons


def flag_duplicates(citizen: Citizen) -> list[DuplicateCandidate]:
    """Compare with active records born the same day (indexed), or with the same name if no birth date."""
    pool = Citizen.objects.filter(status=Citizen.Status.ACTIVE).exclude(pk=citizen.pk)
    if citizen.date_of_birth:
        pool = pool.filter(date_of_birth=citizen.date_of_birth)
    else:
        pool = pool.filter(search_name=citizen.search_name)
    found = []
    for other in pool[:500]:
        score, reasons = score_pair(citizen, other)
        if score >= DUPLICATE_THRESHOLD:
            a, b = sorted([citizen, other], key=lambda c: c.pk)
            candidate, _ = DuplicateCandidate.objects.get_or_create(
                citizen_a=a, citizen_b=b, defaults={"score": score, "reasons": reasons}
            )
            found.append(candidate)
    return found


def resolve_duplicate(*, actor, candidate: DuplicateCandidate, is_duplicate: bool, keep: Citizen | None = None,
                      note: str = "") -> DuplicateCandidate:
    """Dismiss a candidate, or merge the other record into ``keep``."""
    for c in (candidate.citizen_a, candidate.citizen_b):
        _require(actor, "registry.resolve_duplicates", c.village, "registry.resolve_duplicate", target=candidate)
    if candidate.status != DuplicateCandidate.Status.OPEN:
        raise ValidationError("This candidate has already been resolved.")
    with transaction.atomic():
        if is_duplicate:
            if keep not in (candidate.citizen_a, candidate.citizen_b):
                raise ValidationError({"keep": "Choose which of the two records to keep."})
            other = candidate.citizen_b if keep == candidate.citizen_a else candidate.citizen_a
            _merge(keep, other, actor)
            candidate.status = DuplicateCandidate.Status.CONFIRMED
        else:
            candidate.status = DuplicateCandidate.Status.DISMISSED
        candidate.resolved_by = actor
        candidate.resolved_at = timezone.now()
        candidate.resolution_note = note
        candidate.save()
        record("registry.resolve_duplicate", actor=actor, target=candidate,
               details={"is_duplicate": is_duplicate, "kept": str(keep.public_id) if keep else None})
    return candidate


def _merge(keep: Citizen, other: Citizen, actor) -> None:
    if other.user_id and keep.user_id:
        raise ValidationError("Both records have self-service accounts; resolve the accounts first.")
    today = timezone.localdate()
    CitizenIdentifier.objects.filter(citizen=other).update(citizen=keep)
    for contact in other.contacts.all():
        if not keep.contacts.filter(kind=contact.kind, value=contact.value).exists():
            contact.citizen = keep
            contact.is_primary = False
            contact.save()
    HouseholdMembership.objects.filter(citizen=other, end_date__isnull=True).update(
        end_date=today, end_reason=f"Record merged into {keep.public_id}")
    ResidencyRecord.objects.filter(citizen=other, end_date__isnull=True).update(
        end_date=today, reason="Record merged")
    if other.user_id and not keep.user_id:
        keep.user_id, other.user_id = other.user_id, None
        other.save(update_fields=["user"])
        keep.save(update_fields=["user"])
    other.status = Citizen.Status.MERGED
    other.merged_into = keep
    other.save(update_fields=["status", "merged_into", "updated_at"])


# --- households ----------------------------------------------------------------------
def create_household(*, actor, village, head: Citizen, address_description="") -> Household:
    _require(actor, "registry.manage", village, "registry.create_household")
    _check_can_join(head, village)
    with transaction.atomic():
        household = Household.objects.create(village=village, address_description=address_description,
                                             created_by=actor)
        HouseholdMembership.objects.create(household=household, citizen=head, relationship=Relationship.HEAD,
                                           recorded_by=actor)
        record("registry.create_household", actor=actor, target=household, details={"village": village.code})
    return household


def _check_can_join(citizen: Citizen, village):
    if citizen.status != Citizen.Status.ACTIVE:
        raise ValidationError("Only active citizen records can join a household.")
    if citizen.village_id != village.pk:
        raise ValidationError("The citizen does not reside in this household's village. Record the move first.")
    if HouseholdMembership.objects.filter(citizen=citizen, end_date__isnull=True).exists():
        raise ValidationError("The citizen already belongs to a household. End that membership first.")


def add_member(*, actor, household: Household, citizen: Citizen, relationship: str) -> HouseholdMembership:
    _require(actor, "registry.manage", household.village, "registry.add_member", target=household)
    if household.status != Household.Status.ACTIVE:
        raise ValidationError("The household is dissolved.")
    if relationship == Relationship.HEAD and household.head is not None:
        raise ValidationError("The household already has a head. Use change-head instead.")
    _check_can_join(citizen, household.village)
    membership = HouseholdMembership.objects.create(household=household, citizen=citizen,
                                                    relationship=relationship, recorded_by=actor)
    record("registry.add_member", actor=actor, target=household,
           details={"citizen": str(citizen.public_id), "relationship": relationship})
    return membership


def end_membership(*, actor, membership: HouseholdMembership, reason: str, on: datetime.date | None = None):
    _require(actor, "registry.manage", membership.household.village, "registry.end_membership",
             target=membership.household)
    if membership.end_date is not None:
        raise ValidationError("This membership has already ended.")
    if not reason.strip():
        raise ValidationError({"reason": "A reason is required."})
    if membership.relationship == Relationship.HEAD and membership.household.memberships.filter(
            end_date__isnull=True).exclude(pk=membership.pk).exists():
        raise ValidationError("Appoint a new head before the current head leaves.")
    with transaction.atomic():
        membership.end_date = on or timezone.localdate()
        membership.end_reason = reason
        membership.save()
        household = membership.household
        if not household.memberships.filter(end_date__isnull=True).exists():
            household.status = Household.Status.DISSOLVED
            household.dissolved_on = membership.end_date
            household.save()
        record("registry.end_membership", actor=actor, target=household,
               details={"citizen": str(membership.citizen.public_id), "reason": reason})
    return membership


def change_head(*, actor, household: Household, new_head: Citizen, former_head_relationship: str) -> Household:
    _require(actor, "registry.manage", household.village, "registry.change_head", target=household)
    if former_head_relationship == Relationship.HEAD:
        raise ValidationError({"former_head_relationship": "Choose the former head's new relationship."})
    new_m = household.memberships.filter(citizen=new_head, end_date__isnull=True).first()
    if new_m is None:
        raise ValidationError("The new head must already be a member of the household.")
    old_m = household.memberships.filter(end_date__isnull=True, relationship=Relationship.HEAD).first()
    today = timezone.localdate()
    with transaction.atomic():
        for m in filter(None, [old_m, new_m]):
            m.end_date = today
            m.end_reason = "Change of head of household"
            m.save()
        HouseholdMembership.objects.create(household=household, citizen=new_head, relationship=Relationship.HEAD,
                                           recorded_by=actor)
        if old_m and old_m.citizen_id != new_head.pk:
            HouseholdMembership.objects.create(household=household, citizen=old_m.citizen,
                                               relationship=former_head_relationship, recorded_by=actor)
        record("registry.change_head", actor=actor, target=household, details={"new_head": str(new_head.public_id)})
    return household


# --- residency -------------------------------------------------------------------------
def move_citizen(*, actor, citizen: Citizen, new_village, reason: str, on: datetime.date | None = None) -> Citizen:
    """
    Record that a citizen moved. The authority over the citizen's CURRENT
    village records it: that office holds the record, and it prevents an
    officer elsewhere from pulling arbitrary people into their area.
    The citizen leaves their household (households do not span villages).
    """
    _require(actor, "registry.manage", citizen.village, "registry.move_citizen", target=citizen)
    if citizen.status != Citizen.Status.ACTIVE:
        raise ValidationError("Only active records can move.")
    if citizen.village_id == new_village.pk:
        raise ValidationError("The citizen already lives in this village.")
    on = on or timezone.localdate()
    with transaction.atomic():
        ResidencyRecord.objects.filter(citizen=citizen, end_date__isnull=True).update(end_date=on)
        ResidencyRecord.objects.create(citizen=citizen, village=new_village, start_date=on, reason=reason,
                                       recorded_by=actor)
        membership = citizen.active_membership
        if membership is not None:
            if membership.relationship == Relationship.HEAD and membership.household.memberships.filter(
                    end_date__isnull=True).exclude(pk=membership.pk).exists():
                raise ValidationError("The citizen is head of a household with other members. "
                                      "Move the whole household or appoint a new head first.")
            membership.end_date = on
            membership.end_reason = f"Moved to {new_village.name}"
            membership.save()
            if not membership.household.memberships.filter(end_date__isnull=True).exists():
                membership.household.status = Household.Status.DISSOLVED
                membership.household.dissolved_on = on
                membership.household.save()
        old_village = citizen.village
        citizen.village = new_village
        citizen.save(update_fields=["village", "updated_at"])
        record("registry.move_citizen", actor=actor, target=citizen,
               details={"from": old_village.code, "to": new_village.code, "reason": reason})
    return citizen


def move_household(*, actor, household: Household, new_village, reason: str) -> Household:
    _require(actor, "registry.manage", household.village, "registry.move_household", target=household)
    if household.village_id == new_village.pk:
        raise ValidationError("The household is already in this village.")
    today = timezone.localdate()
    with transaction.atomic():
        for m in household.memberships.filter(end_date__isnull=True).select_related("citizen"):
            ResidencyRecord.objects.filter(citizen=m.citizen, end_date__isnull=True).update(end_date=today)
            ResidencyRecord.objects.create(citizen=m.citizen, village=new_village, start_date=today,
                                           reason=f"Household move: {reason}", recorded_by=actor)
            m.citizen.village = new_village
            m.citizen.save(update_fields=["village", "updated_at"])
        old = household.village
        household.village = new_village
        household.save(update_fields=["village", "updated_at"])
        record("registry.move_household", actor=actor, target=household,
               details={"from": old.code, "to": new_village.code, "reason": reason})
    return household


# --- verification and corrections ----------------------------------------------------------
def record_verification(*, actor, citizen: Citizen, method: str, outcome: str, reference: str = "",
                        notes: str = "") -> CitizenVerification:
    _require(actor, "registry.verify", citizen.village, "registry.verify", target=citizen)
    with transaction.atomic():
        v = CitizenVerification.objects.create(citizen=citizen, method=method, outcome=outcome,
                                               reference=reference, notes=notes, verified_by=actor)
        if outcome == CitizenVerification.Outcome.VERIFIED:
            citizen.verification_status = Citizen.Verification.VERIFIED
        elif outcome == CitizenVerification.Outcome.FAILED:
            citizen.verification_status = Citizen.Verification.DISPUTED
        citizen.save(update_fields=["verification_status", "updated_at"])
        record("registry.verify", actor=actor, target=citizen, details={"method": method, "outcome": outcome})
    return v


def request_correction(*, actor, citizen: Citizen, field_name: str, new_value: str, reason: str,
                       evidence_reference: str = "") -> RecordCorrection:
    _require(actor, "registry.request_correction", citizen.village, "registry.request_correction", target=citizen)
    if field_name not in CORRECTABLE_FIELDS:
        raise ValidationError({"field_name": f"Correctable fields: {', '.join(CORRECTABLE_FIELDS)}"})
    if not reason.strip():
        raise ValidationError({"reason": "A reason is required."})
    old = getattr(citizen, field_name)
    correction = RecordCorrection.objects.create(
        citizen=citizen, field_name=field_name, old_value="" if old is None else str(old), new_value=new_value,
        reason=reason, evidence_reference=evidence_reference, requested_by=actor,
    )
    record("registry.request_correction", actor=actor, target=citizen,
           details={"field": field_name, "correction": str(correction.public_id)})
    return correction


def review_correction(*, actor, correction: RecordCorrection, approve: bool, comment: str = "") -> RecordCorrection:
    """A different authorised person approves or rejects. Approval applies the change."""
    citizen = correction.citizen
    _require(actor, "registry.approve_correction", citizen.village, "registry.review_correction",
             target=correction)
    if correction.status != RecordCorrection.Status.PENDING:
        raise ValidationError("This correction has already been reviewed.")
    if actor is not None and actor.pk == correction.requested_by_id:
        raise PermissionDenied("A correction must be reviewed by someone other than the requester.")
    with transaction.atomic():
        if approve:
            current = getattr(citizen, correction.field_name)
            if ("" if current is None else str(current)) != correction.old_value:
                raise ValidationError("The record changed since this correction was requested. Request it again.")
            value = correction.new_value
            if correction.field_name == "date_of_birth":
                value = datetime.date.fromisoformat(value)
            setattr(citizen, correction.field_name, value)
            citizen.full_clean(exclude=["search_name"])
            citizen.save()
            correction.status = RecordCorrection.Status.APPROVED
        else:
            correction.status = RecordCorrection.Status.REJECTED
        correction.reviewed_by = actor
        correction.reviewed_at = timezone.now()
        correction.review_comment = comment
        correction.save()
        record("registry.review_correction", actor=actor, target=correction,
               details={"approved": approve, "field": correction.field_name})
    return correction


def record_death_or_emigration(*, actor, citizen: Citizen, status: str, reason: str) -> Citizen:
    if status not in (Citizen.Status.DECEASED, Citizen.Status.EMIGRATED):
        raise ValidationError({"status": "Status must be deceased or emigrated."})
    _require(actor, "registry.verify", citizen.village, "registry.change_status", target=citizen)
    with transaction.atomic():
        today = timezone.localdate()
        m = citizen.active_membership
        if m and m.relationship == Relationship.HEAD and m.household.memberships.filter(
                end_date__isnull=True).exclude(pk=m.pk).exists():
            raise ValidationError("Appoint a new head of household first.")
        HouseholdMembership.objects.filter(citizen=citizen, end_date__isnull=True).update(
            end_date=today, end_reason=reason)
        ResidencyRecord.objects.filter(citizen=citizen, end_date__isnull=True).update(end_date=today, reason=reason)
        citizen.status = status
        citizen.save(update_fields=["status", "updated_at"])
        record("registry.change_status", actor=actor, target=citizen, details={"status": status, "reason": reason})
    return citizen
