import datetime

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.audit.models import AuditLog
from apps.geography import services
from apps.geography.models import AdministrativeChange, District, Sector, Village

pytestmark = pytest.mark.django_db


def test_lineage_walks_up_the_hierarchy(geo):
    village = geo.villages[(1, 2, 1)]
    assert village.lineage() == {
        "province": geo.province.pk,
        "district": geo.district_a.pk,
        "sector": geo.sectors[1].pk,
        "cell": geo.cells[(1, 2)].pk,
        "village": village.pk,
    }


def test_child_code_must_start_with_parent_code(geo):
    with pytest.raises(ValidationError) as exc:
        Sector.objects.create(code="9901", name="Wrong prefix", district=geo.district_a)
    assert "code" in exc.value.message_dict


def test_village_requires_a_cell_at_database_level(geo):
    # bulk_create bypasses model validation, so this exercises the DB constraint.
    with pytest.raises(IntegrityError), transaction.atomic():
        Village.objects.bulk_create([Village(code="00000001", name="Orphan", cell_id=None)])


def test_unit_cannot_be_moved_to_another_parent(geo):
    sector = geo.sectors[1]
    sector.district = geo.district_b
    with pytest.raises(ValidationError) as exc:
        sector.save()
    assert "district" in exc.value.message_dict


def test_active_names_are_unique_within_parent_at_database_level(geo):
    with pytest.raises(IntegrityError), transaction.atomic():
        Sector.objects.bulk_create([Sector(code="9199", name="Sector A1", district=geo.district_a)])


def test_same_name_allowed_under_a_different_parent(geo):
    Sector.objects.create(code="9202", name="Sector A1", district=geo.district_b)


def test_invalid_date_range_rejected_by_database(geo):
    with pytest.raises(IntegrityError), transaction.atomic():
        District.objects.filter(pk=geo.district_b.pk).update(
            valid_from=datetime.date(2020, 1, 2), valid_to=datetime.date(2020, 1, 1)
        )


def test_rename_records_history_and_audit(geo):
    services.rename_unit(geo.district_b, new_name="District B Renamed",
                         effective_date=datetime.date(2026, 1, 1), legal_reference="Test order 1")
    change = AdministrativeChange.objects.get(unit_code="92", change_type="renamed")
    assert change.details == {"old_name": "District B", "new_name": "District B Renamed"}
    assert AuditLog.objects.filter(action="geography.renamed", target_id=str(geo.district_b.public_id)).exists()


def test_cannot_retire_unit_with_active_children(geo):
    with pytest.raises(ValidationError):
        services.retire_unit(geo.cell_b, effective_date=datetime.date.today())


def test_retire_bottom_up_and_retired_units_are_hidden_by_default(geo):
    today = datetime.date.today()
    services.retire_unit(geo.village_b, effective_date=today)
    services.retire_unit(geo.cell_b, effective_date=today)
    geo.village_b.refresh_from_db()
    assert not geo.village_b.is_active
    assert geo.cell_b.villages.filter(valid_to__isnull=True).count() == 0


def test_child_cannot_outlive_retired_parent(geo):
    today = datetime.date.today()
    services.retire_unit(geo.village_b, effective_date=today)
    services.retire_unit(geo.cell_b, effective_date=today)
    with pytest.raises(ValidationError):
        Village.objects.create(code="92010102", name="Late village", cell=geo.cell_b)


def test_structure_changes_require_national_geography_manager(geo, make_user, grant):
    officer = make_user()
    grant(officer, "district_administrator", geo.district_a)
    with pytest.raises(PermissionDenied):
        services.rename_unit(geo.sectors[1], new_name="X", effective_date=datetime.date.today(), actor=officer)
    assert AuditLog.objects.filter(actor=officer, outcome="denied").exists()

    admin = make_user()
    grant(admin, "national_administrator")
    services.rename_unit(geo.sectors[1], new_name="Renamed", effective_date=datetime.date.today(), actor=admin)


def test_change_records_are_append_only(geo):
    services.rename_unit(geo.district_b, new_name="Z", effective_date=datetime.date.today())
    change = AdministrativeChange.objects.first()
    change.legal_reference = "tampered"
    with pytest.raises(ValidationError):
        change.save()
    with pytest.raises(ValidationError):
        change.delete()


def test_seed_command_is_idempotent(db):
    from django.core.management import call_command

    call_command("seed_geography", "--demo")
    count = District.objects.count()
    villages = Village.objects.count()
    call_command("seed_geography", "--demo")
    assert count == 30
    assert District.objects.count() == 30
    assert Village.objects.count() == villages == 2 * 3 * 2 * 3
