from django.contrib import admin

from .models import Capability, Role, RoleAssignment


@admin.register(Capability)
class CapabilityAdmin(admin.ModelAdmin):
    list_display = ("code", "description", "sensitivity")


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "level", "requires_mfa", "is_active")
    filter_horizontal = ("capabilities",)


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(admin.ModelAdmin):
    """
    Read-only view. Assignments must be granted through
    ``apps.access.services.assign_role`` so scope checks and auditing run.
    """

    list_display = ("user", "role", "level", "scope_unit", "valid_from", "valid_until", "revoked_at")
    list_filter = ("level", "role")
    search_fields = ("user__username",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
