"""
Helpers for records that are *located* in the administrative structure.

* ``village_paths(prefix)``: scope paths for models with a village foreign key.
* ``AreaMixin``: for records that belong to a unit at ANY level (a sector
  meeting, a district announcement). Exactly one of the five unit foreign keys
  is set, matching ``area_level`` (or none, for national items).
"""
from django.db import models
from django.db.models import Q

from .models import LEVEL_ORDER, AdministrativeLevel

UNIT_LEVELS = [lvl for lvl in LEVEL_ORDER if lvl != AdministrativeLevel.NATIONAL]

# How to reach a level's FK from a record whose own unit sits at another level.
_UP = {
    "village": {"village": "village", "cell": "village__cell", "sector": "village__cell__sector",
                "district": "village__cell__sector__district",
                "province": "village__cell__sector__district__province"},
    "cell": {"cell": "cell", "sector": "cell__sector", "district": "cell__sector__district",
             "province": "cell__sector__district__province"},
    "sector": {"sector": "sector", "district": "sector__district", "province": "sector__district__province"},
    "district": {"district": "district", "province": "district__province"},
    "province": {"province": "province"},
}


def village_paths(prefix: str = "village") -> dict[str, str]:
    """Scope paths for a model whose location is a village FK called ``prefix``."""
    return {
        "province": f"{prefix}__cell__sector__district__province",
        "district": f"{prefix}__cell__sector__district",
        "sector": f"{prefix}__cell__sector",
        "cell": f"{prefix}__cell",
        "village": prefix,
    }


def area_paths() -> dict[str, list[str]]:
    """Scope paths for AreaMixin models (and RoleAssignment, which uses the same field names)."""
    paths: dict[str, list[str]] = {lvl: [] for lvl in UNIT_LEVELS}
    for own_level, ups in _UP.items():
        for target_level, lookup in ups.items():
            paths[target_level].append(lookup)
    return paths


def _area_shape_constraint(name: str):
    condition = Q()
    for level in LEVEL_ORDER:
        shape = {f"{f}__isnull": (f != level) for f in UNIT_LEVELS}
        condition |= Q(area_level=level, **shape)
    return models.CheckConstraint(condition=condition, name=name)


class AreaMixin(models.Model):
    area_level = models.CharField(max_length=20, choices=AdministrativeLevel.choices)
    province = models.ForeignKey("geography.Province", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="+")
    district = models.ForeignKey("geography.District", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="+")
    sector = models.ForeignKey("geography.Sector", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="+")
    cell = models.ForeignKey("geography.Cell", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="+")

    class Meta:
        abstract = True
        constraints = [_area_shape_constraint("%(app_label)s_%(class)s_area_matches_level")]

    @property
    def area_unit(self):
        return None if self.area_level == AdministrativeLevel.NATIONAL else getattr(self, self.area_level)

    def set_area(self, unit) -> None:
        for field in UNIT_LEVELS:
            setattr(self, field, None)
        if unit is None:
            self.area_level = AdministrativeLevel.NATIONAL
        else:
            self.area_level = unit.level
            setattr(self, unit.level, unit)

    @property
    def area_label(self) -> str:
        unit = self.area_unit
        return "Rwanda (national)" if unit is None else f"{unit.name} ({AdministrativeLevel(unit.level).label})"


def relevant_area_q(user, capability: str) -> Q:
    """
    Items relevant to a staff member: inside their scope (descendants) OR
    issued by an ancestor of their unit OR national. Used for announcements
    and community activities, which flow downward.
    """
    from apps.access.policy import _assignments_with

    condition = Q(area_level=AdministrativeLevel.NATIONAL)
    paths = area_paths()
    for assignment in _assignments_with(user, capability):
        if assignment.level == AdministrativeLevel.NATIONAL:
            return Q()
        unit = assignment.scope_unit
        for lookup in paths.get(assignment.level, []):
            condition |= Q(**{lookup: unit.pk})
        for level, pk in unit.lineage().items():
            condition |= Q(area_level=level, **{level: pk})
    return condition
