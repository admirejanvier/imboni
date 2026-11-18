"""Role catalogue and scoped role-assignment management."""
from django.contrib.auth import get_user_model
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.api import get_by_public_id, unit_by_code
from apps.geography.area import area_paths
from apps.geography.models import AdministrativeLevel

from . import policy, services
from . import serializers as s
from .models import Capability, Role, RoleAssignment
from .permissions import HoldsCapability


class RoleViewSet(viewsets.ReadOnlyModelViewSet):
    """The role catalogue is configuration, readable by any signed-in staff member."""

    permission_classes = [IsAuthenticated]
    queryset = Role.objects.filter(is_active=True).prefetch_related("capabilities")
    serializer_class = s.RoleSerializer
    lookup_field = "code"


class CapabilityViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = Capability.objects.all()
    serializer_class = s.CapabilitySerializer
    lookup_field = "code"


class AssignmentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """
    Assignments inside the caller's ``access.manage_assignments`` scope.
    A district administrator sees and manages assignments within the district;
    national assignments are visible only to national managers.
    """

    permission_classes = [HoldsCapability]
    required_capability = services.MANAGE_ASSIGNMENTS
    serializer_class = s.AssignmentSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = RoleAssignment.objects.select_related(
            "user", "role", "assigned_by", "revoked_by", "province", "district", "sector", "cell", "village")
        qs = policy.scope_filter(self.request.user, services.MANAGE_ASSIGNMENTS, qs, area_paths())
        params = self.request.query_params
        if username := params.get("username"):
            qs = qs.filter(user__username=username)
        if role := params.get("role"):
            qs = qs.filter(role__code=role)
        if params.get("current") == "true":
            qs = qs.filter(pk__in=RoleAssignment.objects.active().values("pk"))
        return qs

    def create(self, request):
        body = s.AssignmentCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        user = get_user_model().objects.filter(username=data["username"], is_active=True).first()
        if user is None:
            raise ValidationError({"username": "No active user with this username."})
        role = data["role"]
        unit = None
        if role.level != AdministrativeLevel.NATIONAL:
            unit = unit_by_code(role.level, data["unit_code"], field="unit_code")
        assignment = services.assign_role(assigned_by=request.user, user=user, role=role, unit=unit,
                                          reference=data["reference"], valid_until=data["valid_until"],
                                          request=request)
        return Response(s.AssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def revoke(self, request, public_id=None):
        body = s.RevokeSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        assignment = get_by_public_id(self.get_queryset(), public_id, label="assignment")
        services.revoke_assignment(revoked_by=request.user, assignment=assignment,
                                   reason=body.validated_data["reason"], request=request)
        assignment.refresh_from_db()
        return Response(s.AssignmentSerializer(assignment).data)
