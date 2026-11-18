from rest_framework import serializers

from apps.core.api import unit_summary

from .models import Capability, Role, RoleAssignment


class RoleSerializer(serializers.ModelSerializer):
    capabilities = serializers.SlugRelatedField(slug_field="code", many=True, read_only=True)

    class Meta:
        model = Role
        fields = ["code", "name", "description", "level", "account_type", "requires_mfa", "capabilities"]


class CapabilitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Capability
        fields = ["code", "description", "sensitivity"]


class AssignmentSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    user = serializers.CharField(source="user.username", read_only=True)
    role = serializers.CharField(source="role.code", read_only=True)
    scope = serializers.SerializerMethodField()
    assigned_by = serializers.CharField(source="assigned_by.username", read_only=True, default=None)
    revoked_by = serializers.CharField(source="revoked_by.username", read_only=True, default=None)
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = RoleAssignment
        fields = ["id", "user", "role", "level", "scope", "valid_from", "valid_until", "reference",
                  "assigned_by", "revoked_at", "revoked_by", "revocation_reason", "is_current"]

    def get_scope(self, obj):
        return unit_summary(obj.scope_unit)


class AssignmentCreateSerializer(serializers.Serializer):
    username = serializers.CharField()
    role = serializers.SlugRelatedField(slug_field="code", queryset=Role.objects.filter(is_active=True))
    unit_code = serializers.CharField(required=False, allow_blank=True, default="")
    reference = serializers.CharField(max_length=255)
    valid_until = serializers.DateTimeField(required=False, allow_null=True, default=None)


class RevokeSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)
