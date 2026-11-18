from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("programmes", views.ProgrammeViewSet, basename="programme")
router.register("referrals", views.ProgrammeReferralViewSet, basename="programme-referral")

urlpatterns = router.urls
