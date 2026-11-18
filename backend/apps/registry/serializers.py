from rest_framework import serializers

from apps.core.api import unit_summary

from .models import (
    Citizen,
    CitizenContact,
    CitizenIdentifier,
    CitizenVerification,
    DuplicateCandidate,
    Household,
    HouseholdMembership,
    IdentifierType,
    RecordCorrection,
    Relationship,
    ResidencyRecord,
    Sex,
)


class IdentifierSerializer(serializers.ModelSerializer):
    value = serializers.SerializerMethodField()

    class Meta:
        model = CitizenIdentifier
        fields = ["id_type", "value", "verified_at"]

    def get_value(self, obj):
        visible = self.context.get("identifier_visible_ids", set())
        return obj.normalised_value if obj.citizen_id in visible else obj.masked


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = CitizenContact
        fields = ["kind", "value", "is_primary"]


class CitizenSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    full_name = serializers.CharField(read_only=True)
    village = serializers.SerializerMethodField()
    identifiers = IdentifierSerializer(many=True, read_only=True)
    contacts = ContactSerializer(many=True, read_only=True)
    household = serializers.SerializerMethodField()
    merged_into = serializers.UUIDField(source="merged_into.public_id", read_only=True, default=None)

    class Meta:
        model = Citizen
        fields = ["id", "given_name", "family_name", "other_names", "full_name", "sex", "date_of_birth",
                  "date_of_birth_estimated", "nationality", "village", "status", "verification_status",
                  "merged_into", "identifiers", "contacts", "household", "created_at"]

    def get_village(self, obj):
        return unit_summary(obj.village)

    def get_household(self, obj):
        m = next((m for m in obj.household_memberships.all() if m.end_date is None), None)
        if m is None:
            return None
        return {"id": str(m.household.public_id), "code": m.household.code, "relationship": m.relationship}


class _IdentifierInput(serializers.Serializer):
    id_type = serializers.ChoiceField(choices=IdentifierType.choices)
    value = serializers.CharField(max_length=40)


class _ContactInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=CitizenContact.Kind.choices)
    value = serializers.CharField(max_length=254)


class CitizenCreateSerializer(serializers.Serializer):
    village_code = serializers.CharField()
    given_name = serializers.CharField(max_length=100)
    family_name = serializers.CharField(max_length=100)
    other_names = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    sex = serializers.ChoiceField(choices=Sex.choices, default=Sex.UNKNOWN)
    date_of_birth = serializers.DateField(required=False, allow_null=True, default=None)
    date_of_birth_estimated = serializers.BooleanField(default=False)
    nationality = serializers.CharField(max_length=2, default="RW")
    identifiers = _IdentifierInput(many=True, required=False, default=list)
    contacts = _ContactInput(many=True, required=False, default=list)


class MoveSerializer(serializers.Serializer):
    village_code = serializers.CharField()
    reason = serializers.CharField(max_length=255)
    on = serializers.DateField(required=False, allow_null=True, default=None)


class VerificationSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    verified_by = serializers.CharField(source="verified_by.username", read_only=True)

    class Meta:
        model = CitizenVerification
        fields = ["id", "method", "outcome", "reference", "notes", "verified_by", "created_at"]
        read_only_fields = ["id", "verified_by", "created_at"]


class StatusChangeSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[Citizen.Status.DECEASED, Citizen.Status.EMIGRATED])
    reason = serializers.CharField(max_length=255)


class CorrectionSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    citizen = serializers.UUIDField(source="citizen.public_id", read_only=True)
    requested_by = serializers.CharField(source="requested_by.username", read_only=True)
    reviewed_by = serializers.CharField(source="reviewed_by.username", read_only=True, default=None)

    class Meta:
        model = RecordCorrection
        fields = ["id", "citizen", "field_name", "old_value", "new_value", "reason", "evidence_reference",
                  "status", "requested_by", "reviewed_by", "reviewed_at", "review_comment", "created_at"]
        read_only_fields = ["id", "citizen", "old_value", "status", "requested_by", "reviewed_by", "reviewed_at",
                            "review_comment", "created_at"]


class ReviewSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class DuplicateSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    citizen_a = serializers.SerializerMethodField()
    citizen_b = serializers.SerializerMethodField()

    class Meta:
        model = DuplicateCandidate
        fields = ["id", "citizen_a", "citizen_b", "score", "reasons", "status", "resolved_at", "resolution_note"]

    def _brief(self, c):
        return {"id": str(c.public_id), "full_name": c.full_name, "date_of_birth": c.date_of_birth,
                "village": unit_summary(c.village), "status": c.status}

    def get_citizen_a(self, obj):
        return self._brief(obj.citizen_a)

    def get_citizen_b(self, obj):
        return self._brief(obj.citizen_b)


class ResolveDuplicateSerializer(serializers.Serializer):
    is_duplicate = serializers.BooleanField()
    keep = serializers.UUIDField(required=False, allow_null=True, default=None)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class MembershipSerializer(serializers.ModelSerializer):
    citizen = serializers.SerializerMethodField()

    class Meta:
        model = HouseholdMembership
        fields = ["id", "citizen", "relationship", "start_date", "end_date", "end_reason"]

    def get_citizen(self, obj):
        c = obj.citizen
        return {"id": str(c.public_id), "full_name": c.full_name, "sex": c.sex, "date_of_birth": c.date_of_birth}


class HouseholdSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    village = serializers.SerializerMethodField()
    members = serializers.SerializerMethodField()
    member_count = serializers.SerializerMethodField()

    class Meta:
        model = Household
        fields = ["id", "code", "village", "address_description", "status", "dissolved_on", "member_count",
                  "members", "created_at"]

    def get_village(self, obj):
        return unit_summary(obj.village)

    def _active(self, obj):
        return [m for m in obj.memberships.all() if m.end_date is None]

    def get_members(self, obj):
        return MembershipSerializer(self._active(obj), many=True).data

    def get_member_count(self, obj):
        return len(self._active(obj))


class HouseholdCreateSerializer(serializers.Serializer):
    village_code = serializers.CharField()
    head = serializers.UUIDField()
    address_description = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class AddMemberSerializer(serializers.Serializer):
    citizen = serializers.UUIDField()
    relationship = serializers.ChoiceField(choices=[c for c in Relationship.choices if c[0] != "head"])


class EndMembershipSerializer(serializers.Serializer):
    citizen = serializers.UUIDField()
    reason = serializers.CharField(max_length=255)


class ChangeHeadSerializer(serializers.Serializer):
    new_head = serializers.UUIDField()
    former_head_relationship = serializers.ChoiceField(
        choices=[c for c in Relationship.choices if c[0] != "head"])


class ResidencySerializer(serializers.ModelSerializer):
    village = serializers.SerializerMethodField()

    class Meta:
        model = ResidencyRecord
        fields = ["village", "start_date", "end_date", "reason"]

    def get_village(self, obj):
        return unit_summary(obj.village)
