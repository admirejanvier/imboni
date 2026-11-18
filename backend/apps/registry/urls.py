from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("citizens", views.CitizenViewSet, basename="citizen")
router.register("households", views.HouseholdViewSet, basename="household")
router.register("corrections", views.CorrectionViewSet, basename="correction")
router.register("duplicates", views.DuplicateViewSet, basename="duplicate")

urlpatterns = router.urls
