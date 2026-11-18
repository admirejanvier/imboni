"""Read-only audit API for authorised auditors (national scope)."""
from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied

from apps.access import policy

from .models import AuditLog, DataAccessLog


class AuditLogSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")

    class Meta:
        model = AuditLog
        fields = ["id", "occurred_at", "actor_label", "action", "outcome", "target_type", "target_id",
                  "ip_address", "details"]


class DataAccessLogSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.username")

    class Meta:
        model = DataAccessLog
        fields = ["id", "occurred_at", "actor", "action", "purpose", "resource", "record_count", "record_ids",
                  "query", "ip_address"]


class _AuditViewSet(viewsets.ReadOnlyModelViewSet):
    """Audit trails span all areas, so only a NATIONAL audit.view assignment may read them."""

    def check_permissions(self, request):
        super().check_permissions(request)
        if not policy.has_capability(request.user, "audit.view", None):
            raise PermissionDenied("Reading audit records requires the national auditor role.")


class AuditLogViewSet(_AuditViewSet):
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        qs = AuditLog.objects.all()
        p = self.request.query_params
        for param, lookup in (("action", "action"), ("outcome", "outcome"), ("actor", "actor_label"),
                              ("target_id", "target_id")):
            if value := p.get(param):
                qs = qs.filter(**{lookup: value})
        if since := p.get("since"):
            qs = qs.filter(occurred_at__gte=since)
        return qs


class DataAccessLogViewSet(_AuditViewSet):
    serializer_class = DataAccessLogSerializer

    def get_queryset(self):
        qs = DataAccessLog.objects.select_related("actor")
        p = self.request.query_params
        if actor := p.get("actor"):
            qs = qs.filter(actor__username=actor)
        if record := p.get("record"):
            qs = qs.filter(record_ids__contains=[record])
        if purpose := p.get("purpose"):
            qs = qs.filter(purpose=purpose)
        return qs
