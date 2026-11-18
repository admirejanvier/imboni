"""The single entry point for writing audit records."""
from __future__ import annotations

from typing import Any

from .models import AccessPurpose, AuditLog, DataAccessLog

PURPOSE_HEADER = "HTTP_X_IMBONI_PURPOSE"
MAX_LOGGED_IDS = 200


def require_purpose(request) -> str:
    """
    Read the declared access purpose from the ``X-Imboni-Purpose`` header.
    Raises a 400 error when it is missing or not a recognised purpose.
    """
    from rest_framework.exceptions import ValidationError

    purpose = request.META.get(PURPOSE_HEADER, "").strip()
    if purpose not in AccessPurpose.values:
        raise ValidationError({
            "purpose": "Send the X-Imboni-Purpose header with one of: " + ", ".join(AccessPurpose.values)
        })
    return purpose


def log_data_access(request, *, action: str, purpose: str, resource: str, records=(), query: str = "") -> None:
    ids = [str(getattr(r, "public_id", r)) for r in records]
    DataAccessLog.objects.create(
        actor=request.user, action=action, purpose=purpose, resource=resource,
        record_ids=ids[:MAX_LOGGED_IDS], record_count=len(ids), query=query[:255],
        ip_address=_client_ip(request),
    )


def _client_ip(request) -> str | None:
    # REMOTE_ADDR only. X-Forwarded-For must not be trusted until a known
    # reverse proxy is configured (Phase 13).
    return request.META.get("REMOTE_ADDR") if request is not None else None


def record(
    action: str,
    *,
    actor=None,
    actor_label: str = "",
    outcome: str = AuditLog.Outcome.SUCCESS,
    target=None,
    target_type: str = "",
    target_id: str = "",
    request=None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    if actor is not None and not getattr(actor, "is_authenticated", False):
        actor = None
    if target is not None:
        target_type = target_type or target._meta.label_lower
        target_id = target_id or str(getattr(target, "public_id", None) or target.pk)
    return AuditLog.objects.create(
        action=action,
        actor=actor,
        actor_label=actor_label or (actor.get_username() if actor is not None else ""),
        outcome=outcome,
        target_type=target_type,
        target_id=target_id,
        ip_address=_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:255] if request is not None else ""),
        details=details or {},
    )
