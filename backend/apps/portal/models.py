"""
Account linking (Module 15).

A citizen self-registers an account, but it is NOT linked to a registry record
automatically: knowing someone's ID number and birth date is weak proof. A
local officer confirms the person's identity (in person, against their ID) and
approves the link. Until then the account can see nothing personal.
"""
from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import PublicIdModel, TimeStampedModel


class AccountLinkRequest(TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting in-person confirmation"
        APPROVED = "approved", "Linked"
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="link_requests")
    claimed_national_id = models.CharField(max_length=16)
    claimed_given_name = models.CharField(max_length=100)
    claimed_family_name = models.CharField(max_length=100)
    claimed_date_of_birth = models.DateField()
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, related_name="+",
                                help_text="Village where the person says they live; its officers review.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    citizen = models.ForeignKey("registry.Citizen", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user"], condition=Q(status="pending"),
                                    name="link_one_pending_per_user"),
            models.CheckConstraint(condition=~Q(status="approved") | Q(citizen__isnull=False),
                                   name="link_approved_has_citizen"),
        ]
