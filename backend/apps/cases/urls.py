from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("", views.CaseViewSet, basename="case")

urlpatterns = router.urls
