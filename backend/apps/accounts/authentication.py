import hashlib
import secrets
from datetime import timedelta

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, SessionAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from . import mfa

TOKEN_PREFIX = "imb_"
TOKEN_LIFETIME = timedelta(days=30)


class MfaAwareSessionAuthentication(SessionAuthentication):
    """
    Session authentication that records on the user object whether this
    session passed multi-factor verification. The access policy reads
    ``user.mfa_verified``; it defaults to False wherever it is not set.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            user, auth = result
            user.mfa_verified = mfa.session_is_verified(request._request.session)
        return result


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_token(user, name: str, *, mfa_verified: bool):
    from .models import DeviceToken

    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    token = DeviceToken.objects.create(user=user, name=name[:100], token_hash=hash_token(raw),
                                       mfa_verified=mfa_verified, expires_at=timezone.now() + TOKEN_LIFETIME)
    return raw, token


class DeviceTokenAuthentication(BaseAuthentication):
    """``Authorization: Bearer imb_...`` for the mobile app. No CSRF needed (no ambient credentials)."""

    keyword = b"bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword:
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Invalid authorization header.")
        from .models import DeviceToken

        raw = parts[1].decode("ascii", errors="ignore")
        token = DeviceToken.objects.select_related("user").filter(token_hash=hash_token(raw)).first()
        now = timezone.now()
        if token is None or token.revoked_at is not None or token.expires_at <= now or not token.user.is_active:
            raise AuthenticationFailed("Invalid or expired token.")
        if token.last_used_at is None or now - token.last_used_at > timedelta(minutes=5):
            token.last_used_at = now
            token.save(update_fields=["last_used_at"])
        user = token.user
        user.mfa_verified = token.mfa_verified
        return user, token

    def authenticate_header(self, request):
        return 'Bearer realm="imboni"'
