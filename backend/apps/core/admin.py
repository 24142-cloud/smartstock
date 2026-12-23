"""Django admin registrations of the core app (read-only audit log, settings)."""

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from apps.core.models import AuditLog, SystemSettings


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: the table is append-only (trigger ``auditlog_immutable``)."""

    list_display = ("created_at", "actor", "action", "target_repr", "ip")
    list_filter = ("action",)
    search_fields = ("target_repr",)
    list_select_related = ("actor",)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(SystemSettings)
class SystemSettingsAdmin(admin.ModelAdmin):
    """Read-only: settings change through ``settings/`` (validated and audited)."""

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False
