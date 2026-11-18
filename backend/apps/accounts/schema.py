"""OpenAPI description of Imboni's session authentication (for the API docs)."""
from drf_spectacular.extensions import OpenApiAuthenticationExtension


class MfaAwareSessionScheme(OpenApiAuthenticationExtension):
    target_class = "apps.accounts.authentication.MfaAwareSessionAuthentication"
    name = "sessionCookie"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": "sessionid",
            "description": "Session cookie from POST /api/v1/auth/login/ (+ /auth/mfa/verify/ for privileged "
                           "roles). Unsafe methods also need the X-CSRFToken header.",
        }
