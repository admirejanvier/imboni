"""
Read-only API for the administrative structure.

The structure itself (names and codes of districts, sectors, cells and
villages) is public reference data, so any user holding ``geography.view`` can
read all of it. Records *located* in that structure (citizens, households,
cases) are scope-filtered by their own modules. See ADR 0002.
"""
from django.db.models import QuerySet
from rest_framework import viewsets

from apps.access.permissions import HoldsCapability

from . import serializers
from .models import Cell, District, Province, Sector, Village


class _UnitViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [HoldsCapability]
    required_capability = "geography.view"
    lookup_field = "code"
    parent_param: str | None = None  # query parameter that filters by parent code

    def get_queryset(self) -> QuerySet:
        qs = self.queryset.all()
        if self.request.query_params.get("include_retired") != "true":
            qs = qs.filter(valid_to__isnull=True)
        if self.parent_param and (parent_code := self.request.query_params.get(self.parent_param)):
            qs = qs.filter(**{f"{self.parent_param}__code": parent_code})
        if search := self.request.query_params.get("search"):
            qs = qs.filter(name__icontains=search[:100])
        return qs


class ProvinceViewSet(_UnitViewSet):
    queryset = Province.objects.all()
    serializer_class = serializers.ProvinceSerializer


class DistrictViewSet(_UnitViewSet):
    queryset = District.objects.select_related("province")
    serializer_class = serializers.DistrictSerializer
    parent_param = "province"


class SectorViewSet(_UnitViewSet):
    queryset = Sector.objects.select_related("district")
    serializer_class = serializers.SectorSerializer
    parent_param = "district"


class CellViewSet(_UnitViewSet):
    queryset = Cell.objects.select_related("sector")
    serializer_class = serializers.CellSerializer
    parent_param = "sector"


class VillageViewSet(_UnitViewSet):
    queryset = Village.objects.select_related("cell")
    serializer_class = serializers.VillageSerializer
    parent_param = "cell"
