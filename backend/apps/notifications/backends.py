"""
Delivery backends for SMS and email.

No SMS gateway is integrated: one requires an approved provider agreement
(Phase 11). The default backends only LOG the message and mark it
``simulated`` so nobody mistakes it for a delivered message.
"""
import logging

from django.core.mail import send_mail

logger = logging.getLogger("imboni.notifications")


class DeliveryResult:
    def __init__(self, status: str, error: str = ""):
        self.status = status
        self.error = error


class SimulatedSmsBackend:
    def send(self, destination: str, title: str, body: str) -> DeliveryResult:
        logger.info("SIMULATED SMS to %s: %s", destination[:6] + "****", title)
        return DeliveryResult("simulated")


class DjangoEmailBackend:
    """Uses Django's EMAIL_BACKEND (console in development)."""

    def send(self, destination: str, title: str, body: str) -> DeliveryResult:
        from django.conf import settings

        try:
            send_mail(title, body, settings.DEFAULT_FROM_EMAIL, [destination], fail_silently=False)
        except Exception as exc:  # noqa: BLE001 - delivery failure is recorded, never raised
            return DeliveryResult("failed", str(exc)[:255])
        simulated = settings.EMAIL_BACKEND.endswith(("console.EmailBackend", "locmem.EmailBackend"))
        return DeliveryResult("simulated" if simulated else "sent")
