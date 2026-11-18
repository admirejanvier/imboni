from django.core.management.base import BaseCommand

from apps.services.bootstrap import SERVICE_TYPES, bootstrap_services


class Command(BaseCommand):
    help = "Create or update the DEMONSTRATION service catalogue and workflows (idempotent)."

    def handle(self, *args, **options):
        bootstrap_services()
        self.stdout.write(self.style.SUCCESS(f"{len(SERVICE_TYPES)} demo service types are up to date."))
        self.stdout.write(self.style.WARNING("These are examples, not an official service catalogue."))
