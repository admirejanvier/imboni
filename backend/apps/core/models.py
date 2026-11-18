"""Abstract base models shared by every Imboni module."""
import uuid

from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PublicIdModel(models.Model):
    """
    Adds a random UUID used in URLs and API responses.

    Internal integer primary keys stay private so record counts and
    creation order are not exposed to API clients.
    """

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    class Meta:
        abstract = True


class BackupRecord(models.Model):
    """Every backup and every restore test, so recoverability is evidenced, not assumed."""

    class Kind(models.TextChoices):
        BACKUP = "backup", "Backup"
        RESTORE_TEST = "restore_test", "Restore test"

    class Status(models.TextChoices):
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    kind = models.CharField(max_length=15, choices=Kind.choices)
    status = models.CharField(max_length=10, choices=Status.choices)
    file_name = models.CharField(max_length=255)
    size_bytes = models.BigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    details = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-finished_at"]


class RetentionPolicy(models.Model):
    """
    How long each category of record is kept, and why. DRAFT values: they must
    be set with legal counsel under Rwanda's data protection law before any
    real-data deployment. Enforcement (archival/deletion jobs) comes with Phase 13.
    """

    resource = models.CharField(max_length=100, unique=True)
    retention_days = models.PositiveIntegerField(null=True, blank=True, help_text="Empty = keep permanently.")
    action_after = models.CharField(max_length=20, choices=[("archive", "Archive"), ("anonymise", "Anonymise"),
                                                            ("delete", "Delete"), ("review", "Review")])
    legal_basis = models.CharField(max_length=255)
    is_draft = models.BooleanField(default=True)

    class Meta:
        ordering = ["resource"]
        verbose_name_plural = "retention policies"

    def __str__(self):
        return self.resource


DRAFT_RETENTION = [
    ("audit.auditlog", 3650, "archive", "Accountability of administrative actions (to be confirmed)"),
    ("audit.dataaccesslog", 3650, "archive", "Data protection accountability (to be confirmed)"),
    ("integrations.integrationlog", 730, "delete", "Operational troubleshooting (to be confirmed)"),
    ("notifications.notification", 365, "delete", "Service communication (to be confirmed)"),
    ("services.document", None, "review", "Depends on the service's legal basis (to be confirmed)"),
    ("registry.citizen", None, "review", "Administrative registry (to be confirmed)"),
]


def bootstrap_retention():
    for resource, days, action, basis in DRAFT_RETENTION:
        RetentionPolicy.objects.get_or_create(resource=resource, defaults={
            "retention_days": days, "action_after": action, "legal_basis": basis, "is_draft": True})
