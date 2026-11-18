"""
Social protection referrals (Module 6). SENSITIVE: every read and write needs
the ``social.*`` capabilities, which only cell and sector officers hold.
Programme eligibility and enrolment remain with the administering
institution; Imboni records referrals and their outcomes.
"""
from django.conf import settings
from django.db import models

from apps.core.models import PublicIdModel, TimeStampedModel


class SupportProgramme(TimeStampedModel):
    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    administering_institution = models.CharField(max_length=160)
    is_active = models.BooleanField(default=True)
    is_demo = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ProgrammeReferral(TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        PROPOSED = "proposed", "Proposed locally"
        REFERRED = "referred", "Referred to the programme"
        ACCEPTED = "accepted", "Accepted by the programme"
        DECLINED = "declined", "Declined by the programme"
        CLOSED = "closed", "Closed"

    ALLOWED = {
        Status.PROPOSED: {Status.REFERRED, Status.CLOSED},
        Status.REFERRED: {Status.ACCEPTED, Status.DECLINED, Status.CLOSED},
        Status.ACCEPTED: {Status.CLOSED},
        Status.DECLINED: {Status.CLOSED},
        Status.CLOSED: set(),
    }

    household = models.ForeignKey("registry.Household", on_delete=models.PROTECT, related_name="programme_referrals")
    programme = models.ForeignKey(SupportProgramme, on_delete=models.PROTECT, related_name="referrals")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PROPOSED)
    reason = models.TextField()
    outcome_note = models.TextField(blank=True)
    external_reference = models.CharField(max_length=100, blank=True)
    case = models.ForeignKey("cases.Case", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-created_at"]


DEMO_PROGRAMMES = [
    ("demo-direct-support", "Direct support (demo)", "Administering social protection institution"),
    ("demo-public-works", "Public works (demo)", "Administering social protection institution"),
    ("demo-health-insurance-support", "Health insurance contribution support (demo)",
     "Administering social protection institution"),
]


def bootstrap_programmes():
    for code, name, institution in DEMO_PROGRAMMES:
        SupportProgramme.objects.update_or_create(
            code=code, defaults={"name": name, "administering_institution": institution, "is_demo": True})
