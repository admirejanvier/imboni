"""DRF permission classes that delegate to the Imboni access policy."""
from rest_framework.permissions import BasePermission

from . import policy


class HoldsCapability(BasePermission):
    """
    Allows the request if the user holds ``view.required_capability`` anywhere.

    Views must still narrow their querysets with ``policy.scope_filter`` (or
    check ``policy.has_capability`` per object) for area-scoped data.
    """

    message = "You do not have permission to perform this action."

    def has_permission(self, request, view):
        capability = getattr(view, "required_capability", None)
        if not capability:
            return False  # fail closed if a view forgot to declare one
        return policy.holds_capability(request.user, capability)
