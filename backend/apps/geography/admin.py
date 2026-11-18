"""
Read-only admin views. Structural changes go through ``apps.geography.services``
so they are permission-checked, historically recorded and audited.
"""
from django.contrib import admin

from .models import AdministrativeChange, Cell, District, Province, Sector, Village


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class UnitAdmin(ReadOnlyAdmin):
    list_display = ("code", "name", "valid_from", "valid_to")
    search_fields = ("code", "name")


@admin.register(Province)
class ProvinceAdmin(UnitAdmin):
    pass


@admin.register(District)
class DistrictAdmin(UnitAdmin):
    list_display = UnitAdmin.list_display + ("province",)
    list_filter = ("province",)


@admin.register(Sector)
class SectorAdmin(UnitAdmin):
    list_display = UnitAdmin.list_display + ("district",)
    list_select_related = ("district",)


@admin.register(Cell)
class CellAdmin(UnitAdmin):
    list_display = UnitAdmin.list_display + ("sector",)
    list_select_related = ("sector",)


@admin.register(Village)
class VillageAdmin(UnitAdmin):
    list_display = UnitAdmin.list_display + ("cell",)
    list_select_related = ("cell",)


@admin.register(AdministrativeChange)
class AdministrativeChangeAdmin(ReadOnlyAdmin):
    list_display = ("effective_date", "change_type", "level", "unit_code", "legal_reference", "recorded_by")
    list_filter = ("change_type", "level")
    search_fields = ("unit_code", "legal_reference")
