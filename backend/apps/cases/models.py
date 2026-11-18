"""
Complaints and case management (Module 8).

A case is located in a village and handled at a *current level*. It starts at
the lowest level able to deal with it and is escalated upward
(village -> cell -> sector -> district -> national) only when needed, so not
every case passes through all levels.
"""
import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import PublicIdModel, TimeStampedModel
from apps.geography.models import AdministrativeLevel

ESCALATION_ORDER = [
    AdministrativeLevel.VILLAGE, AdministrativeLevel.CELL, AdministrativeLevel.SECTOR,
    AdministrativeLevel.DISTRICT, AdministrativeLevel.NATIONAL,
]


def _case_reference():
    return f"CASE-{timezone.now():%Y}-{secrets.token_hex(3).upper()}"


class Case(TimeStampedModel, PublicIdModel):
    class Type(models.TextChoices):
        COMPLAINT = "complaint", "Complaint about a service"
        INCIDENT = "incident", "Community incident"
        INFRASTRUCTURE = "infrastructure", "Infrastructure problem"
        LAND_DISPUTE = "land_dispute", "Land or boundary dispute"
        SOCIAL_PROTECTION = "social_protection", "Social protection case"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"
        REJECTED = "rejected", "Rejected"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    SENSITIVE_TYPES = {Type.SOCIAL_PROTECTION}
    OPEN_STATUSES = {Status.OPEN, Status.IN_PROGRESS}

    reference = models.CharField(max_length=20, unique=True, default=_case_reference, editable=False)
    case_type = models.CharField(max_length=20, choices=Type.choices)
    title = models.CharField(max_length=200)
    description = models.TextField()
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, related_name="cases")
    current_level = models.CharField(max_length=20, choices=AdministrativeLevel.choices,
                                     default=AdministrativeLevel.VILLAGE)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    is_sensitive = models.BooleanField(default=False)
    reporter = models.ForeignKey("registry.Citizen", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="reported_cases")
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="+")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="assigned_cases")
    asset = models.ForeignKey("infrastructure.InfrastructureAsset", on_delete=models.PROTECT, null=True,
                              blank=True, related_name="issues")
    parcel_reference = models.CharField(max_length=40, blank=True,
                                        help_text="Land parcel UPI as stated by the reporter (land cases).")
    client_reference = models.UUIDField(null=True, blank=True, unique=True,
                                        help_text="Client-generated ID making offline re-submission idempotent.")
    resolution = models.TextField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "current_level"]), models.Index(fields=["case_type", "status"])]

    def __str__(self):
        return f"{self.reference} {self.title}"

    def save(self, *args, **kwargs):
        if self.case_type in self.SENSITIVE_TYPES:
            self.is_sensitive = True
        super().save(*args, **kwargs)

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    @property
    def next_level(self):
        i = ESCALATION_ORDER.index(self.current_level)
        return ESCALATION_ORDER[i + 1] if i + 1 < len(ESCALATION_ORDER) else None


class CaseNote(models.Model):
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = models.TextField()
    is_internal = models.BooleanField(default=True, help_text="Internal notes are never shown to citizens.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class CaseEvent(models.Model):
    """Append-only history of everything that happened to a case."""

    class Kind(models.TextChoices):
        CREATED = "created", "Created"
        ASSIGNED = "assigned", "Assigned"
        ESCALATED = "escalated", "Escalated"
        STATUS = "status", "Status changed"
        REFERRED = "referred", "Referred to an institution"
        NOTE = "note", "Note added"

    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                              related_name="+")
    from_value = models.CharField(max_length=60, blank=True)
    to_value = models.CharField(max_length=60, blank=True)
    comment = models.TextField(blank=True)
    visible_to_reporter = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Case events are append-only.")
        super().save(*args, **kwargs)
