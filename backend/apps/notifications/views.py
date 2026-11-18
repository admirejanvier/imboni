from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.access.permissions import HoldsCapability
from apps.core.api import any_unit_by_code
from apps.geography.area import relevant_area_q

from . import services
from .models import Announcement, Notification


class NotificationSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "channel", "title", "body", "related_type", "related_id", "status", "created_at",
                  "read_at"]


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The signed-in user's own in-app notifications (staff and citizens)."""

    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user, channel="in_app")
        if self.request.query_params.get("unread") == "true":
            qs = qs.filter(read_at__isnull=True)
        return qs

    @action(detail=True, methods=["post"])
    def read(self, request, public_id=None):
        updated = self.get_queryset().filter(public_id=public_id, read_at__isnull=True).update(
            read_at=timezone.now())
        return Response({"updated": updated})

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        return Response({"updated": self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())})

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"unread": self.get_queryset().filter(read_at__isnull=True).count()})


class AnnouncementSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    area = serializers.CharField(source="area_label", read_only=True)
    published_by = serializers.CharField(source="published_by.username", read_only=True)

    class Meta:
        model = Announcement
        fields = ["id", "title", "body", "priority", "area_level", "area", "published_by", "recipients_count",
                  "audience_staff", "audience_citizens", "created_at"]
        read_only_fields = ["area_level", "recipients_count"]


class AnnouncementCreateSerializer(serializers.Serializer):
    unit_code = serializers.CharField(required=False, allow_blank=True, default="",
                                      help_text="Leave empty for a national announcement.")
    title = serializers.CharField(max_length=200)
    body = serializers.CharField()
    priority = serializers.ChoiceField(choices=Announcement.Priority.choices, default="normal")
    audience_staff = serializers.BooleanField(default=True)
    audience_citizens = serializers.BooleanField(default=True)


class AnnouncementViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Announcements relevant to the caller's area (own area, areas below it, and areas above it)."""

    permission_classes = [HoldsCapability]
    required_capability = "geography.view"
    serializer_class = AnnouncementSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        return Announcement.objects.select_related(
            "published_by", "province", "district", "sector", "cell", "village"
        ).filter(relevant_area_q(self.request.user, "geography.view"))

    def create(self, request):
        body = AnnouncementCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        unit = any_unit_by_code(data.pop("unit_code"))
        a = services.publish_announcement(actor=request.user, unit=unit, **data)
        return Response(AnnouncementSerializer(a).data, status=status.HTTP_201_CREATED)
