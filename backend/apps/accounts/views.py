"""
Session-based authentication for the web frontend, with multi-factor login.

Cookie sessions (HttpOnly, SameSite) plus CSRF protection keep credentials out
of JavaScript-readable storage. Token auth for the mobile app is Phase 9.
"""
from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import serializers as serializers_module
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.services import record

from . import mfa
from .serializers import CurrentUserSerializer, LoginSerializer, MfaCodeSerializer

INVALID_CODE = {"detail": "Invalid or expired code."}


def _complete_login(request, user, *, mfa_verified: bool):
    login(request, user)  # rotates the session key (prevents session fixation)
    if mfa_verified:
        mfa.mark_session_verified(request.session)
    user.mfa_verified = mfa_verified
    return Response(CurrentUserSerializer(user).data)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Sets the CSRF cookie so a browser client can make its first POST."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"detail": "CSRF cookie set."})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    """
    Step 1: username + password.

    * No authenticator enrolled -> logged in (privileged roles stay inactive
      until the user enrols; see ``mfa.action_needed`` in the response).
    * Authenticator enrolled -> NOT logged in yet; responds
      ``{"mfa_required": true}`` and the client posts the code to
      ``/auth/mfa/verify/``.
    """

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            # Same message whether the username exists or not.
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_400_BAD_REQUEST)

        if user.has_confirmed_mfa:
            if request.user.is_authenticated:
                logout(request)
            mfa.set_pending(request.session, user)
            record("auth.login.password_ok", actor=user, request=request, details={"next": "mfa"})
            return Response({"mfa_required": True})

        return _complete_login(request, user, mfa_verified=False)


@method_decorator(csrf_protect, name="dispatch")
class MfaVerifyView(APIView):
    """Step 2: a 6-digit authenticator code or a recovery code."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"

    def post(self, request):
        serializer = MfaCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = mfa.get_pending_user(request.session)
        if user is None:
            return Response({"detail": "No sign-in is waiting for a code. Start again."},
                            status=status.HTTP_400_BAD_REQUEST)

        method = mfa.verify_code(user, serializer.validated_data["code"])
        if method is None:
            discarded = mfa.register_failed_attempt(request.session)
            record("auth.mfa.verify", actor=user, outcome=AuditLog.Outcome.FAILURE, request=request,
                   details={"pending_discarded": discarded})
            return Response(INVALID_CODE, status=status.HTTP_400_BAD_REQUEST)

        mfa.clear_pending(request.session)
        response = _complete_login(request, user, mfa_verified=True)
        record("auth.mfa.verify", actor=user, request=request, details={"method": method})
        return response


class MfaSetupView(APIView):
    """Start enrolling an authenticator app. Returns the secret and an otpauth:// URI for a QR code."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            _, secret, uri = mfa.start_enrolment(request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        record("auth.mfa.enrol_started", actor=request.user, request=request)
        return Response({"secret": secret, "otpauth_uri": uri})


class MfaConfirmView(APIView):
    """Finish enrolment with a first code. Returns recovery codes ONCE."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"

    def post(self, request):
        serializer = MfaCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        codes = mfa.confirm_enrolment(request.user, serializer.validated_data["code"])
        if codes is None:
            record("auth.mfa.enrol_confirmed", actor=request.user, outcome=AuditLog.Outcome.FAILURE,
                   request=request)
            return Response(INVALID_CODE, status=status.HTTP_400_BAD_REQUEST)
        mfa.mark_session_verified(request.session)  # the user just proved possession
        record("auth.mfa.enrol_confirmed", actor=request.user, request=request)
        return Response({
            "recovery_codes": codes,
            "detail": "Store these recovery codes somewhere safe. They will not be shown again.",
        })


class TokenSerializer(LoginSerializer):
    device_name = serializers_module.CharField(max_length=100)
    code = serializers_module.CharField(max_length=32, required=False, allow_blank=True, default="")


class TokenIssueView(APIView):
    """
    Mobile sign-in: username + password (+ MFA code when enrolled) -> bearer token, shown once.
    Not cookie-based, so CSRF does not apply.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        from .authentication import TOKEN_LIFETIME, issue_token

        body = TokenSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        user = authenticate(request, username=d["username"], password=d["password"])
        if user is None:
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_400_BAD_REQUEST)
        verified = False
        if user.has_confirmed_mfa:
            if not d["code"]:
                return Response({"mfa_required": True, "detail": "Send the authenticator code in 'code'."},
                                status=status.HTTP_400_BAD_REQUEST)
            if mfa.verify_code(user, d["code"]) is None:
                record("auth.token", actor=user, outcome=AuditLog.Outcome.FAILURE, request=request,
                       details={"reason": "mfa"})
                return Response(INVALID_CODE, status=status.HTTP_400_BAD_REQUEST)
            verified = True
        raw, token = issue_token(user, d["device_name"], mfa_verified=verified)
        record("auth.token.issued", actor=user, request=request,
               details={"device": token.name, "mfa_verified": verified})
        return Response({"token": raw, "expires_at": token.expires_at, "mfa_verified": verified,
                         "lifetime_days": TOKEN_LIFETIME.days}, status=status.HTTP_201_CREATED)


class TokenRevokeView(APIView):
    """Revoke the token used for this request (sign out on the device)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        from django.utils import timezone

        from .models import DeviceToken

        if not isinstance(request.auth, DeviceToken):
            return Response({"detail": "This request was not made with a device token."},
                            status=status.HTTP_400_BAD_REQUEST)
        request.auth.revoked_at = timezone.now()
        request.auth.save(update_fields=["revoked_at"])
        record("auth.token.revoked", actor=request.user, request=request, details={"device": request.auth.name})
        return Response(status=status.HTTP_204_NO_CONTENT)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(CurrentUserSerializer(request.user).data)
