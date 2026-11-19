"""
Create SYNTHETIC demo accounts for trying the frontend locally.

Refuses to run unless DEBUG is on and the confirmation flag is given.
Passwords are random and printed once. Privileged roles (sector and above)
still require the user to set up an authenticator app at first sign-in.
"""
import secrets
import string

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.access.models import Role, RoleAssignment
from apps.geography.models import Cell, District, Sector, Village
from apps.portal.models import AccountLinkRequest
from apps.registry.models import Citizen
from apps.registry.services import register_citizen

DEMO = [
    ("demo_village", "village_leader", Village, "101090205"),
    ("demo_cell", "cell_executive", Cell, "1010902"),
    ("demo_sector", "sector_executive", Sector, "10109"),
    ("demo_district", "district_administrator", District, "101"),
]


def _password():
    alphabet = string.ascii_letters + string.digits
    return "Demo-" + "".join(secrets.choice(alphabet) for _ in range(12))


class Command(BaseCommand):
    help = "Create synthetic demo staff (village/cell/sector/district) and a linked demo resident. Dev only."

    def add_arguments(self, parser):
        parser.add_argument("--i-understand-this-is-synthetic", action="store_true", dest="confirm")

    @transaction.atomic
    def handle(self, *args, confirm, **options):
        if not settings.DEBUG or not confirm:
            raise CommandError("Development only: requires DEBUG=True and --i-understand-this-is-synthetic.")
        User = get_user_model()
        rows = []
        for username, role_code, model, code in DEMO:
            unit = model.objects.filter(code=code).first()
            if unit is None:
                raise CommandError(f"Unit {code} missing: import the official geography first.")
            pw = _password()
            user, _ = User.objects.get_or_create(username=username, defaults={"account_type": "staff",
                                                                              "display_name": f"Demo {role_code.replace('_', ' ')}"})
            user.set_password(pw)
            user.is_active = True
            user.save()
            if not RoleAssignment.objects.active().filter(user=user, role__code=role_code).exists():
                a = RoleAssignment(user=user, role=Role.objects.get(code=role_code), reference="demo account")
                a.set_scope(unit)
                a.full_clean()
                a.save()
            rows.append((username, pw, role_code, unit.name))

        village = Village.objects.get(code="101090205")
        nid = "1199580000000001"
        citizen = Citizen.objects.filter(identifiers__normalised_value=nid).first()
        if citizen is None:
            citizen, _ = register_citizen(actor=None, village=village, given_name="Demo", family_name="Resident",
                                          sex="female", date_of_birth="1995-01-01",
                                          identifiers=[{"id_type": "national_id", "value": nid}],
                                          contacts=[{"kind": "phone", "value": "0788000777"}])
        pw = _password()
        resident, _ = User.objects.get_or_create(username="demo_resident", defaults={"account_type": "citizen",
                                                                                     "display_name": "Demo Resident"})
        resident.set_password(pw)
        resident.save()
        if citizen.user_id is None:
            citizen.user = resident
            citizen.save(update_fields=["user"])
            AccountLinkRequest.objects.get_or_create(
                user=resident, status="approved",
                defaults={"claimed_national_id": nid, "claimed_given_name": "Demo", "claimed_family_name": "Resident",
                          "claimed_date_of_birth": "1995-01-01", "village": village, "citizen": citizen,
                          "review_note": "demo account"})
        rows.append(("demo_resident", pw, "citizen (linked)", village.name))

        self.stdout.write(self.style.WARNING("SYNTHETIC DEMO ACCOUNTS (passwords shown once):"))
        for username, pw, role, area in rows:
            self.stdout.write(f"  {username:15s} {pw:20s} {role:24s} {area}")
        self.stdout.write("Sector and district roles ask you to set up an authenticator app at first sign-in.")
