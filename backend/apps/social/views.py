from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.audit.services import log_data_access, record, require_purpose
from apps.core.api import get_by_public_id
from apps.geography.area import village_paths
from apps.registry.models import Household

from .models import ProgrammeReferral, SupportProgramme

PATHS = village_paths("household__village")


class ProgrammeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SupportProgramme
        fields = ["code", "name", "description", "administering_institution", "is_demo"]


class ProgrammeViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = SupportProgramme.objects.filter(is_active=True)
    serializer_class = ProgrammeSerializer
    lookup_field = "code"


class ReferralSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    household = serializers.CharField(source="household.code", read_only=True)
    programme = serializers.CharField(source="programme.code", read_only=True)
    created_by = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = ProgrammeReferral
        fields = ["id", "household", "programme", "status", "reason", "outcome_note", "external_reference",
                  "created_by", "created_at", "updated_at"]


class ReferralInput(serializers.Serializer):
    household = serializers.UUIDField()
    programme = serializers.SlugRelatedField(slug_field="code", queryset=SupportProgramme.objects.filter(is_active=True))
    reason = serializers.CharField()


class StatusInput(serializers.Serializer):
    status = serializers.ChoiceField(choices=ProgrammeReferral.Status.choices)
    outcome_note = serializers.CharField(required=False, allow_blank=True, default="")
    external_reference = serializers.CharField(required=False, allow_blank=True, default="")


class ProgrammeReferralViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "social.view"
    serializer_class = ReferralSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = ProgrammeReferral.objects.select_related("household__village", "programme", "created_by")
        qs = policy.scope_filter(self.request.user, "social.view", qs, PATHS)
        if st := self.request.query_params.get("status"):
            qs = qs.filter(status=st)
        return qs

    def list(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        response = super().list(request, *args, **kwargs)
        log_data_access(request, action="list", purpose=purpose, resource="social.referral",
                        records=[r["id"] for r in response.data["results"]])
        return response

    def retrieve(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        obj = self.get_object()
        log_data_access(request, action="view", purpose=purpose, resource="social.referral", records=[obj])
        return Response(ReferralSerializer(obj).data)

    def create(self, request):
        body = ReferralInput(data=request.data)
        body.is_valid(raise_exception=True)
        hh = get_by_public_id(
            policy.scope_filter(request.user, "social.manage", Household.objects.select_related("village"),
                                village_paths("village")),
            body.validated_data["household"], label="household")
        r = ProgrammeReferral.objects.create(household=hh, programme=body.validated_data["programme"],
                                             reason=body.validated_data["reason"], created_by=request.user)
        record("social.refer", actor=request.user, target=r, details={"programme": r.programme.code})
        return Response(ReferralSerializer(r).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, public_id=None):
        body = StatusInput(data=request.data)
        body.is_valid(raise_exception=True)
        r = self.get_object()
        if not policy.has_capability(request.user, "social.manage", r.household.village):
            raise PermissionDenied("You cannot update this referral.")
        new = body.validated_data["status"]
        if new not in ProgrammeReferral.ALLOWED[r.status]:
            raise ValidationError({"status": f"Cannot move from {r.status} to {new}."})
        with transaction.atomic():
            old = r.status
            r.status = new
            r.outcome_note = body.validated_data["outcome_note"] or r.outcome_note
            r.external_reference = body.validated_data["external_reference"] or r.external_reference
            r.save()
            record("social.referral_status", actor=request.user, target=r, details={"from": old, "to": new})
        return Response(ReferralSerializer(r).data)
