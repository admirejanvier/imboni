from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core.backup import create_backup, verify_backup


class Command(BaseCommand):
    help = "Back up the database with pg_dump, then (by default) prove the backup restores."

    def add_arguments(self, parser):
        parser.add_argument("--dir", default=str(Path(settings.BASE_DIR).parent / "backups"))
        parser.add_argument("--skip-verify", action="store_true")

    def handle(self, *args, dir, skip_verify, **options):
        backup = create_backup(Path(dir))
        if backup.status != "success":
            raise CommandError(f"Backup failed: {backup.details}")
        self.stdout.write(self.style.SUCCESS(f"Backup {backup.file_name} ({backup.size_bytes:,} bytes) "
                                             f"sha256={backup.sha256[:16]}..."))
        if skip_verify:
            self.stdout.write(self.style.WARNING("Restore test skipped: this backup is NOT verified."))
            return
        test = verify_backup(Path(dir) / backup.file_name)
        if test.status != "success":
            raise CommandError(f"Restore test FAILED: {test.details}")
        self.stdout.write(self.style.SUCCESS(f"Restore test passed: {test.details['restored_counts']}"))
