from django.urls import URLPattern, URLResolver, path

from apps.dashboard.views import DashboardSummaryView, MovementsChartView, TopProductsView

app_name = "dashboard"

urlpatterns: list[URLPattern | URLResolver] = [
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="summary"),
    path("dashboard/movements-chart/", MovementsChartView.as_view(), name="movements-chart"),
    path("dashboard/top-products/", TopProductsView.as_view(), name="top-products"),
]
