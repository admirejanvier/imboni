from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("schools", views.SchoolViewSet, basename="school")
router.register("enrolments", views.EnrolmentViewSet, basename="enrolment")

urlpatterns = router.urls
