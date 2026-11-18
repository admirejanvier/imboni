from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("references", views.PaymentViewSet, basename="payment")

urlpatterns = router.urls
