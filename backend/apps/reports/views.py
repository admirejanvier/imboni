import csv

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.access import policy
from apps.audit.services import record
from apps.core.api import any_unit_by_code, unit_summary

from . import aggregates


def _unit(request, capability="reports.view"):
    unit = any_unit_by_code(request.query_params.get("unit_code") or None)
    if not policy.has_capability(request.user, capability, unit):
        raise PermissionDenied("You can only view reports for your own administrative area."
                               if unit is not None else "National reports require a national role.")
    return unit


def _default_unit(request):
    """When no unit_code is given, use the caller's own (first) reporting scope."""
    if request.query_params.get("unit_code"):
        return _unit(request)
    a = policy.covering_assignment(request.user, "reports.view", None)
    if a is not None:
        return None  # national
    from apps.access.policy import _assignments_with

    first = _assignments_with(request.user, "reports.view").first()
    if first is None:
        raise PermissionDenied("You do not have access to reports.")
    return first.scope_unit


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def summary(request):
    unit = _default_unit(request)
    include_health = policy.has_capability(request.user, "health.view", unit)
    return Response({
        "area": unit_summary(unit), "generated_at": timezone.now(),
        "small_cell_threshold": aggregates.threshold(),
        **aggregates.summary(unit, include_health=include_health),
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def breakdown(request):
    unit = _default_unit(request)
    return Response({"area": unit_summary(unit), "generated_at": timezone.now(),
                     "rows": aggregates.breakdown(unit)})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def breakdown_csv(request):
    unit = _default_unit(request)
    if not policy.has_capability(request.user, "reports.export", unit):
        raise PermissionDenied("Exporting reports for this area requires the reports.export capability.")
    rows = aggregates.breakdown(unit)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    name = unit.code if unit is not None else "national"
    response["Content-Disposition"] = f'attachment; filename="imboni-breakdown-{name}-{timezone.localdate()}.csv"'
    writer = csv.writer(response)
    header = ["code", "name", "level", "residents", "households", "open_requests", "open_cases", "damaged_assets"]
    writer.writerow(header)
    for row in rows:
        writer.writerow([row[h] for h in header])
    record("reports.export", actor=request.user, details={"area": name, "rows": len(rows)})
    return response
