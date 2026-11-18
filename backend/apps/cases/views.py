from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.audit.services import log_data_access, require_purpose
from apps.core.api import get_by_public_id, unit_by_code, unit_summary
from apps.geography.area import village_paths
from apps.registry.models import Citizen
from apps.services.models import Referral
from apps.services.serializers import DocumentSerializer, ReferralSerializer
from apps.services.services import upload_document

from . import services
from .models import Case, CaseEvent, CaseNote

PATHS = village_paths("village")


def scoped_cases(user, qs=None):
    qs = qs if qs is not None else Case.objects.all()
    visible = policy.scope_filter(user, "cases.view", qs, PATHS)
    sensitive_ok = policy.scope_filter(user, "cases.view_sensitive", qs.filter(is_sensitive=True), PATHS)
    return visible.filter(Q(is_sensitive=False) | Q(pk__in=sensitive_ok.values("pk")))


class CaseNoteSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source="author.username")

    class Meta:
        model = CaseNote
        fields = ["id", "author", "body", "is_internal", "created_at"]


class CaseEventSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.username", default=None)

    class Meta:
        model = CaseEvent
        fields = ["kind", "actor", "from_value", "to_value", "comment", "created_at"]


class CaseSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    village = serializers.SerializerMethodField()
    reporter = serializers.SerializerMethodField()
    assigned_to = serializers.CharField(source="assigned_to.username", default=None)

    class Meta:
        model = Case
        fields = ["id", "reference", "case_type", "title", "description", "village", "current_level", "status",
                  "priority", "is_sensitive", "reporter", "assigned_to", "parcel_reference", "resolution",
                  "resolved_at", "created_at", "updated_at"]

    def get_village(self, obj):
        return unit_summary(obj.village)

    def get_reporter(self, obj):
        return {"id": str(obj.reporter.public_id), "full_name": obj.reporter.full_name} if obj.reporter else None


class CaseDetailSerializer(CaseSerializer):
    notes = CaseNoteSerializer(many=True, read_only=True)
    events = CaseEventSerializer(many=True, read_only=True)
    referrals = ReferralSerializer(many=True, read_only=True)
    documents = DocumentSerializer(many=True, read_only=True)
    can_act = serializers.SerializerMethodField()

    class Meta(CaseSerializer.Meta):
        fields = CaseSerializer.Meta.fields + ["notes", "events", "referrals", "documents", "can_act"]

    def get_can_act(self, obj):
        return services.can_handle(self.context["request"].user, obj)


class OpenCaseSerializer(serializers.Serializer):
    village_code = serializers.CharField()
    case_type = serializers.ChoiceField(choices=Case.Type.choices)
    title = serializers.CharField(max_length=200)
    description = serializers.CharField()
    reporter = serializers.UUIDField(required=False, allow_null=True, default=None)
    priority = serializers.ChoiceField(choices=Case.Priority.choices, default="normal")
    parcel_reference = serializers.CharField(required=False, allow_blank=True, default="")
    client_reference = serializers.UUIDField(required=False, allow_null=True, default=None)
    asset = serializers.UUIDField(required=False, allow_null=True, default=None)


class CaseViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "cases.view"
    lookup_field = "public_id"

    def get_serializer_class(self):
        return CaseDetailSerializer if self.action == "retrieve" else CaseSerializer

    def get_queryset(self):
        qs = Case.objects.select_related("village", "reporter", "assigned_to").prefetch_related(
            "notes__author", "events__actor", "referrals__referred_by", "documents__reviews",
            "documents__uploaded_by")
        qs = scoped_cases(self.request.user, qs)
        p = self.request.query_params
        for param in ("status", "case_type", "current_level", "priority"):
            if value := p.get(param):
                qs = qs.filter(**{param: value})
        if p.get("open") == "true":
            qs = qs.filter(status__in=Case.OPEN_STATUSES)
        if p.get("assigned_to_me") == "true":
            qs = qs.filter(assigned_to=self.request.user)
        return qs

    def list(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        response = super().list(request, *args, **kwargs)
        log_data_access(request, action="list", purpose=purpose, resource="cases.case",
                        records=[r["id"] for r in response.data["results"]])
        return response

    def retrieve(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        case = self.get_object()
        log_data_access(request, action="view", purpose=purpose, resource="cases.case", records=[case])
        return Response(self.get_serializer(case).data)

    def create(self, request):
        body = OpenCaseSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = dict(body.validated_data)
        village = unit_by_code("village", d.pop("village_code"), field="village_code")
        reporter_id = d.pop("reporter")
        reporter = None
        if reporter_id:
            reporter = get_by_public_id(policy.scope_filter(request.user, "registry.view", Citizen.objects.all(),
                                                            PATHS), reporter_id, label="citizen")
        asset_id = d.pop("asset")
        asset = None
        if asset_id:
            from apps.infrastructure.models import InfrastructureAsset

            asset = get_by_public_id(InfrastructureAsset.objects.filter(village=village), asset_id, label="asset")
        case, created = services.open_case(actor=request.user, village=village, reporter=reporter, asset=asset, **d)
        return Response(CaseSerializer(case).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    def _respond(self, case):
        return Response(CaseSerializer(case).data)

    @action(detail=True, methods=["post"])
    def notes(self, request, public_id=None):
        body = request.data
        if not str(body.get("body", "")).strip():
            raise ValidationError({"body": "This field is required."})
        note = services.add_note(actor=request.user, case=self.get_object(), body=body["body"],
                                 is_internal=str(body.get("is_internal", "true")).lower() != "false")
        return Response(CaseNoteSerializer(note).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def assign(self, request, public_id=None):
        assignee = get_user_model().objects.filter(username=request.data.get("username"), is_active=True).first()
        if assignee is None:
            raise ValidationError({"username": "No active user with this username."})
        return self._respond(services.assign(actor=request.user, case=self.get_object(), assignee=assignee))

    @action(detail=True, methods=["post"])
    def escalate(self, request, public_id=None):
        return self._respond(services.escalate(actor=request.user, case=self.get_object(),
                                               reason=str(request.data.get("reason", ""))))

    @action(detail=True, methods=["post"])
    def resolve(self, request, public_id=None):
        return self._respond(services.resolve(actor=request.user, case=self.get_object(),
                                              resolution=str(request.data.get("resolution", ""))))

    @action(detail=True, methods=["post"])
    def reject(self, request, public_id=None):
        return self._respond(services.reject(actor=request.user, case=self.get_object(),
                                             reason=str(request.data.get("reason", ""))))

    @action(detail=True, methods=["post"])
    def close(self, request, public_id=None):
        return self._respond(services.close(actor=request.user, case=self.get_object()))

    @action(detail=True, methods=["post"])
    def refer(self, request, public_id=None):
        case = self.get_object()
        institution, reason = str(request.data.get("institution", "")), str(request.data.get("reason", ""))
        if not institution.strip() or not reason.strip():
            raise ValidationError({"detail": "Both institution and reason are required."})
        if not services.can_handle(request.user, case):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("You cannot act on this case at its current level.")
        referral = Referral.objects.create(case=case, institution=institution, reason=reason,
                                           referred_by=request.user)
        CaseEvent.objects.create(case=case, kind=CaseEvent.Kind.REFERRED, actor=request.user, to_value=institution,
                                 comment=reason)
        return Response(ReferralSerializer(referral).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def documents(self, request, public_id=None):
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "This field is required."})
        doc = upload_document(actor=request.user, uploaded_file=upload, case=self.get_object(),
                              description=str(request.data.get("description", "")))
        return Response(DocumentSerializer(doc).data, status=status.HTTP_201_CREATED)
