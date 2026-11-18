from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("logs", views.AuditLogViewSet, basename="audit-log")
router.register("data-access", views.DataAccessLogViewSet, basename="data-access-log")

urlpatterns = router.urls
