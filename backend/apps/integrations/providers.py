"""
Integration framework (Phase 11).

Imboni does NOT invent government APIs. Each external system is a named slot
in ``KNOWN_SYSTEMS``. A slot is empty (``not_configured``) until an approved
provider class is written against the institution's real, documented API and
registered in settings ``IMBONI_INTEGRATIONS`` under a data-sharing agreement.

Callers always get an ``IntegrationResult``; failures and missing
integrations come back as ``unavailable`` / ``not_configured`` and must be
treated as UNKNOWN by the calling module, never as a negative answer.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

from django.conf import settings
from django.utils.module_loading import import_string

from .models import IntegrationLog

KNOWN_SYSTEMS = {
    "mutuelle": "Health insurance (Mutuelle de Santé) coverage verification. Institution: RSSB.",
    "civil_documents": "Civil document service requests and referrals. Platform: IremboGov.",
    "identity": "National identity verification. Institution: NIDA.",
    "education": "Student enrolment verification. Institution: Ministry of Education / schools.",
    "land": "Land parcel information and referrals. Institution: competent land administration.",
    "social_protection": "Social protection programme data. Platform: IMIBEREHO / LODA.",
    "sms": "SMS delivery gateway (approved provider).",
    "payments": "Payment verification (approved payment provider).",
}


@dataclass
class IntegrationResult:
    status: str  # success | failure | unavailable | not_configured
    data: dict = field(default_factory=dict)
    external_reference: str = ""
    error: str = ""
    log: IntegrationLog | None = None

    @property
    def ok(self) -> bool:
        return self.status == IntegrationLog.Status.SUCCESS


class IntegrationProvider:
    """Base class for an APPROVED provider. Subclasses implement ``perform``."""

    system = ""

    def perform(self, operation: str, payload: dict) -> IntegrationResult:  # pragma: no cover - interface
        raise NotImplementedError


def _subject_hash(subject: str) -> str:
    if not subject:
        return ""
    return hashlib.sha256((settings.SECRET_KEY + "|" + subject).encode()).hexdigest()


def get_provider(system: str) -> IntegrationProvider | None:
    path = getattr(settings, "IMBONI_INTEGRATIONS", {}).get(system)
    return import_string(path)() if path else None


def is_configured(system: str) -> bool:
    return bool(getattr(settings, "IMBONI_INTEGRATIONS", {}).get(system))


def call(system: str, operation: str, payload: dict, *, subject: str = "", actor=None) -> IntegrationResult:
    if system not in KNOWN_SYSTEMS:
        raise ValueError(f"Unknown integration system: {system}")
    provider = get_provider(system)
    started = time.monotonic()
    if provider is None:
        result = IntegrationResult(IntegrationLog.Status.NOT_CONFIGURED,
                                   error="No approved integration is configured for this system.")
    else:
        try:
            result = provider.perform(operation, payload)
        except Exception as exc:  # noqa: BLE001 - any provider failure means "unavailable"
            result = IntegrationResult(IntegrationLog.Status.UNAVAILABLE, error=type(exc).__name__)
    result.log = IntegrationLog.objects.create(
        system=system, operation=operation, status=result.status, subject_hash=_subject_hash(subject),
        external_reference=result.external_reference[:120], error=result.error[:255],
        duration_ms=int((time.monotonic() - started) * 1000), initiated_by=actor,
    )
    return result
