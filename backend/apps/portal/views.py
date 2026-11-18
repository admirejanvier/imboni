"""
Citizen self-service API (Module 15, Phase 9).

Every citizen endpoint resolves data from ``request.user.citizen_record``;
there is no parameter through which a citizen can address another person's
record. Staff endpoints for reviewing link requests are scope-checked.
"""
import re

from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.accounts.models import AccountType
from apps.audit.services import record
from apps.cases import services as case_services
from apps.cases.models import Case
from apps.core.api import get_by_public_id, unit_by_code, unit_summary
from apps.geography.area import village_paths
from apps.geography.models import AdministrativeLevel
from apps.notifications.models import Announcement
from apps.registry.models import Citizen, normalise_phone
from apps.services import services as svc
from apps.services.models import ServiceRequest, ServiceType
from apps.services.serializers import DocumentSerializer, ServiceRequestSerializer

from .models import AccountLinkRequest


class IsLinkedCitizen(BasePermission):
    message = "This is available to citizen accounts linked to a registry record."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.account_type == AccountType.CITIZEN
                    and Citizen.objects.filter(user=u, status="active").exists())


def _me(request) -> Citizen:
    return Citizen.objects.select_related("village__cell__sector__district").get(user=request.user, status="active")


# --- registration & linking -------------------------------------------------------------------------
class RegisterSerializer(serializers.Serializer):
    username = serializers.RegexField(r"^[A-Za-z0-9_.-]{4,40}$")
    password = serializers.CharField(min_length=12, max_length=128, trim_whitespace=False)
    phone = serializers.CharField(max_length=20)
    national_id = serializers.RegexField(r"^\d{16}$")
    given_name = serializers.CharField(max_length=100)
    family_name = serializers.CharField(max_length=100)
    date_of_birth = serializers.DateField()
    village_code = serializers.CharField()


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        body = RegisterSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        village = unit_by_code("village", d["village_code"], field="village_code")
        User = get_user_model()
        if User.objects.filter(username__iexact=d["username"]).exists():
            raise ValidationError({"username": "This username is not available."})
        try:
            phone = normalise_phone(d["phone"])
            password_validation.validate_password(d["password"], User(username=d["username"]))
        except DjangoValidationError as exc:
            raise ValidationError({"detail": exc.messages}) from exc
        with transaction.atomic():
            user = User.objects.create_user(username=d["username"], password=d["password"],
                                            account_type=AccountType.CITIZEN, phone_number=phone,
                                            display_name=f"{d['given_name']} {d['family_name']}")
            link = AccountLinkRequest.objects.create(
                user=user, claimed_national_id=d["national_id"], claimed_given_name=d["given_name"],
                claimed_family_name=d["family_name"], claimed_date_of_birth=d["date_of_birth"], village=village)
            record("portal.register", actor=user, target=link, details={"village": village.code})
        return Response({
            "detail": "Account created. Visit your village or cell office with your ID so an officer can confirm "
                      "your identity and link your account.",
            "link_request": str(link.public_id),
        }, status=status.HTTP_201_CREATED)


class LinkRequestSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    village = serializers.SerializerMethodField()
    claimed_national_id = serializers.SerializerMethodField()

    class Meta:
        model = AccountLinkRequest
        fields = ["id", "username", "claimed_given_name", "claimed_family_name", "claimed_date_of_birth",
                  "claimed_national_id", "village", "status", "review_note", "created_at", "reviewed_at"]

    def get_village(self, obj):
        return unit_summary(obj.village)

    def get_claimed_national_id(self, obj):
        return "•" * 12 + obj.claimed_national_id[-4:]


class LinkReviewSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    citizen = serializers.UUIDField(required=False, allow_null=True, default=None)
    identity_confirmed_in_person = serializers.BooleanField(default=False)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class LinkRequestViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Staff: link requests for villages in their scope."""

    permission_classes = [HoldsCapability]
    required_capability = "registry.link_accounts"
    serializer_class = LinkRequestSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = AccountLinkRequest.objects.select_related("user", "village")
        qs = policy.scope_filter(self.request.user, "registry.link_accounts", qs, village_paths("village"))
        return qs.filter(status=self.request.query_params.get("status", AccountLinkRequest.Status.PENDING))

    @action(detail=True, methods=["post"])
    def review(self, request, public_id=None):
        body = LinkReviewSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        link = get_by_public_id(self.get_queryset(), public_id, label="link request")
        with transaction.atomic():
            if d["approve"]:
                if not d["identity_confirmed_in_person"]:
                    raise ValidationError({"identity_confirmed_in_person": "Confirm the person's ID in person first."})
                citizens = policy.scope_filter(request.user, "registry.link_accounts",
                                               Citizen.objects.filter(status="active"), village_paths("village"))
                citizen = get_by_public_id(citizens, d["citizen"], label="citizen")
                if citizen.user_id:
                    raise ValidationError({"citizen": "This record is already linked to an account."})
                nid = citizen.identifiers.filter(id_type="national_id").first()
                if nid is None or nid.normalised_value != link.claimed_national_id:
                    raise ValidationError({"citizen": "The national ID on the record does not match the claim."})
                if citizen.date_of_birth and citizen.date_of_birth != link.claimed_date_of_birth:
                    raise ValidationError({"citizen": "The date of birth on the record does not match the claim."})
                citizen.user = link.user
                citizen.save(update_fields=["user", "updated_at"])
                link.status, link.citizen = AccountLinkRequest.Status.APPROVED, citizen
            else:
                link.status = AccountLinkRequest.Status.REJECTED
            link.reviewed_by, link.reviewed_at, link.review_note = request.user, timezone.now(), d["note"]
            link.save()
            record("portal.review_link", actor=request.user, target=link,
                   details={"approved": d["approve"], "citizen": str(link.citizen.public_id) if link.citizen else None})
        return Response(LinkRequestSerializer(link).data)


# --- citizen self-service ----------------------------------------------------------------------------------
class MeView(APIView):
    """The citizen's own record, or the state of their link request."""

    def get(self, request):
        if request.user.account_type != AccountType.CITIZEN:
            raise PermissionDenied("This endpoint is for citizen accounts.")
        citizen = Citizen.objects.filter(user=request.user, status="active").select_related("village").first()
        if citizen is None:
            link = request.user.link_requests.first()
            return Response({"linked": False, "link_request": LinkRequestSerializer(link).data if link else None})
        m = citizen.active_membership
        return Response({
            "linked": True,
            "id": str(citizen.public_id), "full_name": citizen.full_name, "given_name": citizen.given_name,
            "family_name": citizen.family_name, "other_names": citizen.other_names, "sex": citizen.sex,
            "date_of_birth": citizen.date_of_birth, "nationality": citizen.nationality,
            "village": unit_summary(citizen.village), "verification_status": citizen.verification_status,
            "identifiers": [{"id_type": i.id_type, "value": i.normalised_value} for i in citizen.identifiers.all()],
            "contacts": [{"kind": c.kind, "value": c.value} for c in citizen.contacts.all()],
            "household": {"code": m.household.code, "relationship": m.relationship} if m else None,
        })


class HouseholdView(APIView):
    """Permitted household information: members' names and relationships only."""

    permission_classes = [IsLinkedCitizen]

    def get(self, request):
        m = _me(request).active_membership
        if m is None:
            return Response({"household": None})
        members = m.household.memberships.filter(end_date__isnull=True).select_related("citizen")
        return Response({"household": {
            "code": m.household.code, "village": unit_summary(m.household.village),
            "members": [{"full_name": x.citizen.full_name, "relationship": x.relationship} for x in members],
        }})


class PortalSubmitSerializer(serializers.Serializer):
    service_type = serializers.SlugRelatedField(
        slug_field="code", queryset=ServiceType.objects.filter(is_active=True, citizen_can_apply=True))
    form_data = serializers.DictField(required=False, default=dict)
    client_reference = serializers.UUIDField(required=False, allow_null=True, default=None)


class PortalRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsLinkedCitizen]
    serializer_class = ServiceRequestSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        return ServiceRequest.objects.filter(applicant__user=self.request.user).select_related(
            "service_type", "applicant", "village", "current_step")

    def retrieve(self, request, *args, **kwargs):
        req = self.get_object()
        data = ServiceRequestSerializer(req).data
        data["history"] = [{"action": h.action, "to_status": h.to_status, "comment": h.comment,
                            "created_at": h.created_at} for h in req.history.all()]
        data["documents"] = DocumentSerializer(req.documents.all(), many=True).data
        data["referrals"] = [{"institution": r.institution, "status": r.status} for r in req.referrals.all()]
        return Response(data)

    def create(self, request):
        body = PortalSubmitSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        req, created = svc.submit_request(
            actor=request.user, service_type=d["service_type"], applicant=_me(request), form_data=d["form_data"],
            channel=ServiceRequest.Channel.OFFLINE_SYNC if d["client_reference"] else ServiceRequest.Channel.PORTAL,
            client_reference=d["client_reference"])
        return Response(ServiceRequestSerializer(req).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def cancel(self, request, public_id=None):
        reason = str(request.data.get("reason", "")).strip() or "Cancelled by applicant"
        return Response(ServiceRequestSerializer(svc.cancel(actor=request.user, req=self.get_object(),
                                                            reason=reason)).data)

    @action(detail=True, methods=["post"])
    def documents(self, request, public_id=None):
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "This field is required."})
        doc = svc.upload_document(actor=request.user, uploaded_file=upload, req=self.get_object(),
                                  description=str(request.data.get("description", "")))
        return Response(DocumentSerializer(doc).data, status=status.HTTP_201_CREATED)


class PortalCaseInput(serializers.Serializer):
    case_type = serializers.ChoiceField(choices=[c for c in Case.Type.choices if c[0] != "social_protection"])
    title = serializers.CharField(max_length=200)
    description = serializers.CharField()
    parcel_reference = serializers.CharField(required=False, allow_blank=True, default="")
    client_reference = serializers.UUIDField(required=False, allow_null=True, default=None)


class PortalCaseViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsLinkedCitizen]
    lookup_field = "public_id"

    def get_queryset(self):
        return Case.objects.filter(reporter__user=self.request.user).select_related("village")

    def _public(self, case, detail=False):
        data = {"id": str(case.public_id), "reference": case.reference, "case_type": case.case_type,
                "title": case.title, "status": case.status, "current_level": case.current_level,
                "resolution": case.resolution, "created_at": case.created_at, "updated_at": case.updated_at}
        if detail:
            data["description"] = case.description
            data["timeline"] = [{"kind": e.kind, "to": e.to_value, "comment": e.comment, "at": e.created_at}
                                for e in case.events.filter(visible_to_reporter=True)]
        return data

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([self._public(c) for c in page])

    def retrieve(self, request, *args, **kwargs):
        return Response(self._public(self.get_object(), detail=True))

    def create(self, request):
        body = PortalCaseInput(data=request.data)
        body.is_valid(raise_exception=True)
        me = _me(request)
        case, created = case_services.open_case(actor=request.user, village=me.village, reporter=me,
                                                **body.validated_data)
        return Response(self._public(case), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class AnnouncementsView(APIView):
    """Announcements for the citizen's village and every unit above it, plus national ones."""

    permission_classes = [IsLinkedCitizen]

    def get(self, request):
        village = _me(request).village
        q = Q(area_level=AdministrativeLevel.NATIONAL)
        for level, pk in village.lineage().items():
            q |= Q(area_level=level, **{level: pk})
        qs = Announcement.objects.filter(q, audience_citizens=True).order_by("-created_at")[:50]
        return Response([{"id": str(a.public_id), "title": a.title, "body": a.body, "priority": a.priority,
                          "area": a.area_label, "created_at": a.created_at} for a in qs])


class SyncStatusView(APIView):
    """
    Offline support: the client sends the client_references it queued; the
    server says which it already holds, so nothing is lost or duplicated.
    """

    def get(self, request):
        refs = [r for r in request.query_params.get("refs", "").split(",") if re.fullmatch(r"[0-9a-f-]{36}", r)][:100]
        reqs = dict(ServiceRequest.objects.filter(client_reference__in=refs, submitted_by=request.user)
                    .values_list("client_reference", "reference"))
        cases = dict(Case.objects.filter(client_reference__in=refs, reported_by=request.user)
                     .values_list("client_reference", "reference"))
        known = {str(k): v for k, v in {**reqs, **cases}.items()}
        return Response({ref: {"received": ref in known, "reference": known.get(ref)} for ref in refs})
