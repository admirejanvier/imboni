from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.access import policy
from apps.access.permissions import HoldsCapability
from apps.audit.services import record
from apps.core.api import any_unit_by_code, get_by_public_id
from apps.geography.area import relevant_area_q, village_paths
from apps.registry.models import Citizen

from .models import CommunityMeeting, CommunityProject, MeetingAttendance, ProjectUpdate

AREA_FIELDS = ("province", "district", "sector", "cell", "village")


def _require_manage(user, unit):
    if not policy.has_capability(user, "community.manage", unit):
        raise PermissionDenied("You cannot manage community activities in this area.")


class MeetingSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    area = serializers.CharField(source="area_label", read_only=True)
    unit_code = serializers.CharField(write_only=True)
    attendance_summary = serializers.SerializerMethodField()

    class Meta:
        model = CommunityMeeting
        fields = ["id", "meeting_type", "title", "scheduled_for", "location", "agenda", "minutes", "status",
                  "area_level", "area", "unit_code", "attendance_summary"]
        read_only_fields = ["area_level", "status", "minutes"]

    def get_attendance_summary(self, obj):
        rows = list(obj.attendance.values_list("present", flat=True))
        return {"recorded": len(rows), "present": sum(rows)}


class AttendanceInput(serializers.Serializer):
    records = serializers.ListField(child=serializers.DictField(), max_length=1000)


class MeetingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                     viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "community.view"
    serializer_class = MeetingSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        return CommunityMeeting.objects.select_related(*AREA_FIELDS).filter(
            relevant_area_q(self.request.user, "community.view"))

    def perform_create(self, serializer):
        unit = any_unit_by_code(serializer.validated_data.pop("unit_code"))
        _require_manage(self.request.user, unit)
        meeting = CommunityMeeting(organised_by=self.request.user, **serializer.validated_data)
        meeting.set_area(unit)
        meeting.save()
        serializer.instance = meeting
        record("community.schedule_meeting", actor=self.request.user, target=meeting)

    @action(detail=True, methods=["post"])
    def held(self, request, public_id=None):
        meeting = self.get_object()
        _require_manage(request.user, meeting.area_unit)
        meeting.status = CommunityMeeting.Status.HELD
        meeting.minutes = str(request.data.get("minutes", ""))
        meeting.save(update_fields=["status", "minutes", "updated_at"])
        return Response(MeetingSerializer(meeting).data)

    @action(detail=True, methods=["post"])
    def attendance(self, request, public_id=None):
        """Record attendance for residents of the meeting's area: [{"citizen": uuid, "present": bool}]."""
        meeting = self.get_object()
        unit = meeting.area_unit
        if unit is None or unit.level not in ("village", "cell"):
            raise ValidationError("Attendance is recorded for village and cell meetings only.")
        _require_manage(request.user, unit)
        body = AttendanceInput(data=request.data)
        body.is_valid(raise_exception=True)
        residents = Citizen.objects.filter(status="active", **{village_paths("village")[unit.level]: unit.pk})
        saved = 0
        with transaction.atomic():
            for row in body.validated_data["records"]:
                citizen = get_by_public_id(residents, row.get("citizen"), label="resident of this area")
                MeetingAttendance.objects.update_or_create(
                    meeting=meeting, citizen=citizen,
                    defaults={"present": bool(row.get("present")), "recorded_by": request.user})
                saved += 1
        return Response({"saved": saved, **MeetingSerializer(meeting).data["attendance_summary"]})


class ProjectSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    area = serializers.CharField(source="area_label", read_only=True)
    unit_code = serializers.CharField(write_only=True)

    class Meta:
        model = CommunityProject
        fields = ["id", "name", "description", "status", "start_date", "end_date", "progress_percent",
                  "budget_rwf", "area_level", "area", "unit_code", "created_at"]
        read_only_fields = ["area_level", "progress_percent"]


class ProgressInput(serializers.Serializer):
    progress_percent = serializers.IntegerField(min_value=0, max_value=100)
    note = serializers.CharField()
    status = serializers.ChoiceField(choices=CommunityProject.Status.choices, required=False)


class ProjectViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                     viewsets.GenericViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "community.view"
    serializer_class = ProjectSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = CommunityProject.objects.select_related(*AREA_FIELDS).filter(
            relevant_area_q(self.request.user, "community.view"))
        if st := self.request.query_params.get("status"):
            qs = qs.filter(status=st)
        return qs

    def perform_create(self, serializer):
        unit = any_unit_by_code(serializer.validated_data.pop("unit_code"))
        _require_manage(self.request.user, unit)
        project = CommunityProject(created_by=self.request.user, **serializer.validated_data)
        project.set_area(unit)
        project.save()
        serializer.instance = project
        record("community.create_project", actor=self.request.user, target=project)

    @action(detail=True, methods=["post"])
    def progress(self, request, public_id=None):
        body = ProgressInput(data=request.data)
        body.is_valid(raise_exception=True)
        project = self.get_object()
        _require_manage(request.user, project.area_unit)
        with transaction.atomic():
            ProjectUpdate.objects.create(project=project, progress_percent=body.validated_data["progress_percent"],
                                         note=body.validated_data["note"], author=request.user)
            project.progress_percent = body.validated_data["progress_percent"]
            if "status" in body.validated_data:
                project.status = body.validated_data["status"]
            elif project.progress_percent == 100:
                project.status = CommunityProject.Status.COMPLETED
            project.save(update_fields=["progress_percent", "status", "updated_at"])
        return Response(ProjectSerializer(project).data, status=status.HTTP_200_OK)
