from django.core.exceptions import PermissionDenied
from django.db import transaction
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.audit.services import record
from apps.cases.models import Case
from apps.cases.services import open_case
from apps.core.api import get_by_public_id, unit_by_code, unit_summary
from apps.geography.area import village_paths

from .models import InfrastructureAsset, MaintenanceRecord

PATHS = village_paths("village")


class AssetSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    village = serializers.SerializerMethodField()
    village_code = serializers.CharField(write_only=True)
    open_issues = serializers.SerializerMethodField()

    class Meta:
        model = InfrastructureAsset
        fields = ["id", "asset_type", "name", "village", "village_code", "latitude", "longitude", "status",
                  "description", "open_issues", "created_at"]
        read_only_fields = ["status"]

    def get_village(self, obj):
        return unit_summary(obj.village)

    def get_open_issues(self, obj):
        return obj.issues.filter(status__in=Case.OPEN_STATUSES).count()


class StatusInput(serializers.Serializer):
    status = serializers.ChoiceField(choices=InfrastructureAsset.Status.choices)
    note = serializers.CharField(required=False, allow_blank=True, default="")
    case = serializers.UUIDField(required=False, allow_null=True, default=None)


class IssueInput(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField()
    priority = serializers.ChoiceField(choices=Case.Priority.choices, default="normal")
    mark_damaged = serializers.BooleanField(default=True)


class AssetViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                   viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "infrastructure.view"
    serializer_class = AssetSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = policy.scope_filter(self.request.user, "infrastructure.view",
                                 InfrastructureAsset.objects.select_related("village"), PATHS)
        for param in ("asset_type", "status"):
            if value := self.request.query_params.get(param):
                qs = qs.filter(**{param: value})
        return qs

    def perform_create(self, serializer):
        village = unit_by_code("village", serializer.validated_data.pop("village_code"), field="village_code")
        if not policy.has_capability(self.request.user, "infrastructure.manage", village):
            raise PermissionDenied("You cannot register assets in this area.")
        asset = serializer.save(village=village, registered_by=self.request.user)
        record("infrastructure.register", actor=self.request.user, target=asset)

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, public_id=None):
        body = StatusInput(data=request.data)
        body.is_valid(raise_exception=True)
        asset = self.get_object()
        if not policy.has_capability(request.user, "infrastructure.manage", asset.village):
            raise PermissionDenied("You cannot update assets in this area.")
        case = get_by_public_id(asset.issues.all(), body.validated_data["case"], label="case") \
            if body.validated_data["case"] else None
        with transaction.atomic():
            MaintenanceRecord.objects.create(asset=asset, case=case, from_status=asset.status,
                                             to_status=body.validated_data["status"],
                                             note=body.validated_data["note"], performed_by=request.user)
            old, asset.status = asset.status, body.validated_data["status"]
            asset.save(update_fields=["status", "updated_at"])
            record("infrastructure.status", actor=request.user, target=asset,
                   details={"from": old, "to": asset.status})
        return Response(AssetSerializer(asset).data)

    @action(detail=True, methods=["post"])
    def issues(self, request, public_id=None):
        """Workflow D: report a problem with this asset. Opens an infrastructure case at village level."""
        body = IssueInput(data=request.data)
        body.is_valid(raise_exception=True)
        asset = self.get_object()
        d = body.validated_data
        case, _ = open_case(actor=request.user, village=asset.village, case_type=Case.Type.INFRASTRUCTURE,
                            title=d["title"], description=d["description"], priority=d["priority"], asset=asset)
        if d["mark_damaged"] and asset.status == InfrastructureAsset.Status.OPERATIONAL:
            MaintenanceRecord.objects.create(asset=asset, case=case, from_status=asset.status,
                                             to_status=InfrastructureAsset.Status.DAMAGED,
                                             note="Reported problem", performed_by=request.user)
            asset.status = InfrastructureAsset.Status.DAMAGED
            asset.save(update_fields=["status", "updated_at"])
        return Response({"case": str(case.public_id), "reference": case.reference, "asset_status": asset.status},
                        status=status.HTTP_201_CREATED)
