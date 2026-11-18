"""
Role-based access control combined with administrative-area scope (Module 16).

* ``Capability`` - a named permission such as ``geography.view``.
* ``Role``       - a bundle of capabilities that is held at one administrative level.
* ``RoleAssignment`` - "user U holds role R in administrative unit X", with a
  validity period and revocation history. Role and scope are deliberately one
  record (see ADR 0003): a permission is always granted *somewhere*.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import AccountType
from apps.core.models import PublicIdModel, TimeStampedModel
from apps.geography.models import LEVEL_ORDER, UNIT_MODELS, AdministrativeLevel


class Sensitivity(models.TextChoices):
    STANDARD = "standard", "Standard"
    PERSONAL = "personal", "Personal data"
    SENSITIVE = "sensitive", "Sensitive (e.g. social protection, health)"


class Capability(models.Model):
    code = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255)
    sensitivity = models.CharField(max_length=10, choices=Sensitivity.choices, default=Sensitivity.STANDARD)

    class Meta:
        ordering = ["code"]
        verbose_name_plural = "capabilities"

    def __str__(self):
        return self.code


class Role(TimeStampedModel):
    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    level = models.CharField(max_length=20, choices=AdministrativeLevel.choices)
    account_type = models.CharField(max_length=10, choices=AccountType.choices, default=AccountType.STAFF)
    requires_mfa = models.BooleanField(
        default=False, help_text="Holders must use multi-factor authentication (enforcement: Phase 3b)."
    )
    is_active = models.BooleanField(default=True)
    capabilities = models.ManyToManyField(Capability, related_name="roles", blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.name


_SCOPE_FIELDS = [lvl for lvl in LEVEL_ORDER if lvl != AdministrativeLevel.NATIONAL]


def _scope_shape_constraint():
    """Exactly the foreign key matching ``level`` is set; all others are empty."""
    condition = Q()
    for level in LEVEL_ORDER:
        shape = {f"{f}__isnull": (f != level) for f in _SCOPE_FIELDS}
        condition |= Q(level=level, **shape)
    return models.CheckConstraint(condition=condition, name="role_assignment_scope_matches_level")


class ActiveAssignmentQuerySet(models.QuerySet):
    def active(self, at=None):
        at = at or timezone.now()
        return self.filter(
            Q(valid_until__isnull=True) | Q(valid_until__gt=at),
            revoked_at__isnull=True,
            valid_from__lte=at,
            role__is_active=True,
            user__is_active=True,
        )


class RoleAssignment(TimeStampedModel, PublicIdModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="role_assignments")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="assignments")
    level = models.CharField(
        max_length=20, choices=AdministrativeLevel.choices, help_text="Copied from the role; enforced in the database."
    )
    province = models.ForeignKey("geography.Province", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    district = models.ForeignKey("geography.District", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    sector = models.ForeignKey("geography.Sector", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    cell = models.ForeignKey("geography.Cell", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    valid_from = models.DateTimeField(default=timezone.now)
    valid_until = models.DateTimeField(null=True, blank=True)
    reference = models.CharField(
        max_length=255, blank=True, help_text="Appointment letter or decision that authorises this assignment."
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    revocation_reason = models.CharField(max_length=255, blank=True)

    objects = ActiveAssignmentQuerySet.as_manager()

    class Meta:
        ordering = ["-valid_from"]
        constraints = [
            _scope_shape_constraint(),
            models.CheckConstraint(
                condition=Q(valid_until__isnull=True) | Q(valid_until__gt=models.F("valid_from")),
                name="role_assignment_valid_range",
            ),
        ]
        indexes = [models.Index(fields=["user", "revoked_at"])]

    def __str__(self):
        unit = self.scope_unit
        return f"{self.user} as {self.role} ({unit if unit else 'national'})"

    @property
    def scope_unit(self):
        if self.level == AdministrativeLevel.NATIONAL:
            return None
        return getattr(self, self.level)

    @property
    def scope_unit_id(self):
        if self.level == AdministrativeLevel.NATIONAL:
            return None
        return getattr(self, f"{self.level}_id")

    def set_scope(self, unit) -> None:
        """Set ``level`` and the matching foreign key from a unit (None = national)."""
        for field in _SCOPE_FIELDS:
            setattr(self, field, None)
        if unit is None:
            self.level = AdministrativeLevel.NATIONAL
        else:
            self.level = unit.level
            setattr(self, unit.level, unit)

    def clean(self):
        super().clean()
        errors = {}
        if self.role_id:
            if self.level != self.role.level:
                errors["level"] = f"Role '{self.role.code}' must be held at {self.role.level} level, not {self.level}."
            if self.user_id and self.user.account_type != self.role.account_type:
                errors["role"] = f"Role '{self.role.code}' is for {self.role.account_type} accounts only."
        unit = self.scope_unit
        if unit is not None and not unit.is_active:
            errors[self.level] = "Cannot assign a role in a retired administrative unit."
        if errors:
            raise ValidationError(errors)

    @property
    def is_current(self) -> bool:
        now = timezone.now()
        return (
            self.revoked_at is None
            and self.valid_from <= now
            and (self.valid_until is None or self.valid_until > now)
        )


# Sanity check at import time: every scoped level has a geography model.
assert set(_SCOPE_FIELDS) == set(UNIT_MODELS), "Scope fields and geography models are out of sync"
