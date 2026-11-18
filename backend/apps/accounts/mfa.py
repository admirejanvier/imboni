"""
Multi-factor authentication: TOTP authenticator apps plus recovery codes.

Session flow (see ADR 0005):
1. Password accepted, user has a confirmed device -> NOT logged in yet. The
   session holds a short-lived "pending" marker.
2. Correct code -> Django login(); the session is marked MFA-verified.
A session without the MFA-verified mark gets no access from roles that have
``requires_mfa`` (enforced in apps.access.policy).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import MfaDevice, MfaRecoveryCode, User

SESSION_VERIFIED = "imboni_mfa_verified_at"
SESSION_PENDING_USER = "imboni_mfa_pending_user"
SESSION_PENDING_SINCE = "imboni_mfa_pending_since"
SESSION_PENDING_ATTEMPTS = "imboni_mfa_pending_attempts"

TOTP_INTERVAL = 30
RECOVERY_CODE_COUNT = 10


def _fernet() -> Fernet:
    return Fernet(settings.MFA_ENCRYPTION_KEY.encode())


def _encrypt(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def _decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:  # wrong key or tampered value
        raise RuntimeError("MFA secret could not be decrypted; check MFA_ENCRYPTION_KEY.") from exc


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.strip().upper().replace("-", "").encode()).hexdigest()


# --- enrolment -------------------------------------------------------------------
def start_enrolment(user: User) -> tuple[MfaDevice, str, str]:
    """Create (or replace) an unconfirmed device. Returns (device, secret, otpauth URI)."""
    if user.has_confirmed_mfa:
        raise ValueError("An authenticator is already enrolled.")
    secret = pyotp.random_base32()
    MfaDevice.objects.filter(user=user, confirmed_at__isnull=True).delete()
    device = MfaDevice.objects.create(user=user, encrypted_secret=_encrypt(secret))
    uri = pyotp.TOTP(secret, interval=TOTP_INTERVAL).provisioning_uri(
        name=user.get_username(), issuer_name=settings.MFA_ISSUER
    )
    return device, secret, uri


@transaction.atomic
def confirm_enrolment(user: User, code: str) -> list[str] | None:
    """Confirm the pending device with a first code. Returns fresh recovery codes, or None if the code is wrong."""
    device = MfaDevice.objects.select_for_update().filter(user=user, confirmed_at__isnull=True).first()
    if device is None or not _accept_totp(device, code):
        return None
    device.confirmed_at = timezone.now()
    device.save(update_fields=["confirmed_at", "last_used_counter"])
    return regenerate_recovery_codes(user)


def regenerate_recovery_codes(user: User) -> list[str]:
    MfaRecoveryCode.objects.filter(user=user).delete()
    codes = [f"{secrets.token_hex(4).upper()}-{secrets.token_hex(4).upper()}" for _ in range(RECOVERY_CODE_COUNT)]
    MfaRecoveryCode.objects.bulk_create(MfaRecoveryCode(user=user, code_hash=_hash_code(c)) for c in codes)
    return codes


# --- verification ----------------------------------------------------------------
def _accept_totp(device: MfaDevice, code: str, now: float | None = None) -> bool:
    """Accept a code for the current, previous or next time-step, never one already used."""
    code = (code or "").strip().replace(" ", "")
    if not (code.isdigit() and len(code) == 6):
        return False
    totp = pyotp.TOTP(_decrypt(device.encrypted_secret), interval=TOTP_INTERVAL)
    current = int((now if now is not None else time.time()) // TOTP_INTERVAL)
    for counter in (current - 1, current, current + 1):
        if counter <= device.last_used_counter:
            continue
        if hmac.compare_digest(totp.at(counter * TOTP_INTERVAL), code):
            device.last_used_counter = counter
            return True
    return False


@transaction.atomic
def verify_code(user: User, code: str) -> str | None:
    """
    Verify a TOTP or recovery code for a user with a confirmed device.
    Returns "totp", "recovery_code" or None.
    """
    device = MfaDevice.objects.select_for_update().filter(user=user, confirmed_at__isnull=False).first()
    if device is None:
        return None
    if _accept_totp(device, code):
        device.save(update_fields=["last_used_counter"])
        return "totp"
    updated = MfaRecoveryCode.objects.filter(
        user=user, code_hash=_hash_code(code or ""), used_at__isnull=True
    ).update(used_at=timezone.now())
    return "recovery_code" if updated else None


def reset(user: User) -> None:
    """Remove a user's authenticator and recovery codes (administrative reset)."""
    MfaDevice.objects.filter(user=user).delete()
    MfaRecoveryCode.objects.filter(user=user).delete()


# --- session helpers ---------------------------------------------------------------
def mark_session_verified(session) -> None:
    session[SESSION_VERIFIED] = timezone.now().isoformat()


def session_is_verified(session) -> bool:
    return bool(session.get(SESSION_VERIFIED))


def set_pending(session, user: User) -> None:
    session[SESSION_PENDING_USER] = user.pk
    session[SESSION_PENDING_SINCE] = time.time()
    session[SESSION_PENDING_ATTEMPTS] = 0


def clear_pending(session) -> None:
    for key in (SESSION_PENDING_USER, SESSION_PENDING_SINCE, SESSION_PENDING_ATTEMPTS):
        session.pop(key, None)


def get_pending_user(session) -> User | None:
    user_id = session.get(SESSION_PENDING_USER)
    since = session.get(SESSION_PENDING_SINCE, 0)
    if user_id is None or time.time() - since > settings.MFA_PENDING_SECONDS:
        clear_pending(session)
        return None
    return User.objects.filter(pk=user_id, is_active=True).first()


def register_failed_attempt(session) -> bool:
    """Count a wrong code. Returns True if the pending login has now been discarded."""
    attempts = session.get(SESSION_PENDING_ATTEMPTS, 0) + 1
    if attempts >= settings.MFA_MAX_ATTEMPTS:
        clear_pending(session)
        return True
    session[SESSION_PENDING_ATTEMPTS] = attempts
    return False
