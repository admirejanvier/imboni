"""
Aggregated statistics (Module 12).

Privacy rules:
* Only counts and sums leave this module, never individual records.
* Small-cell suppression: in categories derived from personal records, any
  count from 1 to (threshold - 1) is reported as "<threshold", so people in
  small villages cannot be singled out. Zero is shown as zero.
* Health coverage figures appear only for callers holding ``health.view``.
"""
from __future__ import annotations

from django.conf import settings
from django.db.models import Count, Q, Sum

from apps.cases.models import Case
from apps.community.models import CommunityProject
from apps.geography.area import area_paths, village_paths
from apps.geography.models import UNIT_MODELS, AdministrativeLevel, Cell, District, Province, Sector, Village
from apps.health.models import MutuelleVerification
from apps.infrastructure.models import InfrastructureAsset
from apps.payments.models import PaymentReference
from apps.registry.models import Citizen, Household
from apps.services.models import ServiceRequest

CHILD_MODEL = {None: Province, "province": District, "district": Sector, "sector": Cell, "cell": Village}


def threshold() -> int:
    return getattr(settings, "REPORT_SMALL_CELL_THRESHOLD", 5)


def suppress(value):
    t = threshold()
    if isinstance(value, int) and 0 < value < t:
        return f"<{t}"
    return value


def suppress_dict(d: dict) -> dict:
    return {k: suppress(v) for k, v in d.items()}


def _within(unit, prefix="village") -> Q:
    if unit is None:
        return Q()
    return Q(**{village_paths(prefix)[unit.level]: unit.pk})


def _area_within(unit) -> Q:
    if unit is None:
        return Q()
    q = Q(pk__in=[])
    for lookup in area_paths()[unit.level]:
        q |= Q(**{lookup: unit.pk})
    return q


def _counts(qs, field) -> dict:
    return {row[field]: row["n"] for row in qs.values(field).annotate(n=Count("id")).order_by(field)}


def summary(unit, *, include_health: bool) -> dict:
    citizens = Citizen.objects.filter(_within(unit), status=Citizen.Status.ACTIVE)
    households = Household.objects.filter(_within(unit), status=Household.Status.ACTIVE)
    requests = ServiceRequest.objects.filter(_within(unit))
    cases = Case.objects.filter(_within(unit))
    assets = InfrastructureAsset.objects.filter(_within(unit))
    payments = PaymentReference.objects.filter(_within(unit, "payer__village"))
    projects = CommunityProject.objects.filter(_area_within(unit))

    population = citizens.count()
    hh_count = households.count()
    open_requests = requests.filter(status__in=ServiceRequest.OPEN_STATUSES)
    data = {
        "population": {
            "residents": suppress(population),
            "by_sex": suppress_dict(_counts(citizens, "sex")),
            "verified": suppress(citizens.filter(verification_status="verified").count()),
            "households": suppress(hh_count),
            "average_household_size": round(population / hh_count, 1) if hh_count >= threshold() else None,
        },
        "service_requests": {
            "by_status": suppress_dict(_counts(requests, "status")),
            "open_by_step_level": suppress_dict(_counts(open_requests, "current_step__handling_level")),
            "by_service": suppress_dict(_counts(requests, "service_type__code")),
        },
        "cases": {
            "by_status": suppress_dict(_counts(cases.filter(is_sensitive=False), "status")),
            "by_type": suppress_dict(_counts(cases.filter(is_sensitive=False), "case_type")),
            "open_by_level": suppress_dict(_counts(cases.filter(status__in=Case.OPEN_STATUSES, is_sensitive=False),
                                                   "current_level")),
        },
        # Public infrastructure is not personal data: no suppression.
        "infrastructure": {
            "assets_by_status": _counts(assets, "status"),
            "assets_by_type": _counts(assets, "asset_type"),
            "open_issues": cases.filter(case_type=Case.Type.INFRASTRUCTURE, status__in=Case.OPEN_STATUSES).count(),
        },
        "payments": {
            "verified_count": suppress(payments.filter(status="verified").count()),
            "verified_total_rwf": str(payments.filter(status="verified").aggregate(s=Sum("amount"))["s"] or 0),
        },
        "community_projects": _counts(projects, "status"),
    }
    if include_health:
        latest = {}
        for row in (MutuelleVerification.objects.filter(_within(unit, "citizen__village"))
                    .order_by("citizen_id", "-verified_at").values("citizen_id", "status")):
            latest.setdefault(row["citizen_id"], row["status"])
        statuses = {"paid": 0, "unpaid": 0, "unknown": 0}
        for s in latest.values():
            statuses[s] += 1
        statuses["never_verified"] = max(population - len(latest), 0)
        data["health_coverage_latest"] = suppress_dict(statuses)
    return data


def breakdown(unit) -> list[dict]:
    """One row per child unit: comparison table (e.g. sectors of a district)."""
    level = unit.level if unit is not None else None
    if level == AdministrativeLevel.VILLAGE:
        return []
    child_model = CHILD_MODEL[level]
    children = child_model.objects.filter(valid_to__isnull=True)
    if unit is not None:
        children = children.filter(**{child_model.parent_field: unit})
    rows = []
    for child in children.order_by("code"):
        cit = Citizen.objects.filter(_within(child), status="active")
        rows.append({
            "code": child.code, "name": child.name, "level": child.level,
            "residents": suppress(cit.count()),
            "households": suppress(Household.objects.filter(_within(child), status="active").count()),
            "open_requests": suppress(ServiceRequest.objects.filter(
                _within(child), status__in=ServiceRequest.OPEN_STATUSES).count()),
            "open_cases": suppress(Case.objects.filter(_within(child), status__in=Case.OPEN_STATUSES,
                                                       is_sensitive=False).count()),
            "damaged_assets": InfrastructureAsset.objects.filter(
                _within(child), status__in=["damaged", "under_repair"]).count(),
        })
    return rows


assert set(UNIT_MODELS) >= {"district", "sector", "cell", "village"}
