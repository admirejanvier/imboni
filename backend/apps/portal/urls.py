from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("requests", views.PortalRequestViewSet, basename="portal-request")
router.register("cases", views.PortalCaseViewSet, basename="portal-case")
router.register("link-requests", views.LinkRequestViewSet, basename="link-request")

urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="portal-register"),
    path("me/", views.MeView.as_view(), name="portal-me"),
    path("household/", views.HouseholdView.as_view(), name="portal-household"),
    path("announcements/", views.AnnouncementsView.as_view(), name="portal-announcements"),
    path("sync/status/", views.SyncStatusView.as_view(), name="portal-sync-status"),
    *router.urls,
]
