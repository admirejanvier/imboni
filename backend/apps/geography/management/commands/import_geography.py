"""
Import the official administrative units from a CSV file (e.g. the NISR list).

Expected columns (header row required, UTF-8):
  province_code, province_name, district_code, district_name, sector_code,
  sector_name, cell_code, cell_name, village_code, village_name

* Idempotent: units that already exist with the same code AND name are left alone.
* A code that exists with a DIFFERENT name or parent is reported as a conflict
  and nothing is changed for it: renames and transfers must go through the
  geography services with a legal reference.
* ``--dry-run`` (the default) validates and reports without writing.
  ``--commit`` writes inside one transaction (all or nothing).
"""
import csv
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.geography.models import Cell, District, Province, Sector, Village
from apps.geography.services import create_unit

LEVELS = [
    ("province", Province, None),
    ("district", District, "province"),
    ("sector", Sector, "district"),
    ("cell", Cell, "sector"),
    ("village", Village, "cell"),
]
REQUIRED = [f"{lvl}_{f}" for lvl, _, _ in LEVELS for f in ("code", "name")]


class Command(BaseCommand):
    help = "Validate (default) or import (--commit) official administrative units from CSV."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")
        parser.add_argument("--commit", action="store_true", help="Write to the database (default is a dry run).")
        parser.add_argument("--legal-reference", default="", help="Source document of the dataset, e.g. NISR list version.")

    def handle(self, csv_path, commit, legal_reference, **options):
        path = Path(csv_path)
        if not path.exists():
            raise CommandError(f"File not found: {path}")
        if commit and not legal_reference.strip():
            raise CommandError("--legal-reference is required with --commit.")
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
            if missing:
                raise CommandError(f"Missing columns: {', '.join(missing)}")
            rows = list(reader)

        stats = {"rows": len(rows), "created": 0, "existing": 0, "conflicts": []}
        try:
            with transaction.atomic():
                cache: dict[tuple[str, str], object] = {}
                for line_no, row in enumerate(rows, start=2):
                    parent = None
                    for level, model, parent_field in LEVELS:
                        code, name = row[f"{level}_code"].strip(), row[f"{level}_name"].strip()
                        if not code or not name:
                            stats["conflicts"].append(f"line {line_no}: empty {level} code or name")
                            break
                        key = (level, code)
                        unit = cache.get(key) or model.objects.filter(code=code).first()
                        if unit is None:
                            try:
                                unit = create_unit(level=level, code=code, name=name, parent=parent,
                                                   legal_reference=legal_reference or "import dry run")
                            except ValidationError as exc:
                                stats["conflicts"].append(f"line {line_no}: {level} {code}: {exc.messages}")
                                break
                            stats["created"] += 1
                        else:
                            if key not in cache:
                                stats["existing"] += 1
                            wrong_parent = parent_field and getattr(unit, f"{parent_field}_id") != parent.pk
                            if unit.name != name or wrong_parent:
                                stats["conflicts"].append(
                                    f"line {line_no}: {level} {code} exists as '{unit.name}'"
                                    + (" under a different parent" if wrong_parent else "")
                                    + f"; file says '{name}'. Use the geography services to rename/transfer.")
                                break
                        cache[key] = unit
                        parent = unit
                if not commit or stats["conflicts"]:
                    raise _Rollback()
        except _Rollback:
            pass

        mode = "COMMITTED" if commit and not stats["conflicts"] else "DRY RUN (nothing written)"
        self.stdout.write(f"{mode}: {stats['rows']} rows, {stats['created']} units would be/were created, "
                          f"{stats['existing']} already existed, {len(stats['conflicts'])} conflicts.")
        for c in stats["conflicts"][:50]:
            self.stdout.write(self.style.WARNING(c))
        if commit and stats["conflicts"]:
            raise CommandError("Import aborted because of conflicts; nothing was written.")


class _Rollback(Exception):
    pass
