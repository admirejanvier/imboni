from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("types", views.ServiceTypeViewSet, basename="service-type")
router.register("requests", views.ServiceRequestViewSet, basename="service-request")
router.register("documents", views.DocumentViewSet, basename="document")
router.register("referrals", views.ReferralViewSet, basename="referral")

urlpatterns = router.urls
