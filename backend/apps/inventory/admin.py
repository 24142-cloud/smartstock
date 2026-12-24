"""Django admin of the inventory: read-only.

Movements are immutable (trigger ``stockmovement_immutable``), order statuses follow
their lines, and alerts are opened and resolved by the stock services; every write goes
through the API.
"""

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from apps.catalog.admin import ReadOnlyAdmin
from apps.inventory.models import Alert, PurchaseOrder, PurchaseOrderLine, StockMovement


class PurchaseOrderLineInline(admin.TabularInline):
    model = PurchaseOrderLine
    fields = ("product", "quantity", "quantity_received", "unit_cost")
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(ReadOnlyAdmin):
    list_display = ("number", "supplier", "status", "ordered_at", "expected_at", "received_at")
    list_filter = ("status",)
    search_fields = ("number", "supplier__name")
    list_select_related = ("supplier",)
    date_hierarchy = "ordered_at"
    inlines = (PurchaseOrderLineInline,)


@admin.register(StockMovement)
class StockMovementAdmin(ReadOnlyAdmin):
    list_display = (
        "occurred_at",
        "product",
        "movement_type",
        "reason",
        "quantity",
        "quantity_after",
        "created_by",
    )
    list_filter = ("movement_type", "reason")
    search_fields = ("product__name", "product__reference", "comment")
    list_select_related = ("product", "created_by")
    date_hierarchy = "occurred_at"


@admin.register(Alert)
class AlertAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "product", "type", "message", "resolved_at", "resolved_by")
    list_filter = ("type", ("resolved_at", admin.EmptyFieldListFilter))
    search_fields = ("product__name", "product__reference")
    list_select_related = ("product", "resolved_by")
