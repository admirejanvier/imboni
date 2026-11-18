from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("roles", views.RoleViewSet, basename="role")
router.register("capabilities", views.CapabilityViewSet, basename="capability")
router.register("assignments", views.AssignmentViewSet, basename="assignment")

urlpatterns = router.urls
