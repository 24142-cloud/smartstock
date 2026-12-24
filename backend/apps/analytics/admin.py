"""Django admin of the analytics: read-only, results are written by the runs only."""

from django.contrib import admin

from apps.analytics.models import AnalyticsRun, ProductClassification
from apps.catalog.admin import ReadOnlyAdmin


@admin.register(AnalyticsRun)
class AnalyticsRunAdmin(ReadOnlyAdmin):
    list_display = ("id", "module", "status", "parent", "triggered_by", "created_at", "finished_at")
    list_filter = ("module", "status")
    list_select_related = ("triggered_by",)
    date_hierarchy = "created_at"


@admin.register(ProductClassification)
class ProductClassificationAdmin(ReadOnlyAdmin):
    list_display = (
        "product",
        "run",
        "abc_class",
        "xyz_class",
        "demand_profile",
        "consumption_value",
    )
    list_filter = ("abc_class", "xyz_class", "demand_profile")
    search_fields = ("product__name", "product__reference")
    list_select_related = ("product", "run")
