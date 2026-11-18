"""
Sending notifications and publishing announcements.

Delivery is synchronous for now. When volumes require it, ``_deliver`` moves
to a Celery task (Phase 13); callers do not change.
"""
from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from apps.access import policy
from apps.access.models import RoleAssignment
from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.geography.area import area_paths, village_paths
from apps.geography.models import AdministrativeLevel

from .models import Announcement, Channel, Notification


def _backend(channel):
    path = {Channel.SMS: settings.NOTIFICATION_SMS_BACKEND, Channel.EMAIL: settings.NOTIFICATION_EMAIL_BACKEND}
    return import_string(path[channel])()


def _deliver(n: Notification) -> Notification:
    if n.channel == Channel.IN_APP:
        n.status, n.sent_at = Notification.Status.SENT, timezone.now()
    else:
        result = _backend(n.channel).send(n.destination, n.title, n.body)
        n.status, n.error = result.status, result.error
        n.sent_at = timezone.now() if result.status in ("sent", "simulated") else None
    n.save(update_fields=["status", "error", "sent_at"])
    return n


def notify_user(user, title: str, body: str, *, related=None) -> Notification:
    n = Notification.objects.create(
        recipient=user, channel=Channel.IN_APP, title=title, body=body,
        related_type=related._meta.label_lower if related is not None else "",
        related_id=str(getattr(related, "public_id", "")) if related is not None else "",
    )
    return _deliver(n)


def notify_citizen(citizen, title: str, body: str, *, related=None, sms: bool = True) -> list[Notification]:
    """In-app if the citizen has an account; SMS to their primary phone if one is recorded."""
    sent = []
    if citizen.user_id:
        sent.append(notify_user(citizen.user, title, body, related=related))
    if sms:
        phone = citizen.contacts.filter(kind="phone").order_by("-is_primary").first()
        if phone:
            n = Notification.objects.create(
                recipient=citizen.user, destination=phone.value, channel=Channel.SMS, title=title,
                body=body[:300], related_type=related._meta.label_lower if related is not None else "",
                related_id=str(getattr(related, "public_id", "")) if related is not None else "",
            )
            sent.append(_deliver(n))
    return sent


def staff_covering(unit, capability: str):
    """Active staff whose assignments with ``capability`` cover ``unit`` (for alerts)."""
    lineage = unit.lineage()
    ids = set()
    qs = RoleAssignment.objects.active().filter(role__capabilities__code=capability).select_related("role")
    for a in qs:
        if a.level == AdministrativeLevel.NATIONAL or lineage.get(a.level) == a.scope_unit_id:
            ids.add(a.user_id)
    return get_user_model().objects.filter(pk__in=ids, is_active=True)


def publish_announcement(*, actor, unit, title: str, body: str, priority: str = "normal",
                         audience_staff: bool = True, audience_citizens: bool = True) -> Announcement:
    capability = ("notifications.announce_emergency" if priority == Announcement.Priority.EMERGENCY
                  else "notifications.announce")
    if not policy.has_capability(actor, capability, unit):
        record("notifications.announce", actor=actor, outcome=AuditLog.Outcome.DENIED,
               details={"unit": getattr(unit, "code", "national"), "priority": priority})
        raise PermissionDenied("You may not publish this announcement in this area.")
    from apps.registry.models import Citizen

    with transaction.atomic():
        a = Announcement(title=title, body=body, priority=priority, published_by=actor,
                         audience_staff=audience_staff, audience_citizens=audience_citizens)
        a.set_area(unit)
        a.save()
        recipients = set()
        if audience_staff:
            assignments = RoleAssignment.objects.active()
            if unit is not None:
                assignments = assignments.filter(_descendant_or_self_q(unit))
            recipients |= set(assignments.values_list("user_id", flat=True))
        if audience_citizens:
            citizens = Citizen.objects.filter(status="active", user__isnull=False)
            if unit is not None:
                citizens = citizens.filter(_village_within_q(unit))
            recipients |= set(citizens.values_list("user_id", flat=True))
        prefix = "EMERGENCY: " if priority == Announcement.Priority.EMERGENCY else ""
        Notification.objects.bulk_create(
            Notification(recipient_id=uid, channel=Channel.IN_APP, title=prefix + title, body=body,
                         related_type="notifications.announcement", related_id=str(a.public_id),
                         status=Notification.Status.SENT, sent_at=timezone.now())
            for uid in recipients
        )
        a.recipients_count = len(recipients)
        a.save(update_fields=["recipients_count"])
        record("notifications.announce", actor=actor, target=a,
               details={"area": a.area_label, "priority": priority, "recipients": len(recipients)})
    return a


def _descendant_or_self_q(unit):
    from django.db.models import Q

    q = Q(pk__in=[])
    for lookup in area_paths()[unit.level]:
        q |= Q(**{lookup: unit.pk})
    return q


def _village_within_q(unit):
    from django.db.models import Q

    return Q(**{village_paths("village")[unit.level]: unit.pk})
