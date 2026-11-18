from rest_framework import serializers

from .models import Cell, District, Province, Sector, Village

_BASE_FIELDS = ["id", "code", "name", "level", "is_active", "valid_from", "valid_to"]


class _UnitSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    level = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


class ProvinceSerializer(_UnitSerializer):
    class Meta:
        model = Province
        fields = _BASE_FIELDS


class DistrictSerializer(_UnitSerializer):
    province = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = District
        fields = _BASE_FIELDS + ["province"]


class SectorSerializer(_UnitSerializer):
    district = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = Sector
        fields = _BASE_FIELDS + ["district"]


class CellSerializer(_UnitSerializer):
    sector = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = Cell
        fields = _BASE_FIELDS + ["sector"]


class VillageSerializer(_UnitSerializer):
    cell = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = Village
        fields = _BASE_FIELDS + ["cell"]
