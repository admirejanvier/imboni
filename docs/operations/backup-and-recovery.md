# Backup and recovery

## Backup + restore test (one command)

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py backup_database            # writes ..\backups\imboni-YYYYMMDD-HHMMSS.dump
```

The command runs `pg_dump -Fc`, records size and SHA-256 in `BackupRecord`,
then **restores the file into a temporary database**, compares row counts of
key tables with the live database and drops the temporary database. A backup
that fails its restore test makes the command fail.

Verified on 2026-11-18 against the development database
(11,954 synthetic residents, 3,000 households): restore test passed.

## Rules

* Backups contain personal data. Store them **encrypted**, off the application
  server, with access limited to named operators; never in Git (`backups/` and
  `*.dump` are ignored).
* Keep `MFA_ENCRYPTION_KEY` and `DJANGO_SECRET_KEY` backed up separately from
  database dumps; without the MFA key every authenticator must be re-enrolled.
* Schedule daily backups with weekly restore tests (cron / Task Scheduler or
  a Celery beat job in Phase 13); review `BackupRecord` for failures.

## Manual restore

```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" -h localhost -U imboni_app --no-owner -d <empty_database> <file.dump>
```
