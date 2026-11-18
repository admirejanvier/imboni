from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.access import policy
from apps.audit.services import log_data_access, require_purpose
from apps.core.api import get_by_public_id
from apps.geography.area import village_paths
from apps.registry.models import Citizen, Household

from . import services
from .models import MutuelleVerification

PATHS = village_paths("village")


class VerificationSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    citizen = serializers.UUIDField(source="citizen.public_id")
    verified_by = serializers.CharField(source="verified_by.username")

    class Meta:
        model = MutuelleVerification
        fields = ["id", "citizen", "coverage_period", "status", "method", "source", "reference", "explanation",
                  "verified_by", "verified_at"]


class VerifyInput(serializers.Serializer):
    citizen = serializers.UUIDField()
    coverage_period = serializers.RegexField(r"^\d{4}-\d{4}$")
    method = serializers.ChoiceField(choices=["integration", "manual_receipt"])
    receipt_seen = serializers.BooleanField(required=False, default=False)
    receipt_reference = serializers.CharField(required=False, allow_blank=True, default="")


def _citizens(user, capability):
    return policy.scope_filter(user, capability, Citizen.objects.select_related("village"), PATHS)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def verify(request):
    body = VerifyInput(data=request.data)
    body.is_valid(raise_exception=True)
    d = body.validated_data
    citizen = get_by_public_id(_citizens(request.user, "health.verify_mutuelle"), d["citizen"], label="citizen")
    if d["method"] == "integration":
        v = services.verify_via_integration(actor=request.user, citizen=citizen, coverage_period=d["coverage_period"])
    else:
        v = services.record_manual_check(actor=request.user, citizen=citizen, coverage_period=d["coverage_period"],
                                         receipt_seen=d["receipt_seen"], receipt_reference=d["receipt_reference"])
    return Response(VerificationSerializer(v).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def household_coverage(request, public_id):
    """Latest coverage status per active household member for a period."""
    purpose = require_purpose(request)
    period = request.query_params.get("period", "")
    hh = get_by_public_id(policy.scope_filter(request.user, "health.view", Household.objects.all(), PATHS),
                          public_id, label="household")
    members = []
    for m in hh.memberships.filter(end_date__isnull=True).select_related("citizen"):
        latest = services.latest_status(m.citizen, period)
        members.append({"citizen": str(m.citizen.public_id), "full_name": m.citizen.full_name,
                        "relationship": m.relationship,
                        "status": latest.status if latest else "unknown",
                        "verified_at": latest.verified_at if latest else None,
                        "source": latest.source if latest else "never verified"})
    log_data_access(request, action="view", purpose=purpose, resource="health.household_coverage", records=[hh])
    return Response({"household": hh.code, "period": period, "members": members})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def citizen_history(request, public_id):
    purpose = require_purpose(request)
    citizen = get_by_public_id(_citizens(request.user, "health.view"), public_id, label="citizen")
    log_data_access(request, action="view", purpose=purpose, resource="health.mutuelle", records=[citizen])
    return Response(VerificationSerializer(citizen.mutuelle_checks.select_related("verified_by"), many=True).data)
