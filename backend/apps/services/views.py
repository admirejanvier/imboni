from django.contrib.auth import get_user_model
from django.db.models import Prefetch, Q
from django.http import FileResponse
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.audit.services import log_data_access, require_purpose
from apps.core.api import get_by_public_id
from apps.geography.area import village_paths
from apps.registry.models import Citizen

from . import serializers as s
from . import services
from .models import Document, Referral, RequestStatusHistory, ServiceRequest, ServiceType

PATHS = village_paths("village")


def scoped_requests(user, base=None):
    """Requests in the caller's services.view scope; sensitive services also need cases.view_sensitive."""
    qs = base if base is not None else ServiceRequest.objects.all()
    visible = policy.scope_filter(user, "services.view", qs, PATHS)
    sensitive_ok = policy.scope_filter(user, "cases.view_sensitive", qs.filter(service_type__is_sensitive=True),
                                       PATHS)
    return visible.filter(Q(service_type__is_sensitive=False) | Q(pk__in=sensitive_ok.values("pk")))


class ServiceTypeViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = s.ServiceTypeSerializer
    lookup_field = "code"

    def get_queryset(self):
        qs = ServiceType.objects.filter(is_active=True).select_related("category", "workflow").prefetch_related(
            "workflow__steps")
        if self.request.user.account_type == "citizen":
            qs = qs.filter(citizen_can_apply=True)
        return qs


class ServiceRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "services.view"
    lookup_field = "public_id"

    def get_serializer_class(self):
        return s.ServiceRequestDetailSerializer if self.action == "retrieve" else s.ServiceRequestSerializer

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "user": self.request.user}

    def get_queryset(self):
        qs = ServiceRequest.objects.select_related(
            "service_type", "applicant", "village", "current_step", "assigned_to").prefetch_related(
            Prefetch("history", queryset=RequestStatusHistory.objects.select_related("actor", "step")),
            "documents__reviews", "documents__uploaded_by", "referrals__referred_by")
        qs = scoped_requests(self.request.user, qs)
        p = self.request.query_params
        if st := p.get("status"):
            qs = qs.filter(status=st)
        if p.get("open") == "true":
            qs = qs.filter(status__in=ServiceRequest.OPEN_STATUSES)
        if level := p.get("step_level"):
            qs = qs.filter(current_step__handling_level=level)
        if service := p.get("service_type"):
            qs = qs.filter(service_type__code=service)
        if p.get("assigned_to_me") == "true":
            qs = qs.filter(assigned_to=self.request.user)
        return qs

    def list(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        response = super().list(request, *args, **kwargs)
        log_data_access(request, action="list", purpose=purpose, resource="services.request",
                        records=[r["id"] for r in response.data["results"]])
        return response

    def retrieve(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        obj = self.get_object()
        log_data_access(request, action="view", purpose=purpose, resource="services.request", records=[obj])
        return Response(self.get_serializer(obj).data)

    def create(self, request):
        """Staff submit on behalf of a resident (citizens use /portal/requests/)."""
        body = s.SubmitSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        if not d.get("applicant"):
            raise ValidationError({"applicant": "This field is required."})
        applicant = get_by_public_id(
            policy.scope_filter(request.user, "services.submit_on_behalf", Citizen.objects.all(), PATHS),
            d["applicant"], label="citizen")
        req, created = services.submit_request(
            actor=request.user, service_type=d["service_type"], applicant=applicant, form_data=d["form_data"],
            channel=ServiceRequest.Channel.OFFLINE_SYNC if d["client_reference"] else ServiceRequest.Channel.OFFICE,
            client_reference=d["client_reference"])
        return Response(s.ServiceRequestSerializer(req).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def act(self, request, public_id=None):
        body = s.ActSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        req = services.act(actor=request.user, req=self.get_object(), **body.validated_data)
        return Response(s.ServiceRequestSerializer(req).data)

    @action(detail=True, methods=["post"])
    def assign(self, request, public_id=None):
        body = s.AssignSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        assignee = get_user_model().objects.filter(username=body.validated_data["username"], is_active=True).first()
        if assignee is None:
            raise ValidationError({"username": "No active user with this username."})
        req = services.assign(actor=request.user, req=self.get_object(), assignee=assignee)
        return Response(s.ServiceRequestSerializer(req).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, public_id=None):
        body = s.CancelSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        req = services.cancel(actor=request.user, req=self.get_object(), reason=body.validated_data["reason"])
        return Response(s.ServiceRequestSerializer(req).data)

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def documents(self, request, public_id=None):
        body = s.UploadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        doc = services.upload_document(actor=request.user, uploaded_file=body.validated_data["file"],
                                       req=self.get_object(), description=body.validated_data["description"])
        return Response(s.DocumentSerializer(doc).data, status=status.HTTP_201_CREATED)


class DocumentViewSet(viewsets.GenericViewSet):
    """Download and review. Files are never served from a public URL."""

    permission_classes = [IsAuthenticated]
    lookup_field = "public_id"
    queryset = Document.objects.select_related("request__applicant", "request__village", "case__village",
                                               "case__reporter")

    def _doc(self, public_id):
        doc = get_by_public_id(self.get_queryset(), public_id, label="document")
        if not services.can_read_document(self.request.user, doc):
            raise NotFound("No document found with this ID in your area.")
        return doc

    @action(detail=True, methods=["get"])
    def download(self, request, public_id=None):
        doc = self._doc(public_id)
        if request.user.account_type != "citizen":
            log_data_access(request, action="view", purpose=require_purpose(request), resource="services.document",
                            records=[doc])
        response = FileResponse(doc.file.open("rb"), content_type=doc.content_type, as_attachment=True,
                                filename=doc.original_name)
        response["X-Content-Type-Options"] = "nosniff"
        return response

    @action(detail=True, methods=["post"])
    def review(self, request, public_id=None):
        body = s.DocumentReviewSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        services.review_document(actor=request.user, doc=self._doc(public_id), **body.validated_data)
        return Response(s.DocumentSerializer(self._doc(public_id)).data)


class ReferralViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "services.view"
    serializer_class = s.ReferralSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = Referral.objects.select_related("referred_by", "request__village", "case__village")
        user = self.request.user
        from_requests = qs.filter(request__in=scoped_requests(user))
        from_cases = policy.scope_filter(user, "cases.view", qs.filter(case__isnull=False),
                                         village_paths("case__village"))
        qs = qs.filter(Q(pk__in=from_requests.values("pk")) | Q(pk__in=from_cases.values("pk")))
        if st := self.request.query_params.get("status"):
            qs = qs.filter(status=st)
        return qs

    @action(detail=True, methods=["post"])
    def update_status(self, request, public_id=None):
        body = s.ReferralUpdateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        referral = get_by_public_id(self.get_queryset(), public_id, label="referral")
        try:
            services.update_referral(actor=request.user, referral=referral, **body.validated_data)
        except PermissionError as exc:
            raise PermissionDenied(str(exc)) from exc
        return Response(s.ReferralSerializer(referral).data)
