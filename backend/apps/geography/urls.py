from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("provinces", views.ProvinceViewSet, basename="province")
router.register("districts", views.DistrictViewSet, basename="district")
router.register("sectors", views.SectorViewSet, basename="sector")
router.register("cells", views.CellViewSet, basename="cell")
router.register("villages", views.VillageViewSet, basename="village")

urlpatterns = router.urls
