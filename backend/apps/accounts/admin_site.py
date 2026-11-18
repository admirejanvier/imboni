"""
The Django admin console requires an MFA-verified session.

The console's own login form has no second factor, so signing in there is
disabled: staff sign in through the Imboni login (password + authenticator
code) and the verified session then opens the console. An account without an
enrolled authenticator cannot open the console at all.
"""
from django.contrib import admin

from . import mfa


def _has_permission(request):
    user = request.user
    return bool(user.is_active and user.is_staff and mfa.session_is_verified(request.session))


def install():
    admin.site.has_permission = _has_permission
    admin.site.site_header = "Imboni technical console"
    admin.site.site_title = "Imboni console"
    admin.site.index_title = "Technical administration (MFA-verified sessions only)"
