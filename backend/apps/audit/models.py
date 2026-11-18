"""
Audit trail (Module 16).

Every security-relevant or administrative action is written here. Rows are
append-only at the application level; production should additionally revoke
UPDATE/DELETE on this table from the application database role (see ADR 0004).
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import PublicIdModel


class AuditLog(PublicIdModel):
    class Outcome(models.TextChoices):
        SUCCESS = "success", "Success"
        FAILURE = "failure", "Failure"
        DENIED = "denied", "Denied"

    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text="Empty for anonymous actions such as a failed login.",
    )
    actor_label = models.CharField(
        max_length=150,
        blank=True,
        help_text="Username at the time of the action, kept even if the account changes.",
    )
    action = models.CharField(max_length=100, db_index=True)
    outcome = models.CharField(max_length=10, choices=Outcome.choices, default=Outcome.SUCCESS)
    target_type = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=100, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["actor", "occurred_at"]),
            models.Index(fields=["target_type", "target_id"]),
        ]

    def __str__(self):
        return f"{self.occurred_at:%Y-%m-%d %H:%M} {self.actor_label or 'anonymous'} {self.action} {self.outcome}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Audit records are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Audit records cannot be deleted.")


class AccessPurpose(models.TextChoices):
    """Declared reason for reading personal data. Required on every personal-data request."""

    SERVICE_DELIVERY = "service_delivery", "Processing a service request"
    VERIFICATION = "verification", "Identity or residence verification"
    HOUSEHOLD_MANAGEMENT = "household_management", "Household registration or update"
    CASE_MANAGEMENT = "case_management", "Complaint or case handling"
    CORRECTION = "correction", "Record correction"
    DUPLICATE_RESOLUTION = "duplicate_resolution", "Duplicate record resolution"
    SOCIAL_PROTECTION = "social_protection", "Social protection case work"
    HEALTH_COVERAGE = "health_coverage", "Health insurance coverage verification"
    AUDIT = "audit", "Audit or compliance review"


class DataAccessLog(models.Model):
    """Who read whose personal data, when, and why. Append-only."""

    class Action(models.TextChoices):
        VIEW = "view", "Viewed a record"
        LIST = "list", "Listed or searched records"
        EXPORT = "export", "Exported records"

    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    action = models.CharField(max_length=10, choices=Action.choices)
    purpose = models.CharField(max_length=30, choices=AccessPurpose.choices)
    resource = models.CharField(max_length=100, help_text="e.g. registry.citizen")
    record_ids = models.JSONField(default=list, help_text="Public IDs of the records returned (capped).")
    record_count = models.PositiveIntegerField(default=0)
    query = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [models.Index(fields=["actor", "occurred_at"]), models.Index(fields=["resource", "occurred_at"])]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Data access records are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Data access records cannot be deleted.")
