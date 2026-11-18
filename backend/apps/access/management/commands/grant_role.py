"""
Grant a role from the command line.

Intended for bootstrapping (the first national administrator) and emergency
administration by someone with server access. The grant is audited with no
actor and ``via=management_command``. Day-to-day grants go through the API
(Phase 5) so the assigner's own scope is checked.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.access.models import Role
from apps.access.services import assign_role
from apps.geography.models import UNIT_MODELS, AdministrativeLevel


class Command(BaseCommand):
    help = "Grant ROLE to USERNAME, optionally in the unit with code UNIT_CODE."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("role")
        parser.add_argument("--unit", dest="unit_code", help="Code of the unit (omit for national roles).")
        parser.add_argument("--reference", default="", help="Appointment letter or decision reference.")

    def handle(self, username, role, unit_code=None, reference="", **options):
        User = get_user_model()
        try:
            user = User.objects.get(username=username)
            role_obj = Role.objects.get(code=role)
        except (User.DoesNotExist, Role.DoesNotExist) as exc:
            raise CommandError(str(exc)) from exc

        unit = None
        if role_obj.level != AdministrativeLevel.NATIONAL:
            if not unit_code:
                raise CommandError(f"Role '{role}' is a {role_obj.level} role; pass --unit CODE.")
            try:
                unit = UNIT_MODELS[role_obj.level].objects.get(code=unit_code)
            except UNIT_MODELS[role_obj.level].DoesNotExist as exc:
                raise CommandError(f"No {role_obj.level} with code {unit_code}.") from exc

        assignment = assign_role(
            assigned_by=None, user=user, role=role_obj, unit=unit,
            reference=reference or "granted via management command",
        )
        self.stdout.write(self.style.SUCCESS(f"Granted: {assignment}"))
