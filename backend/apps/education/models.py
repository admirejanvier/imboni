"""
Education coordination (Module 5). Education support *applications* are
service requests (see the demo catalogue); this app holds schools and
enrolment verification. As with health, "not enrolled" can only be recorded
with a reference from the school or an authorised source; missing information
is UNKNOWN.
"""
from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import PublicIdModel, TimeStampedModel


class School(TimeStampedModel, PublicIdModel):
    class Level(models.TextChoices):
        NURSERY = "nursery", "Nursery"
        PRIMARY = "primary", "Primary"
        SECONDARY = "secondary", "Secondary"
        TVET = "tvet", "TVET"
        HIGHER = "higher", "Higher education"

    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=200)
    level = models.CharField(max_length=10, choices=Level.choices)
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, related_name="schools")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class EnrolmentVerification(PublicIdModel):
    class Status(models.TextChoices):
        ENROLLED = "enrolled", "Enrolled"
        NOT_ENROLLED = "not_enrolled", "Not enrolled"
        UNKNOWN = "unknown", "Unknown"

    class Method(models.TextChoices):
        SCHOOL_LETTER = "school_letter", "Letter or report from the school"
        SCHOOL_CONTACT = "school_contact", "Confirmed directly with the school"
        INTEGRATION = "integration", "Authorised integration"

    student = models.ForeignKey("registry.Citizen", on_delete=models.PROTECT, related_name="enrolment_checks")
    school = models.ForeignKey(School, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    academic_year = models.CharField(max_length=9)
    status = models.CharField(max_length=15, choices=Status.choices)
    method = models.CharField(max_length=15, choices=Method.choices)
    reference = models.CharField(max_length=120, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    verified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-verified_at"]
        constraints = [
            models.CheckConstraint(condition=Q(status="unknown") | ~Q(reference=""),
                                   name="enrolment_definitive_answer_needs_reference"),
            models.CheckConstraint(condition=~Q(status="enrolled") | Q(school__isnull=False),
                                   name="enrolment_enrolled_needs_school"),
        ]
