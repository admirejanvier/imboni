"""
Administrative geography of Rwanda (Module 11).

Hierarchy:  Province -> District -> Sector (Umurenge) -> Cell (Akagari) -> Village (Umudugudu)

Design decisions (see docs/architecture/decisions/0002-administrative-geography.md):

* One table per level, each with a PROTECTed foreign key to its parent. The
  database itself therefore rejects a village without a cell, a cell without a
  sector, and so on.
* Codes are hierarchical: a child's code must start with its parent's code.
* History is preserved. Units are never deleted and never moved to another
  parent by editing. A restructuring retires the old unit (``valid_to``) and
  creates a new one; every change is recorded as an ``AdministrativeChange``.
* Boundaries (PostGIS geometry) are deferred until the PostGIS extension is
  installed; see ADR 0002.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core.models import PublicIdModel, TimeStampedModel


class AdministrativeLevel(models.TextChoices):
    NATIONAL = "national", "National"
    PROVINCE = "province", "Province"
    DISTRICT = "district", "District"
    SECTOR = "sector", "Sector (Umurenge)"
    CELL = "cell", "Cell (Akagari)"
    VILLAGE = "village", "Village (Umudugudu)"


# Ordered from widest to narrowest. National has no table: it is the whole country.
LEVEL_ORDER = [
    AdministrativeLevel.NATIONAL,
    AdministrativeLevel.PROVINCE,
    AdministrativeLevel.DISTRICT,
    AdministrativeLevel.SECTOR,
    AdministrativeLevel.CELL,
    AdministrativeLevel.VILLAGE,
]


def _today():
    return timezone.localdate()


class AdministrativeUnit(TimeStampedModel, PublicIdModel):
    """Fields and rules common to every administrative level."""

    level: str = ""  # set on subclasses
    parent_field: str | None = None  # name of the FK to the parent level

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120)
    valid_from = models.DateField(default=_today)
    valid_to = models.DateField(
        null=True,
        blank=True,
        help_text="Date the unit stopped existing. Empty means the unit is active.",
    )

    class Meta:
        abstract = True
        ordering = ["code"]

    def __str__(self):
        return f"{self.name} ({self.code})"

    @property
    def is_active(self) -> bool:
        return self.valid_to is None

    @property
    def parent(self):
        return getattr(self, self.parent_field) if self.parent_field else None

    def lineage(self) -> dict[str, int]:
        """Map of level -> primary key for this unit and all of its ancestors."""
        result = self.parent.lineage() if self.parent is not None else {}
        result[self.level] = self.pk
        return result

    # --- integrity rules -------------------------------------------------------
    def clean(self):
        super().clean()
        errors = {}
        parent = self.parent if self.parent_field and getattr(self, f"{self.parent_field}_id") else None

        if self.valid_to and self.valid_from and self.valid_to < self.valid_from:
            errors["valid_to"] = "valid_to cannot be earlier than valid_from."

        if parent is not None:
            if not self.code.startswith(parent.code) or self.code == parent.code:
                errors["code"] = (
                    f"Code must start with the parent {parent.level} code '{parent.code}' "
                    "and be longer than it."
                )
            if self.valid_from and self.valid_from < parent.valid_from:
                errors["valid_from"] = f"Unit cannot start before its parent {parent.level}."
            if parent.valid_to and (self.valid_to is None or self.valid_to > parent.valid_to):
                errors["valid_to"] = f"Unit cannot remain active after its parent {parent.level} was retired."

        if self.pk and self.parent_field:
            original_parent_id = (
                type(self).objects.filter(pk=self.pk).values_list(f"{self.parent_field}_id", flat=True).first()
            )
            if original_parent_id is not None and original_parent_id != getattr(self, f"{self.parent_field}_id"):
                errors[self.parent_field] = (
                    "A unit cannot be moved to a different parent. Retire it and create a successor "
                    "so the history is preserved."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        # Geography is low-volume reference data, so validating on every save is
        # affordable and protects against invalid writes from any code path.
        self.full_clean()
        super().save(*args, **kwargs)


def _unit_constraints(prefix: str, parent: str | None):
    constraints = [
        models.CheckConstraint(
            condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")),
            name=f"{prefix}_valid_date_range",
        ),
    ]
    if parent:
        constraints.append(
            models.UniqueConstraint(
                fields=[parent, "name"],
                condition=Q(valid_to__isnull=True),
                name=f"{prefix}_unique_active_name_in_{parent}",
            )
        )
    else:
        constraints.append(
            models.UniqueConstraint(
                fields=["name"],
                condition=Q(valid_to__isnull=True),
                name=f"{prefix}_unique_active_name",
            )
        )
    return constraints


class Province(AdministrativeUnit):
    """Province or the City of Kigali."""

    level = AdministrativeLevel.PROVINCE

    class Meta(AdministrativeUnit.Meta):
        constraints = _unit_constraints("province", None)


class District(AdministrativeUnit):
    level = AdministrativeLevel.DISTRICT
    parent_field = "province"

    province = models.ForeignKey(Province, on_delete=models.PROTECT, related_name="districts")

    class Meta(AdministrativeUnit.Meta):
        constraints = _unit_constraints("district", "province")


class Sector(AdministrativeUnit):
    """Umurenge."""

    level = AdministrativeLevel.SECTOR
    parent_field = "district"

    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name="sectors")

    class Meta(AdministrativeUnit.Meta):
        constraints = _unit_constraints("sector", "district")


class Cell(AdministrativeUnit):
    """Akagari."""

    level = AdministrativeLevel.CELL
    parent_field = "sector"

    sector = models.ForeignKey(Sector, on_delete=models.PROTECT, related_name="cells")

    class Meta(AdministrativeUnit.Meta):
        constraints = _unit_constraints("cell", "sector")


class Village(AdministrativeUnit):
    """Umudugudu."""

    level = AdministrativeLevel.VILLAGE
    parent_field = "cell"

    cell = models.ForeignKey(Cell, on_delete=models.PROTECT, related_name="villages")

    class Meta(AdministrativeUnit.Meta):
        constraints = _unit_constraints("village", "cell")


UNIT_MODELS: dict[str, type[AdministrativeUnit]] = {
    AdministrativeLevel.PROVINCE: Province,
    AdministrativeLevel.DISTRICT: District,
    AdministrativeLevel.SECTOR: Sector,
    AdministrativeLevel.CELL: Cell,
    AdministrativeLevel.VILLAGE: Village,
}


class AdministrativeChange(TimeStampedModel, PublicIdModel):
    """Append-only record of every change to the administrative structure."""

    class ChangeType(models.TextChoices):
        CREATED = "created", "Created"
        RENAMED = "renamed", "Renamed"
        RETIRED = "retired", "Retired"
        TRANSFERRED = "transferred", "Transferred to another parent"
        MERGED = "merged", "Merged"
        SPLIT = "split", "Split"

    change_type = models.CharField(max_length=20, choices=ChangeType.choices)
    level = models.CharField(max_length=20, choices=AdministrativeLevel.choices)
    unit_code = models.CharField(max_length=20, db_index=True)
    effective_date = models.DateField()
    legal_reference = models.CharField(
        max_length=255,
        blank=True,
        help_text="Law, order or official decision that authorised the change.",
    )
    details = models.JSONField(default=dict, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-effective_date", "-created_at"]
        indexes = [models.Index(fields=["level", "unit_code"])]

    def __str__(self):
        return f"{self.get_change_type_display()} {self.level} {self.unit_code} on {self.effective_date}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Administrative change records are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Administrative change records cannot be deleted.")
