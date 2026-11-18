"""
Registry API. Every list and detail read of personal data:
* is limited to the caller's administrative scope (backend-enforced);
* requires a declared purpose (``X-Imboni-Purpose`` header);
* is written to the data-access log.
Identifier values are masked unless the caller holds
``registry.view_identifiers`` over the citizen's village.
"""
from django.db.models import Prefetch, Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.audit.services import log_data_access, require_purpose
from apps.core.api import get_by_public_id, unit_by_code
from apps.geography.area import village_paths

from . import serializers as s
from . import services
from .models import (
    Citizen,
    DuplicateCandidate,
    Household,
    HouseholdMembership,
    RecordCorrection,
    normalise_identifier,
    normalise_name,
)

CITIZEN_PATHS = village_paths("village")


def _citizen_queryset():
    return Citizen.objects.select_related("village", "merged_into").prefetch_related(
        "identifiers", "contacts",
        Prefetch("household_memberships", queryset=HouseholdMembership.objects.select_related("household")),
    )


class CitizenViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "registry.view"
    serializer_class = s.CitizenSerializer
    lookup_field = "public_id"
    lookup_value_regex = "[0-9a-f-]{36}"

    def get_queryset(self):
        qs = policy.scope_filter(self.request.user, "registry.view", _citizen_queryset(), CITIZEN_PATHS)
        params = self.request.query_params
        if search := params.get("search", "").replace("\x00", "").strip()[:100]:
            ident = normalise_identifier("", search)
            qs = qs.filter(Q(search_name__contains=normalise_name(search)) | Q(identifiers__normalised_value=ident))
        if village := params.get("village"):
            qs = qs.filter(village__code=village)
        if cell := params.get("cell"):
            qs = qs.filter(village__cell__code=cell)
        if sector := params.get("sector"):
            qs = qs.filter(village__cell__sector__code=sector)
        qs = qs.filter(status=params.get("status", Citizen.Status.ACTIVE))
        return qs.distinct()

    def _visible_identifier_ids(self, citizens):
        ids = [c.pk for c in citizens]
        return set(policy.scope_filter(self.request.user, "registry.view_identifiers",
                                       Citizen.objects.filter(pk__in=ids), CITIZEN_PATHS).values_list("pk", flat=True))

    def list(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        page = self.paginate_queryset(self.filter_queryset(self.get_queryset()))
        log_data_access(request, action="list", purpose=purpose, resource="registry.citizen", records=page,
                        query=request.query_params.urlencode())
        data = s.CitizenSerializer(page, many=True,
                                   context={"identifier_visible_ids": self._visible_identifier_ids(page)}).data
        return self.get_paginated_response(data)

    def retrieve(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        citizen = self.get_object()
        log_data_access(request, action="view", purpose=purpose, resource="registry.citizen", records=[citizen])
        data = s.CitizenSerializer(citizen,
                                   context={"identifier_visible_ids": self._visible_identifier_ids([citizen])}).data
        data["residency_history"] = s.ResidencySerializer(
            citizen.residency_history.select_related("village"), many=True).data
        data["verifications"] = s.VerificationSerializer(
            citizen.verifications.select_related("verified_by"), many=True).data
        return Response(data)

    def create(self, request):
        body = s.CitizenCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        village = unit_by_code("village", data.pop("village_code"), field="village_code")
        citizen, candidates = services.register_citizen(actor=request.user, village=village, **data)
        citizen = _citizen_queryset().get(pk=citizen.pk)
        out = s.CitizenSerializer(citizen, context={"identifier_visible_ids": self._visible_identifier_ids([citizen])}
                                  ).data
        out["possible_duplicates"] = [str(c.public_id) for c in candidates]
        return Response(out, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def verify(self, request, public_id=None):
        body = s.VerificationSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        citizen = self.get_object()
        v = services.record_verification(actor=request.user, citizen=citizen, **body.validated_data)
        return Response(s.VerificationSerializer(v).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def move(self, request, public_id=None):
        body = s.MoveSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        village = unit_by_code("village", body.validated_data["village_code"], field="village_code")
        citizen = self.get_object()
        services.move_citizen(actor=request.user, citizen=citizen, new_village=village,
                              reason=body.validated_data["reason"], on=body.validated_data["on"])
        return Response({"detail": "Move recorded.", "village": village.code})

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, public_id=None):
        body = s.StatusChangeSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        citizen = self.get_object()
        services.record_death_or_emigration(actor=request.user, citizen=citizen, **body.validated_data)
        return Response({"detail": "Status updated.", "status": body.validated_data["status"]})

    @action(detail=True, methods=["post"])
    def corrections(self, request, public_id=None):
        body = s.CorrectionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        citizen = self.get_object()
        correction = services.request_correction(actor=request.user, citizen=citizen, **body.validated_data)
        return Response(s.CorrectionSerializer(correction).data, status=status.HTTP_201_CREATED)


class CorrectionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "registry.view"
    serializer_class = s.CorrectionSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = RecordCorrection.objects.select_related("citizen", "requested_by", "reviewed_by")
        qs = policy.scope_filter(self.request.user, "registry.view", qs, village_paths("citizen__village"))
        if st := self.request.query_params.get("status"):
            qs = qs.filter(status=st)
        return qs

    @action(detail=True, methods=["post"])
    def review(self, request, public_id=None):
        body = s.ReviewSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        correction = services.review_correction(actor=request.user, correction=self.get_object(),
                                                **body.validated_data)
        return Response(s.CorrectionSerializer(correction).data)


class DuplicateViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "registry.resolve_duplicates"
    serializer_class = s.DuplicateSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = DuplicateCandidate.objects.select_related("citizen_a__village", "citizen_b__village")
        user = self.request.user
        visible_a = policy.scope_filter(user, "registry.resolve_duplicates", qs, village_paths("citizen_a__village"))
        visible_b = policy.scope_filter(user, "registry.resolve_duplicates", qs, village_paths("citizen_b__village"))
        qs = qs.filter(pk__in=visible_a.values("pk")).filter(pk__in=visible_b.values("pk"))
        return qs.filter(status=self.request.query_params.get("status", DuplicateCandidate.Status.OPEN))

    def list(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        response = super().list(request, *args, **kwargs)
        log_data_access(request, action="list", purpose=purpose, resource="registry.duplicate",
                        records=[r["id"] for r in response.data["results"]])
        return response

    @action(detail=True, methods=["post"])
    def resolve(self, request, public_id=None):
        body = s.ResolveDuplicateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        candidate = get_by_public_id(
            DuplicateCandidate.objects.select_related("citizen_a__village", "citizen_b__village"), public_id,
            label="duplicate candidate")
        keep = None
        if body.validated_data["keep"]:
            keep = next((c for c in (candidate.citizen_a, candidate.citizen_b)
                         if str(c.public_id) == str(body.validated_data["keep"])), None)
            if keep is None:
                raise ValidationError({"keep": "Must be one of the two records."})
        services.resolve_duplicate(actor=request.user, candidate=candidate,
                                   is_duplicate=body.validated_data["is_duplicate"], keep=keep,
                                   note=body.validated_data["note"])
        candidate.refresh_from_db()
        return Response(s.DuplicateSerializer(candidate).data)


class HouseholdViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "registry.view"
    serializer_class = s.HouseholdSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = Household.objects.select_related("village").prefetch_related(
            Prefetch("memberships", queryset=HouseholdMembership.objects.select_related("citizen")))
        qs = policy.scope_filter(self.request.user, "registry.view", qs, village_paths("village"))
        if village := self.request.query_params.get("village"):
            qs = qs.filter(village__code=village)
        return qs.filter(status=self.request.query_params.get("status", Household.Status.ACTIVE))

    def list(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        response = super().list(request, *args, **kwargs)
        log_data_access(request, action="list", purpose=purpose, resource="registry.household",
                        records=[r["id"] for r in response.data["results"]])
        return response

    def retrieve(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        household = self.get_object()
        log_data_access(request, action="view", purpose=purpose, resource="registry.household", records=[household])
        return Response(s.HouseholdSerializer(household).data)

    def _citizen(self, public_id):
        qs = policy.scope_filter(self.request.user, "registry.view", Citizen.objects.select_related("village"),
                                 CITIZEN_PATHS)
        return get_by_public_id(qs, public_id, label="citizen")

    def _reload(self, household):
        return Response(s.HouseholdSerializer(self.get_queryset().model.objects.prefetch_related(
            Prefetch("memberships", queryset=HouseholdMembership.objects.select_related("citizen"))
        ).select_related("village").get(pk=household.pk)).data)

    def create(self, request):
        body = s.HouseholdCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        village = unit_by_code("village", body.validated_data["village_code"], field="village_code")
        household = services.create_household(actor=request.user, village=village,
                                              head=self._citizen(body.validated_data["head"]),
                                              address_description=body.validated_data["address_description"])
        response = self._reload(household)
        response.status_code = status.HTTP_201_CREATED
        return response

    @action(detail=True, methods=["post"], url_path="members")
    def add_member(self, request, public_id=None):
        body = s.AddMemberSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        household = self.get_object()
        services.add_member(actor=request.user, household=household,
                            citizen=self._citizen(body.validated_data["citizen"]),
                            relationship=body.validated_data["relationship"])
        return self._reload(household)

    @action(detail=True, methods=["post"], url_path="members/end")
    def end_member(self, request, public_id=None):
        body = s.EndMembershipSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        household = self.get_object()
        membership = household.memberships.filter(
            citizen__public_id=body.validated_data["citizen"], end_date__isnull=True).first()
        if membership is None:
            raise ValidationError({"citizen": "Not an active member of this household."})
        services.end_membership(actor=request.user, membership=membership, reason=body.validated_data["reason"])
        return self._reload(household)

    @action(detail=True, methods=["post"], url_path="change-head")
    def change_head(self, request, public_id=None):
        body = s.ChangeHeadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        household = self.get_object()
        services.change_head(actor=request.user, household=household,
                             new_head=self._citizen(body.validated_data["new_head"]),
                             former_head_relationship=body.validated_data["former_head_relationship"])
        return self._reload(household)

    @action(detail=True, methods=["post"])
    def move(self, request, public_id=None):
        body = s.MoveSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        village = unit_by_code("village", body.validated_data["village_code"], field="village_code")
        household = self.get_object()
        services.move_household(actor=request.user, household=household, new_village=village,
                                reason=body.validated_data["reason"])
        return self._reload(household)
