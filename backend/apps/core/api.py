"""Small helpers shared by the API views of every module."""
from rest_framework.exceptions import NotFound, ValidationError

from apps.geography.models import UNIT_MODELS


def unit_by_code(level: str, code: str | None, *, field: str | None = None):
    """Fetch an ACTIVE administrative unit by level and code, or raise a 400."""
    field = field or f"{level}_code"
    if not code:
        raise ValidationError({field: "This field is required."})
    unit = UNIT_MODELS[level].objects.filter(code=code, valid_to__isnull=True).first()
    if unit is None:
        raise ValidationError({field: f"No active {level} with code {code}."})
    return unit


def any_unit_by_code(code: str | None, *, field: str = "unit_code"):
    """Find an active unit at any level by its (globally unique) code."""
    if not code:
        return None
    for model in UNIT_MODELS.values():
        unit = model.objects.filter(code=code, valid_to__isnull=True).first()
        if unit is not None:
            return unit
    raise ValidationError({field: f"No active administrative unit with code {code}."})


def get_by_public_id(queryset, public_id, *, label="record"):
    try:
        return queryset.get(public_id=public_id)
    except (queryset.model.DoesNotExist, ValueError, TypeError):
        raise NotFound(f"No {label} found with this ID in your area.") from None


def unit_summary(unit):
    if unit is None:
        return {"level": "national", "code": None, "name": "Rwanda"}
    return {"level": unit.level, "code": unit.code, "name": unit.name}
