from django.conf import settings
from django.db import models

from apps.core.models import PublicIdModel


class IntegrationLog(PublicIdModel):
    """
    One call (or attempted call) to an external system. Personal data is not
    stored here: subject identifiers are kept only as a salted hash.
    """

    class Status(models.TextChoices):
        SUCCESS = "success", "Success"
        FAILURE = "failure", "Failed"
        UNAVAILABLE = "unavailable", "System unavailable"
        NOT_CONFIGURED = "not_configured", "No approved integration configured"

    system = models.CharField(max_length=40, db_index=True)
    operation = models.CharField(max_length=60)
    status = models.CharField(max_length=15, choices=Status.choices)
    subject_hash = models.CharField(max_length=64, blank=True)
    external_reference = models.CharField(max_length=120, blank=True)
    error = models.CharField(max_length=255, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    initiated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="+")
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-occurred_at"]
