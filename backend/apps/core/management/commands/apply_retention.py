"""
Apply retention policies. Dry run by default.

Only policies marked final (``is_draft=False``) are applied, unless
``--allow-draft`` is passed in a development database. Implemented actions:
* ``delete`` for notifications and integration logs (operational records).
Other resources/actions are reported for manual review: archiving the audit
trail or anonymising registry records needs a legally approved procedure.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.audit.services import record
from apps.core.models import RetentionPolicy
from apps.integrations.models import IntegrationLog
from apps.notifications.models import Notification

DELETABLE = {
    "notifications.notification": (Notification, "created_at"),
    "integrations.integrationlog": (IntegrationLog, "occurred_at"),
}


class Command(BaseCommand):
    help = "Apply retention policies (dry run unless --commit)."

    def add_arguments(self, parser):
        parser.add_argument("--commit", action="store_true")
        parser.add_argument("--allow-draft", action="store_true", help="Development only.")

    def handle(self, *args, commit, allow_draft, **options):
        now = timezone.now()
        for policy in RetentionPolicy.objects.all():
            if policy.is_draft and not allow_draft:
                self.stdout.write(f"SKIP {policy.resource}: draft policy (not legally confirmed)")
                continue
            if policy.retention_days is None:
                self.stdout.write(f"KEEP {policy.resource}: no retention limit")
                continue
            if policy.action_after != "delete" or policy.resource not in DELETABLE:
                self.stdout.write(f"REVIEW {policy.resource}: '{policy.action_after}' needs an approved procedure")
                continue
            model, field = DELETABLE[policy.resource]
            qs = model.objects.filter(**{f"{field}__lt": now - timedelta(days=policy.retention_days)})
            count = qs.count()
            if commit:
                qs.delete()
                record("retention.apply", details={"resource": policy.resource, "deleted": count,
                                                   "retention_days": policy.retention_days})
            self.stdout.write(f"{'DELETED' if commit else 'WOULD DELETE'} {count} from {policy.resource}")
