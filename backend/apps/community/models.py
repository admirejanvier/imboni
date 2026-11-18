"""Community meetings, attendance and development projects (Module 14)."""
from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import PublicIdModel, TimeStampedModel
from apps.geography.area import AreaMixin


class CommunityMeeting(AreaMixin, TimeStampedModel, PublicIdModel):
    class Type(models.TextChoices):
        INTEKO = "inteko_rusange", "Community assembly (Inteko z'Abaturage)"
        UMUGANDA = "umuganda", "Community work (Umuganda)"
        OTHER = "other", "Other meeting"

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        HELD = "held", "Held"
        CANCELLED = "cancelled", "Cancelled"

    meeting_type = models.CharField(max_length=20, choices=Type.choices)
    title = models.CharField(max_length=200)
    scheduled_for = models.DateTimeField()
    location = models.CharField(max_length=200)
    agenda = models.TextField(blank=True)
    minutes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    organised_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta(AreaMixin.Meta):
        ordering = ["-scheduled_for"]


class MeetingAttendance(models.Model):
    meeting = models.ForeignKey(CommunityMeeting, on_delete=models.CASCADE, related_name="attendance")
    citizen = models.ForeignKey("registry.Citizen", on_delete=models.PROTECT, related_name="+")
    present = models.BooleanField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["meeting", "citizen"], name="attendance_once_per_meeting")]


class CommunityProject(AreaMixin, TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        ONGOING = "ongoing", "Ongoing"
        COMPLETED = "completed", "Completed"
        SUSPENDED = "suspended", "Suspended"

    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    progress_percent = models.PositiveSmallIntegerField(default=0)
    budget_rwf = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta(AreaMixin.Meta):
        ordering = ["-created_at"]
        constraints = AreaMixin.Meta.constraints + [
            models.CheckConstraint(condition=Q(progress_percent__lte=100), name="project_progress_max_100"),
            models.CheckConstraint(condition=Q(end_date__isnull=True) | Q(start_date__isnull=True)
                                   | Q(end_date__gte=models.F("start_date")), name="project_valid_dates"),
        ]


class ProjectUpdate(models.Model):
    project = models.ForeignKey(CommunityProject, on_delete=models.CASCADE, related_name="updates")
    progress_percent = models.PositiveSmallIntegerField()
    note = models.TextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
