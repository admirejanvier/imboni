"""
Remove a user's authenticator and recovery codes, e.g. after a lost phone.

Requires server access, demands a reason, and is audited. The user must enrol
again at next sign-in; until then their MFA-protected roles grant nothing.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.accounts import mfa
from apps.audit.services import record


class Command(BaseCommand):
    help = "Reset multi-factor authentication for USERNAME."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--reason", required=True, help="Why the reset is needed (kept in the audit log).")

    def handle(self, username, reason, **options):
        User = get_user_model()
        user = User.objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"No user named {username}.")
        if not reason.strip():
            raise CommandError("A reason is required.")
        mfa.reset(user)
        record("auth.mfa.reset", target=user, details={"reason": reason, "via": "management_command"})
        self.stdout.write(self.style.SUCCESS(f"MFA reset for {username}. They must enrol again."))
