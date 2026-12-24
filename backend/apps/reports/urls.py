from django.urls import URLPattern, path

from apps.reports.views import (
    MovementsReportView,
    ProductPerformanceReportView,
    StockStateReportView,
)

app_name = "reports"

urlpatterns: list[URLPattern] = [
    path("reports/stock-state/", StockStateReportView.as_view(), name="stock-state"),
    path(
        "reports/product-performance/",
        ProductPerformanceReportView.as_view(),
        name="product-performance",
    ),
    path("reports/movements/", MovementsReportView.as_view(), name="movements"),
]
