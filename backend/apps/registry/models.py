"""
Citizen registry (Module 1) and household management (Module 2).

Imboni keeps an *administrative coordination* record of residents. It is not
the national identity system of record (NIDA); identifiers are references to
it. Development uses synthetic people only. See ADR 0006.

Integrity rules enforced by the database:
* an identifier (type + normalised value) belongs to one citizen only;
* a citizen has at most one open residency and one active household membership;
* a household has at most one active head;
* a merged record always points at the record it was merged into;
* a correction cannot be reviewed by the person who requested it.
"""
import re
import secrets
import unicodedata

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core.models import PublicIdModel, TimeStampedModel


def normalise_name(*parts: str) -> str:
    text = " ".join(p for p in parts if p)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def _today():
    return timezone.localdate()


class Sex(models.TextChoices):
    FEMALE = "female", "Female"
    MALE = "male", "Male"
    UNKNOWN = "unknown", "Not recorded"


class Citizen(TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        DECEASED = "deceased", "Deceased"
        EMIGRATED = "emigrated", "Moved abroad"
        MERGED = "merged", "Merged into another record"

    class Verification(models.TextChoices):
        UNVERIFIED = "unverified", "Not yet verified"
        VERIFIED = "verified", "Verified"
        DISPUTED = "disputed", "Verification failed or disputed"

    given_name = models.CharField(max_length=100)
    family_name = models.CharField(max_length=100)
    other_names = models.CharField(max_length=150, blank=True)
    sex = models.CharField(max_length=10, choices=Sex.choices, default=Sex.UNKNOWN)
    date_of_birth = models.DateField(null=True, blank=True)
    date_of_birth_estimated = models.BooleanField(default=False)
    nationality = models.CharField(max_length=2, default="RW", help_text="ISO 3166-1 alpha-2 code.")

    village = models.ForeignKey(
        "geography.Village", on_delete=models.PROTECT, related_name="citizens",
        help_text="Current village of residence. Changed only through the residency service.",
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    merged_into = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    verification_status = models.CharField(
        max_length=12, choices=Verification.choices, default=Verification.UNVERIFIED
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="citizen_record",
        help_text="Linked self-service account (Module 15).",
    )
    search_name = models.CharField(max_length=360, db_index=True, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="+")

    class Meta:
        ordering = ["family_name", "given_name"]
        indexes = [
            models.Index(fields=["date_of_birth"]),
            models.Index(fields=["status", "village"]),
            GinIndex(fields=["search_name"], opclasses=["gin_trgm_ops"], name="citizen_search_name_trgm"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(Q(status="merged") & Q(merged_into__isnull=False))
                | (~Q(status="merged") & Q(merged_into__isnull=True)),
                name="citizen_merged_iff_merged_into",
            ),
            models.CheckConstraint(condition=~Q(merged_into=F("id")), name="citizen_not_merged_into_self"),
        ]

    def __str__(self):
        return self.full_name

    @property
    def full_name(self) -> str:
        return " ".join(p for p in (self.given_name, self.other_names, self.family_name) if p)

    def save(self, *args, **kwargs):
        self.search_name = normalise_name(self.given_name, self.other_names, self.family_name)
        self.nationality = (self.nationality or "").upper()
        super().save(*args, **kwargs)

    @property
    def active_membership(self):
        return self.household_memberships.filter(end_date__isnull=True).select_related("household").first()


class IdentifierType(models.TextChoices):
    NATIONAL_ID = "national_id", "National ID number"
    BIRTH_REGISTRATION = "birth_registration", "Birth registration number"
    PASSPORT = "passport", "Passport number"
    REFUGEE_ID = "refugee_id", "Refugee identity number"


def normalise_identifier(id_type: str, value: str) -> str:
    return re.sub(r"[\s\-]", "", value or "").upper()


def validate_identifier(id_type: str, value: str) -> None:
    normalised = normalise_identifier(id_type, value)
    if not normalised:
        raise ValidationError({"value": "Identifier value is required."})
    if id_type == IdentifierType.NATIONAL_ID and not re.fullmatch(r"\d{16}", normalised):
        raise ValidationError({"value": "A Rwandan national ID number has 16 digits."})
    if len(normalised) > 40 or not re.fullmatch(r"[A-Z0-9/]+", normalised):
        raise ValidationError({"value": "Identifier contains invalid characters."})


class CitizenIdentifier(TimeStampedModel):
    citizen = models.ForeignKey(Citizen, on_delete=models.CASCADE, related_name="identifiers")
    id_type = models.CharField(max_length=20, choices=IdentifierType.choices)
    value = models.CharField(max_length=40)
    normalised_value = models.CharField(max_length=40, editable=False)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["id_type", "normalised_value"], name="identifier_unique_per_type"),
        ]
        indexes = [models.Index(fields=["normalised_value"])]

    def __str__(self):
        return f"{self.get_id_type_display()} {self.masked}"

    @property
    def masked(self) -> str:
        v = self.normalised_value
        return ("•" * max(len(v) - 4, 0)) + v[-4:]

    def clean(self):
        validate_identifier(self.id_type, self.value)

    def save(self, *args, **kwargs):
        self.normalised_value = normalise_identifier(self.id_type, self.value)
        super().save(*args, **kwargs)


class CitizenContact(TimeStampedModel):
    class Kind(models.TextChoices):
        PHONE = "phone", "Phone"
        EMAIL = "email", "Email"

    citizen = models.ForeignKey(Citizen, on_delete=models.CASCADE, related_name="contacts")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    value = models.CharField(max_length=254)
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["citizen", "kind", "value"], name="contact_unique_per_citizen"),
        ]

    def clean(self):
        if self.kind == self.Kind.PHONE:
            self.value = normalise_phone(self.value)


def normalise_phone(value: str) -> str:
    digits = re.sub(r"[^\d+]", "", value or "")
    if digits.startswith("07") and len(digits) == 10:
        digits = "+250" + digits[1:]
    elif digits.startswith("2507") and len(digits) == 12:
        digits = "+" + digits
    if not re.fullmatch(r"\+2507\d{8}", digits):
        raise ValidationError({"value": "Use a Rwandan mobile number, e.g. 0788123456 or +250788123456."})
    return digits


def _household_code():
    return "HH-" + secrets.token_hex(4).upper()


class Household(TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        DISSOLVED = "dissolved", "Dissolved"

    code = models.CharField(max_length=20, unique=True, default=_household_code, editable=False)
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, related_name="households")
    address_description = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    dissolved_on = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="+")

    class Meta:
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(status="dissolved") & Q(dissolved_on__isnull=False))
                | (Q(status="active") & Q(dissolved_on__isnull=True)),
                name="household_dissolved_has_date",
            ),
        ]

    def __str__(self):
        return self.code

    @property
    def head(self):
        m = self.memberships.filter(end_date__isnull=True, relationship=Relationship.HEAD).select_related(
            "citizen").first()
        return m.citizen if m else None


class Relationship(models.TextChoices):
    HEAD = "head", "Head of household"
    SPOUSE = "spouse", "Spouse"
    CHILD = "child", "Child"
    PARENT = "parent", "Parent"
    SIBLING = "sibling", "Sibling"
    GRANDCHILD = "grandchild", "Grandchild"
    OTHER_RELATIVE = "other_relative", "Other relative"
    NON_RELATIVE = "non_relative", "Non-relative"


class HouseholdMembership(TimeStampedModel):
    household = models.ForeignKey(Household, on_delete=models.PROTECT, related_name="memberships")
    citizen = models.ForeignKey(Citizen, on_delete=models.PROTECT, related_name="household_memberships")
    relationship = models.CharField(max_length=20, choices=Relationship.choices)
    start_date = models.DateField(default=_today)
    end_date = models.DateField(null=True, blank=True)
    end_reason = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="+")

    class Meta:
        ordering = ["household", "start_date"]
        constraints = [
            models.UniqueConstraint(fields=["citizen"], condition=Q(end_date__isnull=True),
                                    name="membership_one_active_per_citizen"),
            models.UniqueConstraint(fields=["household"], condition=Q(end_date__isnull=True, relationship="head"),
                                    name="membership_one_active_head"),
            models.CheckConstraint(condition=Q(end_date__isnull=True) | Q(end_date__gte=F("start_date")),
                                   name="membership_valid_dates"),
        ]


class ResidencyRecord(TimeStampedModel):
    citizen = models.ForeignKey(Citizen, on_delete=models.PROTECT, related_name="residency_history")
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, related_name="+")
    start_date = models.DateField(default=_today)
    end_date = models.DateField(null=True, blank=True)
    reason = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="+")

    class Meta:
        ordering = ["citizen", "-start_date"]
        constraints = [
            models.UniqueConstraint(fields=["citizen"], condition=Q(end_date__isnull=True),
                                    name="residency_one_open_per_citizen"),
            models.CheckConstraint(condition=Q(end_date__isnull=True) | Q(end_date__gte=F("start_date")),
                                   name="residency_valid_dates"),
        ]


class CitizenVerification(TimeStampedModel, PublicIdModel):
    class Method(models.TextChoices):
        DOCUMENT_CHECK = "document_check", "Original identity document inspected"
        IN_PERSON = "in_person", "Confirmed in person by local leader"
        AUTHORISED_REGISTRY = "authorised_registry", "Checked against an authorised registry"

    class Outcome(models.TextChoices):
        VERIFIED = "verified", "Verified"
        FAILED = "failed", "Did not match"
        INCONCLUSIVE = "inconclusive", "Inconclusive"

    citizen = models.ForeignKey(Citizen, on_delete=models.PROTECT, related_name="verifications")
    method = models.CharField(max_length=30, choices=Method.choices)
    outcome = models.CharField(max_length=15, choices=Outcome.choices)
    reference = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-created_at"]


CORRECTABLE_FIELDS = ["given_name", "family_name", "other_names", "sex", "date_of_birth", "nationality"]


class RecordCorrection(TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved and applied"
        REJECTED = "rejected", "Rejected"

    citizen = models.ForeignKey(Citizen, on_delete=models.PROTECT, related_name="corrections")
    field_name = models.CharField(max_length=30, choices=[(f, f) for f in CORRECTABLE_FIELDS])
    old_value = models.CharField(max_length=255, blank=True)
    new_value = models.CharField(max_length=255)
    reason = models.TextField()
    evidence_reference = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(reviewed_by__isnull=True) | ~Q(reviewed_by=F("requested_by")),
                                   name="correction_four_eyes"),
        ]


class DuplicateCandidate(TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        OPEN = "open", "Awaiting review"
        CONFIRMED = "confirmed", "Confirmed duplicate (merged)"
        DISMISSED = "dismissed", "Not a duplicate"

    citizen_a = models.ForeignKey(Citizen, on_delete=models.PROTECT, related_name="+")
    citizen_b = models.ForeignKey(Citizen, on_delete=models.PROTECT, related_name="+")
    score = models.DecimalField(max_digits=4, decimal_places=3)
    reasons = models.JSONField(default=list)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="+")
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-score", "-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["citizen_a", "citizen_b"], name="duplicate_pair_unique"),
            models.CheckConstraint(condition=Q(citizen_a__lt=F("citizen_b")), name="duplicate_pair_ordered"),
        ]
