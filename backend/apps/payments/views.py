from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.audit.services import log_data_access, record, require_purpose
from apps.core.api import get_by_public_id
from apps.geography.area import village_paths
from apps.registry.models import Citizen

from .models import PaymentReference

PATHS = village_paths("payer__village")


class PaymentSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    payer = serializers.SerializerMethodField()
    created_by = serializers.CharField(source="created_by.username", read_only=True)
    verified_by = serializers.CharField(source="verified_by.username", read_only=True, default=None)

    class Meta:
        model = PaymentReference
        fields = ["id", "reference", "payer", "purpose", "amount", "currency", "status", "channel",
                  "external_reference", "receipt_number", "verification_note", "created_by", "verified_by",
                  "verified_at", "created_at"]

    def get_payer(self, obj):
        return {"id": str(obj.payer.public_id), "full_name": obj.payer.full_name}


class CreateInput(serializers.Serializer):
    payer = serializers.UUIDField()
    purpose = serializers.CharField(max_length=200)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=1)


class VerifyInput(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=["verified", "failed"])
    receipt_number = serializers.CharField(required=False, allow_blank=True, default="")
    external_reference = serializers.CharField(required=False, allow_blank=True, default="")
    channel = serializers.CharField(required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default="")


class PaymentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "payments.view"
    serializer_class = PaymentSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = PaymentReference.objects.select_related("payer", "created_by", "verified_by")
        qs = policy.scope_filter(self.request.user, "payments.view", qs, PATHS)
        if st := self.request.query_params.get("status"):
            qs = qs.filter(status=st)
        return qs

    def list(self, request, *args, **kwargs):
        purpose = require_purpose(request)
        response = super().list(request, *args, **kwargs)
        log_data_access(request, action="list", purpose=purpose, resource="payments.reference",
                        records=[r["id"] for r in response.data["results"]])
        return response

    def create(self, request):
        body = CreateInput(data=request.data)
        body.is_valid(raise_exception=True)
        payer = get_by_public_id(
            policy.scope_filter(request.user, "services.process", Citizen.objects.select_related("village"),
                                village_paths("village")), body.validated_data["payer"], label="citizen")
        p = PaymentReference.objects.create(payer=payer, purpose=body.validated_data["purpose"],
                                            amount=body.validated_data["amount"], created_by=request.user)
        record("payments.create_reference", actor=request.user, target=p, details={"amount": str(p.amount)})
        return Response(PaymentSerializer(p).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def verify(self, request, public_id=None):
        """Record the result of checking a receipt. Must be a different person than the creator."""
        body = VerifyInput(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        p = self.get_object()
        if not policy.has_capability(request.user, "payments.verify", p.payer.village):
            raise PermissionDenied("You cannot verify payments in this area.")
        if p.created_by_id == request.user.pk:
            raise PermissionDenied("A payment must be verified by someone other than the person who created it.")
        if p.status != PaymentReference.Status.PENDING:
            raise ValidationError("This payment reference is no longer pending.")
        if d["outcome"] == "verified" and not d["receipt_number"].strip():
            raise ValidationError({"receipt_number": "Record the receipt number you checked."})
        with transaction.atomic():
            p.status = d["outcome"]
            p.receipt_number, p.external_reference, p.channel = d["receipt_number"], d["external_reference"], d["channel"]
            p.verification_note = d["note"]
            p.verified_by, p.verified_at = request.user, timezone.now()
            p.save()
            record("payments.verify", actor=request.user, target=p, details={"outcome": p.status})
        return Response(PaymentSerializer(p).data)

    @action(detail=False, methods=["get"])
    def reconciliation(self, request):
        """Totals by status and purpose within the caller's scope (no personal data)."""
        qs = self.get_queryset()
        rows = qs.values("status", "purpose").annotate(count=Count("id"), total=Sum("amount")).order_by("status")
        return Response({"currency": "RWF", "rows": list(rows)})
