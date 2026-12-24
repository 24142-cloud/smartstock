from django.urls import URLPattern, URLResolver, path
from rest_framework.routers import SimpleRouter

from apps.inventory.views import AlertViewSet, MovementViewSet, NotificationSummaryView

app_name = "inventory"

router = SimpleRouter()
router.register("movements", MovementViewSet, basename="movement")
router.register("alerts", AlertViewSet, basename="alert")

urlpatterns: list[URLPattern | URLResolver] = [
    path("notifications/summary/", NotificationSummaryView.as_view(), name="notifications-summary"),
    *router.urls,
]
