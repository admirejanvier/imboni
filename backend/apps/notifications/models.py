"""Communication and notifications (Module 13)."""
from django.conf import settings
from django.db import models

from apps.core.models import PublicIdModel, TimeStampedModel
from apps.geography.area import AreaMixin


class Channel(models.TextChoices):
    IN_APP = "in_app", "In-app"
    SMS = "sms", "SMS"
    EMAIL = "email", "Email"


class Notification(PublicIdModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        SIMULATED = "simulated", "Simulated (no gateway configured)"
        FAILED = "failed", "Failed"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
                                  related_name="notifications")
    destination = models.CharField(max_length=254, blank=True, help_text="Phone or email for SMS/email.")
    channel = models.CharField(max_length=10, choices=Channel.choices, default=Channel.IN_APP)
    title = models.CharField(max_length=200)
    body = models.TextField()
    related_type = models.CharField(max_length=60, blank=True)
    related_id = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "channel", "read_at"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(recipient__isnull=False) | ~models.Q(destination=""),
                name="notification_has_recipient_or_destination",
            ),
        ]


class Announcement(AreaMixin, TimeStampedModel, PublicIdModel):
    class Priority(models.TextChoices):
        NORMAL = "normal", "Normal"
        EMERGENCY = "emergency", "Emergency"

    title = models.CharField(max_length=200)
    body = models.TextField()
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    audience_staff = models.BooleanField(default=True)
    audience_citizens = models.BooleanField(default=True)
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recipients_count = models.PositiveIntegerField(default=0)

    class Meta(AreaMixin.Meta):
        ordering = ["-created_at"]
