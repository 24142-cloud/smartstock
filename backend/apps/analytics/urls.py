from django.urls import URLPattern, URLResolver
from rest_framework.routers import SimpleRouter

from apps.analytics.views import (
    AnalyticsRunViewSet,
    AnomalyViewSet,
    ClassificationViewSet,
    ForecastViewSet,
    RecommendationViewSet,
)

app_name = "analytics"

router = SimpleRouter()
router.register("analytics/runs", AnalyticsRunViewSet, basename="run")
router.register("analytics/forecasts", ForecastViewSet, basename="forecast")
router.register("analytics/recommendations", RecommendationViewSet, basename="recommendation")
router.register("analytics/anomalies", AnomalyViewSet, basename="anomaly")
router.register("analytics/classifications", ClassificationViewSet, basename="classification")

urlpatterns: list[URLPattern | URLResolver] = [*router.urls]
