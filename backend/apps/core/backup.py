"""
Database backup and restore testing with PostgreSQL's own tools.

* ``create_backup`` runs pg_dump (custom format, compressed) and records size and SHA-256.
* ``verify_backup`` restores a file into a temporary database, compares row
  counts of key tables with the live database, then drops the temporary
  database. A backup that has never been restored is not considered verified.

Backups contain personal data: store them encrypted, off the application
server, with access restricted (see docs/operations/backup-and-recovery.md).
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import uuid
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.utils import timezone

from .models import BackupRecord

KEY_TABLES = ["accounts_user", "geography_village", "registry_citizen", "registry_household",
              "services_servicerequest", "cases_case", "audit_auditlog"]


def _pg_tool(name: str) -> str:
    configured = os.environ.get("PG_BIN_DIR")
    candidates = [Path(configured) / name] if configured else []
    candidates += [Path(r"C:\Program Files\PostgreSQL\18\bin") / f"{name}.exe"]
    for c in candidates:
        if c.exists():
            return str(c)
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} not found. Set PG_BIN_DIR to PostgreSQL's bin directory.")
    return found


def _env():
    db = settings.DATABASES["default"]
    env = os.environ.copy()
    env["PGPASSWORD"] = db["PASSWORD"]
    return env, ["-h", db["HOST"], "-p", str(db["PORT"]), "-U", db["USER"]]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup(target_dir: Path) -> BackupRecord:
    started = timezone.now()
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"imboni-{started:%Y%m%d-%H%M%S}.dump"
    env, conn = _env()
    proc = subprocess.run([_pg_tool("pg_dump"), *conn, "-Fc", "-f", str(path), settings.DATABASES["default"]["NAME"]],
                          env=env, capture_output=True, text=True)
    ok = proc.returncode == 0 and path.exists()
    return BackupRecord.objects.create(
        kind=BackupRecord.Kind.BACKUP, status="success" if ok else "failed", file_name=path.name,
        size_bytes=path.stat().st_size if path.exists() else 0, sha256=_sha256(path) if ok else "",
        details={"stderr": proc.stderr[-500:]} if not ok else {}, started_at=started)


def _counts(cursor) -> dict:
    out = {}
    for t in KEY_TABLES:
        cursor.execute(f'SELECT COUNT(*) FROM "{t}"')  # table names are constants above
        out[t] = cursor.fetchone()[0]
    return out


def verify_backup(path: Path) -> BackupRecord:
    import psycopg

    started = timezone.now()
    db = settings.DATABASES["default"]
    scratch = f"imboni_restore_test_{uuid.uuid4().hex[:8]}"
    env, conn = _env()
    details: dict = {"scratch_database": scratch}
    status = "failed"
    with connection.cursor() as c:
        live = _counts(c)
    admin = psycopg.connect(host=db["HOST"], port=db["PORT"], user=db["USER"], password=db["PASSWORD"],
                            dbname="postgres", autocommit=True)
    try:
        admin.execute(f'CREATE DATABASE "{scratch}"')
        proc = subprocess.run([_pg_tool("pg_restore"), *conn, "--no-owner", "-d", scratch, str(path)],
                              env=env, capture_output=True, text=True)
        details["restore_exit_code"] = proc.returncode
        if proc.returncode != 0:
            details["stderr"] = proc.stderr[-500:]
        with psycopg.connect(host=db["HOST"], port=db["PORT"], user=db["USER"], password=db["PASSWORD"],
                             dbname=scratch) as restored, restored.cursor() as rc:
            restored_counts = _counts(rc)
        details["live_counts"], details["restored_counts"] = live, restored_counts
        # Rows may be added to the live DB after the backup was taken, never removed (append-only audit).
        details["consistent"] = all(restored_counts[t] <= live[t] for t in KEY_TABLES) and \
            restored_counts["geography_village"] == live["geography_village"]
        status = "success" if proc.returncode == 0 and details["consistent"] else "failed"
    except Exception as exc:  # noqa: BLE001 - the failure itself is the result
        details["error"] = f"{type(exc).__name__}: {exc}"[:500]
    finally:
        admin.execute(f'DROP DATABASE IF EXISTS "{scratch}"')
        admin.close()
    return BackupRecord.objects.create(kind=BackupRecord.Kind.RESTORE_TEST, status=status, file_name=path.name,
                                       size_bytes=path.stat().st_size if path.exists() else 0,
                                       sha256=_sha256(path) if path.exists() else "", details=details,
                                       started_at=started)
