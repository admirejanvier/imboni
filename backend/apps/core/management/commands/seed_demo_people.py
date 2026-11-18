"""
Generate SYNTHETIC residents and households for development, demos and
performance testing. Never run against a database holding real data.

Names are drawn from a small list of common Kinyarwanda given names combined
with "Synthetic"-style family names so that generated people are obviously fake.
"""
import random
from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.geography.models import Village
from apps.registry.models import (
    Citizen,
    Household,
    HouseholdMembership,
    ResidencyRecord,
    normalise_name,
)

GIVEN = ["Aline", "Eric", "Jeanne", "Patrick", "Claudine", "Jean", "Diane", "Emmanuel", "Grace", "Olivier",
         "Divine", "Innocent", "Sandrine", "Fabrice", "Josiane", "Yves", "Chantal", "Theogene", "Alice", "David"]
FAMILY = ["Synthetica", "Testera", "Demoyo", "Samplewa", "Mockera", "Fictiva"]


class Command(BaseCommand):
    help = "Create N synthetic households (2-6 members each) spread across existing villages."

    def add_arguments(self, parser):
        parser.add_argument("households", type=int)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--i-understand-this-is-synthetic", action="store_true", dest="confirm")

    def handle(self, households, seed, confirm, **options):
        if not confirm:
            raise CommandError("Pass --i-understand-this-is-synthetic to confirm this database is for development.")
        villages = list(Village.objects.filter(valid_to__isnull=True))
        if not villages:
            raise CommandError("No villages. Run seed_geography --demo first.")
        rng = random.Random(seed)
        today = date.today()
        created = 0
        with transaction.atomic():
            for _ in range(households):
                village = rng.choice(villages)
                family = rng.choice(FAMILY)
                size = rng.randint(2, 6)
                members = []
                for i in range(size):
                    age = rng.randint(30, 70) if i == 0 else rng.randint(0, 60)
                    c = Citizen(given_name=rng.choice(GIVEN), family_name=family, village=village,
                                sex=rng.choice(["female", "male"]),
                                date_of_birth=today - timedelta(days=age * 365 + rng.randint(0, 364)))
                    c.search_name = normalise_name(c.given_name, c.other_names, c.family_name)
                    members.append(c)
                Citizen.objects.bulk_create(members)
                ResidencyRecord.objects.bulk_create(
                    ResidencyRecord(citizen=c, village=village, reason="Synthetic seed") for c in members)
                hh = Household.objects.create(village=village)
                HouseholdMembership.objects.bulk_create(
                    HouseholdMembership(household=hh, citizen=c,
                                        relationship="head" if i == 0 else rng.choice(["spouse", "child", "child",
                                                                                      "parent", "other_relative"]))
                    for i, c in enumerate(members))
                created += size
        self.stdout.write(self.style.SUCCESS(f"Created {households} synthetic households, {created} residents."))
