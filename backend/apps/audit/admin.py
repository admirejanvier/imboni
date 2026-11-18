from django.contrib import admin

from .models import AuditLog, DataAccessLog


@admin.register(DataAccessLog)
class DataAccessLogAdmin(admin.ModelAdmin):
    list_display = ("occurred_at", "actor", "action", "purpose", "resource", "record_count")
    list_filter = ("action", "purpose", "resource")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("occurred_at", "actor_label", "action", "outcome", "target_type", "target_id", "ip_address")
    list_filter = ("outcome", "action")
    search_fields = ("actor_label", "action", "target_id")
    date_hierarchy = "occurred_at"

    # Read-only in the admin: no adding, editing or deleting audit history.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
