from django.urls import URLPattern, URLResolver
from rest_framework.routers import SimpleRouter

from apps.analytics.views import AnalyticsRunViewSet, ClassificationViewSet

app_name = "analytics"

router = SimpleRouter()
router.register("analytics/runs", AnalyticsRunViewSet, basename="run")
router.register("analytics/classifications", ClassificationViewSet, basename="classification")

urlpatterns: list[URLPattern | URLResolver] = [*router.urls]
