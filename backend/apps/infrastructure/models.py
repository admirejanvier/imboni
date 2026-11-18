"""
Infrastructure management (Module 10).

Assets are public infrastructure (not personal data). Reported problems are
*cases* of type ``infrastructure`` linked to an asset, so they get the same
escalation, assignment and history as any other case (Workflow D).
Coordinates are plain decimals until PostGIS is installed (ADR 0002).
"""
from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import PublicIdModel, TimeStampedModel

# Approximate bounding box of Rwanda, used to catch typing mistakes.
LAT_MIN, LAT_MAX = -2.90, -1.00
LON_MIN, LON_MAX = 28.80, 30.95


class InfrastructureAsset(TimeStampedModel, PublicIdModel):
    class Type(models.TextChoices):
        ROAD = "road", "Road"
        BRIDGE = "bridge", "Bridge"
        WATER_POINT = "water_point", "Water point"
        ELECTRICITY = "electricity", "Electricity installation"
        PUBLIC_BUILDING = "public_building", "Public building"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPERATIONAL = "operational", "Operational"
        DAMAGED = "damaged", "Damaged / not working"
        UNDER_REPAIR = "under_repair", "Under repair"
        DECOMMISSIONED = "decommissioned", "Decommissioned"

    asset_type = models.CharField(max_length=20, choices=Type.choices)
    name = models.CharField(max_length=200)
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, related_name="assets")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.OPERATIONAL)
    description = models.TextField(blank=True)
    registered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["village", "name"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(latitude__isnull=True) & Q(longitude__isnull=True))
                | (Q(latitude__gte=LAT_MIN) & Q(latitude__lte=LAT_MAX)
                   & Q(longitude__gte=LON_MIN) & Q(longitude__lte=LON_MAX)),
                name="asset_coordinates_inside_rwanda",
            ),
        ]

    def __str__(self):
        return self.name


class MaintenanceRecord(models.Model):
    asset = models.ForeignKey(InfrastructureAsset, on_delete=models.PROTECT, related_name="maintenance")
    case = models.ForeignKey("cases.Case", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    from_status = models.CharField(max_length=15)
    to_status = models.CharField(max_length=15)
    note = models.TextField(blank=True)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
