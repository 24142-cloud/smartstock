"""Django admin of the catalog: read-only.

Writes go through the API, whose services enforce the business rules and write the
audit log; ``Product.quantity`` changes only through stock movements.
"""

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from apps.catalog.models import Category, Product, Supplier


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(Category)
class CategoryAdmin(ReadOnlyAdmin):
    list_display = ("name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(Supplier)
class SupplierAdmin(ReadOnlyAdmin):
    list_display = ("name", "contact_person", "phone", "lead_time_days", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "contact_person", "email")


@admin.register(Product)
class ProductAdmin(ReadOnlyAdmin):
    list_display = ("reference", "name", "category", "supplier", "quantity", "is_active")
    list_filter = ("is_active", "category")
    list_select_related = ("category", "supplier")
    search_fields = ("reference", "name")
