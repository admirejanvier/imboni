from rest_framework import serializers

from apps.core.api import unit_summary

from .models import Document, Referral, RequestStatusHistory, ServiceRequest, ServiceType, WorkflowStep


class StepSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkflowStep
        fields = ["position", "code", "name", "handling_level", "can_refer"]


class ServiceTypeSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category.name")
    steps = StepSerializer(source="workflow.steps", many=True, read_only=True)

    class Meta:
        model = ServiceType
        fields = ["code", "name", "description", "category", "outcome", "competent_institution",
                  "citizen_can_apply", "requires_verified_identity", "required_documents", "form_fields", "steps",
                  "is_demo"]


class HistorySerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.username", default=None)
    step = serializers.CharField(source="step.name", default=None)

    class Meta:
        model = RequestStatusHistory
        fields = ["action", "from_status", "to_status", "step", "actor", "comment", "created_at"]


class ReferralSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    referred_by = serializers.CharField(source="referred_by.username", read_only=True)

    class Meta:
        model = Referral
        fields = ["id", "institution", "reason", "status", "external_reference", "referred_by", "notes",
                  "created_at", "updated_at"]


class DocumentSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    uploaded_by = serializers.CharField(source="uploaded_by.username", read_only=True)
    latest_review = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = ["id", "kind", "description", "original_name", "content_type", "size", "sha256", "uploaded_by",
                  "created_at", "latest_review"]

    def get_latest_review(self, obj):
        r = obj.reviews.first()
        return {"outcome": r.outcome, "comment": r.comment, "at": r.created_at} if r else None


class ServiceRequestSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    service_type = serializers.CharField(source="service_type.code")
    service_name = serializers.CharField(source="service_type.name")
    applicant = serializers.SerializerMethodField()
    village = serializers.SerializerMethodField()
    current_step = StepSerializer(read_only=True)
    assigned_to = serializers.CharField(source="assigned_to.username", default=None)

    class Meta:
        model = ServiceRequest
        fields = ["id", "reference", "service_type", "service_name", "applicant", "village", "channel", "status",
                  "current_step", "assigned_to", "form_data", "decision_note", "created_at", "closed_at"]

    def get_applicant(self, obj):
        return {"id": str(obj.applicant.public_id), "full_name": obj.applicant.full_name}

    def get_village(self, obj):
        return unit_summary(obj.village)


class ServiceRequestDetailSerializer(ServiceRequestSerializer):
    history = HistorySerializer(many=True, read_only=True)
    documents = DocumentSerializer(many=True, read_only=True)
    referrals = ReferralSerializer(many=True, read_only=True)
    can_act = serializers.SerializerMethodField()

    class Meta(ServiceRequestSerializer.Meta):
        fields = ServiceRequestSerializer.Meta.fields + ["history", "documents", "referrals", "can_act"]

    def get_can_act(self, obj):
        from .services import can_act

        user = self.context.get("user")
        return bool(user) and can_act(user, obj)


class SubmitSerializer(serializers.Serializer):
    service_type = serializers.SlugRelatedField(slug_field="code", queryset=ServiceType.objects.filter(is_active=True))
    applicant = serializers.UUIDField(required=False)
    form_data = serializers.DictField(required=False, default=dict)
    client_reference = serializers.UUIDField(required=False, allow_null=True, default=None)


class ActSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "reject", "refer"])
    comment = serializers.CharField(required=False, allow_blank=True, default="")
    institution = serializers.CharField(required=False, allow_blank=True, default="")


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)


class AssignSerializer(serializers.Serializer):
    username = serializers.CharField()


class UploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    description = serializers.CharField(required=False, allow_blank=True, default="")


class DocumentReviewSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=["accepted", "rejected"])
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class ReferralUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Referral.Status.choices)
    external_reference = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
