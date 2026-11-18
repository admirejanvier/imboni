from rest_framework import serializers, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.access.permissions import HoldsCapability

from .models import IntegrationLog
from .providers import KNOWN_SYSTEMS, is_configured


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def integration_status(request):
    """Which external systems are connected. Contains no personal data."""
    return Response([
        {"system": code, "description": desc, "configured": is_configured(code),
         "fallback": None if is_configured(code) else "Manual verification or referral, clearly labelled."}
        for code, desc in KNOWN_SYSTEMS.items()
    ])


class IntegrationLogSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    initiated_by = serializers.CharField(source="initiated_by.username", default=None)

    class Meta:
        model = IntegrationLog
        fields = ["id", "system", "operation", "status", "external_reference", "error", "duration_ms",
                  "initiated_by", "occurred_at"]


class IntegrationLogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "integrations.view_logs"
    serializer_class = IntegrationLogSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = IntegrationLog.objects.select_related("initiated_by")
        if system := self.request.query_params.get("system"):
            qs = qs.filter(system=system)
        return qs
