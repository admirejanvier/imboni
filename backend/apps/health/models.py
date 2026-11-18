"""
Mutuelle de Santé coverage verification (Module 4, Workflow B).

The cardinal rule: an unavailable or missing result is UNKNOWN, never UNPAID.
The database enforces that ``unpaid`` can only come from an authoritative
integration response carrying a reference.
"""
from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import PublicIdModel


class CoverageStatus(models.TextChoices):
    PAID = "paid", "Paid"
    UNPAID = "unpaid", "Unpaid"
    UNKNOWN = "unknown", "Unknown"


class MutuelleVerification(PublicIdModel):
    class Method(models.TextChoices):
        INTEGRATION = "integration", "Authorised integration"
        MANUAL_RECEIPT = "manual_receipt", "Officer inspected an official receipt or card"

    citizen = models.ForeignKey("registry.Citizen", on_delete=models.PROTECT, related_name="mutuelle_checks")
    coverage_period = models.CharField(max_length=9, help_text="e.g. 2026-2027")
    status = models.CharField(max_length=10, choices=CoverageStatus.choices)
    method = models.CharField(max_length=20, choices=Method.choices)
    source = models.CharField(max_length=120)
    reference = models.CharField(max_length=120, blank=True)
    explanation = models.CharField(max_length=255, blank=True)
    integration_log = models.ForeignKey("integrations.IntegrationLog", on_delete=models.PROTECT, null=True,
                                        blank=True, related_name="+")
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    verified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-verified_at"]
        indexes = [models.Index(fields=["citizen", "coverage_period", "verified_at"])]
        constraints = [
            models.CheckConstraint(
                condition=~Q(status="unpaid") | (Q(method="integration") & ~Q(reference="")),
                name="mutuelle_unpaid_only_from_authoritative_source",
            ),
            models.CheckConstraint(
                condition=~Q(method="manual_receipt") | Q(status__in=["paid", "unknown"]),
                name="mutuelle_manual_check_cannot_conclude_unpaid",
            ),
            models.CheckConstraint(condition=Q(coverage_period__regex=r"^\d{4}-\d{4}$"),
                                   name="mutuelle_period_format"),
        ]
