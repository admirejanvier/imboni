"""
Seed development geography.

* Provinces and districts: the 5 provinces (incl. City of Kigali) and 30
  districts of Rwanda. Names are public; the numeric codes follow the NISR
  scheme as understood at the time of writing and MUST be verified against the
  official NISR administrative-unit list before any pilot.
* Sectors, cells and villages (--demo): clearly synthetic units named
  "Demo ..." under two districts, for development and testing only. The real
  416 sectors / 2,148 cells / 14,837 villages should be loaded from the
  official dataset through a dedicated import (Phase 2 follow-up).

Idempotent: units that already exist (by code) are left untouched.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.geography.models import Cell, District, Province, Sector, Village
from apps.geography.services import create_unit

PROVINCES = {
    "1": ("City of Kigali", {"11": "Nyarugenge", "12": "Gasabo", "13": "Kicukiro"}),
    "2": ("Southern Province", {"21": "Nyanza", "22": "Gisagara", "23": "Nyaruguru", "24": "Huye",
                                "25": "Nyamagabe", "26": "Ruhango", "27": "Muhanga", "28": "Kamonyi"}),
    "3": ("Western Province", {"31": "Karongi", "32": "Rutsiro", "33": "Rubavu", "34": "Nyabihu",
                               "35": "Ngororero", "36": "Rusizi", "37": "Nyamasheke"}),
    "4": ("Northern Province", {"41": "Rulindo", "42": "Gakenke", "43": "Musanze", "44": "Burera",
                                "45": "Gicumbi"}),
    "5": ("Eastern Province", {"51": "Rwamagana", "52": "Nyagatare", "53": "Gatsibo", "54": "Kayonza",
                               "55": "Kirehe", "56": "Ngoma", "57": "Bugesera"}),
}

DEMO_DISTRICTS = ["12", "24"]  # Gasabo, Huye
DEMO_SECTORS, DEMO_CELLS, DEMO_VILLAGES = 3, 2, 3
SOURCE = "development seed data"


def _get_or_create(model, *, level, code, name, parent=None):
    existing = model.objects.filter(code=code).first()
    if existing:
        return existing, False
    return create_unit(level=level, code=code, name=name, parent=parent, legal_reference=SOURCE), True


class Command(BaseCommand):
    help = "Seed provinces and districts, and optionally synthetic sectors/cells/villages (--demo)."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Also create synthetic demo units below districts.")

    @transaction.atomic
    def handle(self, *args, demo=False, **options):
        created = 0
        for p_code, (p_name, districts) in PROVINCES.items():
            province, new = _get_or_create(Province, level="province", code=p_code, name=p_name)
            created += new
            for d_code, d_name in districts.items():
                _, new = _get_or_create(District, level="district", code=d_code, name=d_name, parent=province)
                created += new

        if demo:
            for d_code in DEMO_DISTRICTS:
                district = District.objects.get(code=d_code)
                for s in range(1, DEMO_SECTORS + 1):
                    sector, new = _get_or_create(Sector, level="sector", code=f"{d_code}{s:02d}",
                                                 name=f"Demo Sector {s:02d}", parent=district)
                    created += new
                    for c in range(1, DEMO_CELLS + 1):
                        cell, new = _get_or_create(Cell, level="cell", code=f"{sector.code}{c:02d}",
                                                   name=f"Demo Cell {c:02d}", parent=sector)
                        created += new
                        for v in range(1, DEMO_VILLAGES + 1):
                            _, new = _get_or_create(Village, level="village", code=f"{cell.code}{v:02d}",
                                                    name=f"Demo Village {v:02d}", parent=cell)
                            created += new

        self.stdout.write(self.style.SUCCESS(f"Geography seeded: {created} new units."))
        self.stdout.write(self.style.WARNING(
            "Reminder: district codes must be verified against the official NISR list before any pilot."
        ))
