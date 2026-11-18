"""
Payment coordination (Module 9).

Imboni does NOT collect or process money. It issues payment *references*
(so a payment made through an approved channel can be matched), and records
the verification of receipts. Collecting payments requires an approved
payment-provider integration (Phase 11) and legal authorisation.
"""
import secrets

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import PublicIdModel, TimeStampedModel


def _payment_reference():
    return f"PAY-{timezone.now():%Y%m}-{secrets.token_hex(4).upper()}"


class PaymentReference(TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting payment"
        VERIFIED = "verified", "Payment verified"
        FAILED = "failed", "Verification failed"
        CANCELLED = "cancelled", "Cancelled"

    reference = models.CharField(max_length=30, unique=True, default=_payment_reference, editable=False)
    payer = models.ForeignKey("registry.Citizen", on_delete=models.PROTECT, related_name="payment_references")
    purpose = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="RWF")
    service_request = models.ForeignKey("services.ServiceRequest", on_delete=models.PROTECT, null=True, blank=True,
                                        related_name="payment_references")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    channel = models.CharField(max_length=80, blank=True, help_text="e.g. bank deposit, mobile money (as reported)")
    external_reference = models.CharField(max_length=100, blank=True)
    receipt_number = models.CharField(max_length=100, blank=True)
    verification_note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="+")
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive"),
            models.CheckConstraint(
                condition=~Q(status="verified") | (~Q(receipt_number="") & Q(verified_by__isnull=False)),
                name="payment_verified_needs_receipt_and_verifier"),
            models.CheckConstraint(
                condition=Q(verified_by__isnull=True) | ~Q(verified_by=models.F("created_by")),
                name="payment_four_eyes"),
        ]
