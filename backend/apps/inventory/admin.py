"""Django admin of the inventory: read-only.

Movements are immutable (trigger ``stockmovement_immutable``) and alerts are opened and
resolved by the stock services; every write goes through the API.
"""

from django.contrib import admin

from apps.catalog.admin import ReadOnlyAdmin
from apps.inventory.models import Alert, StockMovement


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
