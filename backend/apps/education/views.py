from django.core.exceptions import PermissionDenied
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.response import Response

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.audit.services import record
from apps.core.api import get_by_public_id, unit_by_code, unit_summary
from apps.geography.area import village_paths
from apps.registry.models import Citizen

from .models import EnrolmentVerification, School

PATHS = village_paths("village")


class SchoolSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    village = serializers.SerializerMethodField()
    village_code = serializers.CharField(write_only=True)

    class Meta:
        model = School
        fields = ["id", "code", "name", "level", "village", "village_code", "is_active"]

    def get_village(self, obj):
        return unit_summary(obj.village)


class SchoolViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                    viewsets.GenericViewSet):
    """Schools in the caller's area. Registering one needs education.verify over its village."""

    permission_classes = [HoldsCapability]
    required_capability = "education.view"
    serializer_class = SchoolSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = policy.scope_filter(self.request.user, "education.view", School.objects.select_related("village"),
                                 PATHS)
        if level := self.request.query_params.get("level"):
            qs = qs.filter(level=level)
        return qs

    def perform_create(self, serializer):
        village = unit_by_code("village", serializer.validated_data.pop("village_code"), field="village_code")
        if not policy.has_capability(self.request.user, "education.verify", village):
            raise PermissionDenied("You cannot register schools in this area.")
        school = serializer.save(village=village)
        record("education.register_school", actor=self.request.user, target=school)


class EnrolmentSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    student = serializers.UUIDField(source="student.public_id", read_only=True)
    school = serializers.UUIDField(source="school.public_id", read_only=True, default=None)
    verified_by = serializers.CharField(source="verified_by.username", read_only=True)

    class Meta:
        model = EnrolmentVerification
        fields = ["id", "student", "school", "academic_year", "status", "method", "reference", "notes",
                  "verified_by", "verified_at"]


class EnrolmentInput(serializers.Serializer):
    student = serializers.UUIDField()
    school = serializers.UUIDField(required=False, allow_null=True, default=None)
    academic_year = serializers.RegexField(r"^\d{4}-\d{4}$")
    status = serializers.ChoiceField(choices=EnrolmentVerification.Status.choices)
    method = serializers.ChoiceField(choices=[c for c in EnrolmentVerification.Method.choices
                                              if c[0] != "integration"])
    reference = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class EnrolmentViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "education.view"
    serializer_class = EnrolmentSerializer

    def get_queryset(self):
        qs = EnrolmentVerification.objects.select_related("student", "school", "verified_by")
        qs = policy.scope_filter(self.request.user, "education.view", qs, village_paths("student__village"))
        if student := self.request.query_params.get("student"):
            qs = qs.filter(student__public_id=student)
        return qs

    def create(self, request):
        body = EnrolmentInput(data=request.data)
        body.is_valid(raise_exception=True)
        d = dict(body.validated_data)
        student = get_by_public_id(
            policy.scope_filter(request.user, "education.verify", Citizen.objects.select_related("village"), PATHS),
            d.pop("student"), label="citizen")
        school_id = d.pop("school")
        school = get_by_public_id(School.objects.all(), school_id, label="school") if school_id else None
        v = EnrolmentVerification(student=student, school=school, verified_by=request.user, **d)
        v.full_clean()
        v.save()
        record("education.verify_enrolment", actor=request.user, target=student,
               details={"year": v.academic_year, "status": v.status})
        return Response(EnrolmentSerializer(v).data, status=status.HTTP_201_CREATED)
