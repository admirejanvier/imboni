from rest_framework import serializers

from apps.access.models import RoleAssignment

from .models import User


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=256, trim_whitespace=False, style={"input_type": "password"})


class MfaCodeSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=32)


class RoleAssignmentSummarySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    role = serializers.CharField(source="role.code")
    role_name = serializers.CharField(source="role.name")
    requires_mfa = serializers.BooleanField(source="role.requires_mfa")
    active_in_session = serializers.SerializerMethodField()
    scope = serializers.SerializerMethodField()

    class Meta:
        model = RoleAssignment
        fields = ["id", "role", "role_name", "level", "scope", "requires_mfa", "active_in_session",
                  "valid_from", "valid_until"]

    def get_active_in_session(self, obj):
        return not obj.role.requires_mfa or self.context.get("mfa_verified", False)

    def get_scope(self, obj):
        unit = obj.scope_unit
        if unit is None:
            return {"level": "national", "code": None, "name": "Rwanda"}
        return {"level": unit.level, "code": unit.code, "name": unit.name}


class CurrentUserSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    mfa = serializers.SerializerMethodField()
    role_assignments = serializers.SerializerMethodField()

    capabilities = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "display_name", "account_type", "mfa", "capabilities", "role_assignments"]

    def get_capabilities(self, user):
        """Capabilities usable in THIS session (MFA-protected roles count only once MFA is passed).
        For showing/hiding UI only; every API call is still authorised server-side."""
        verified = getattr(user, "mfa_verified", False) is True
        codes = set()
        for a in self._assignments(user):
            if a.role.requires_mfa and not verified:
                continue
            codes.update(c.code for c in a.role.capabilities.all())
        return sorted(codes)

    def _assignments(self, user):
        if not hasattr(self, "_cached_assignments"):
            self._cached_assignments = list(
                RoleAssignment.objects.active()
                .filter(user=user)
                .select_related("role", "province", "district", "sector", "cell", "village")
                .prefetch_related("role__capabilities")
            )
        return self._cached_assignments

    def get_mfa(self, user):
        verified = getattr(user, "mfa_verified", False) is True
        required = any(a.role.requires_mfa for a in self._assignments(user))
        return {
            "enrolled": user.has_confirmed_mfa,
            "verified_in_session": verified,
            "required_by_roles": required,
            "action_needed": (
                "enrol" if required and not user.has_confirmed_mfa
                else "verify" if required and not verified
                else None
            ),
        }

    def get_role_assignments(self, user):
        context = {"mfa_verified": getattr(user, "mfa_verified", False) is True}
        return RoleAssignmentSummarySerializer(self._assignments(user), many=True, context=context).data
