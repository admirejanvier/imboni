from django.core.management.base import BaseCommand

from apps.access.bootstrap import CAPABILITIES, ROLES, bootstrap_access


class Command(BaseCommand):
    help = "Create or update the standard Imboni capabilities and roles (idempotent)."

    def handle(self, *args, **options):
        bootstrap_access()
        self.stdout.write(self.style.SUCCESS(f"{len(CAPABILITIES)} capabilities and {len(ROLES)} roles are up to date."))
