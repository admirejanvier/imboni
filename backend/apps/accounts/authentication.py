from rest_framework.authentication import SessionAuthentication

from . import mfa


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
