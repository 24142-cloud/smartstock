from django.urls import URLPattern, URLResolver, path
from rest_framework.routers import SimpleRouter

from apps.inventory.views import (
    AlertViewSet,
    MovementViewSet,
    NotificationSummaryView,
    PurchaseOrderViewSet,
)

app_name = "inventory"

router = SimpleRouter()
router.register("movements", MovementViewSet, basename="movement")
router.register("purchase-orders", PurchaseOrderViewSet, basename="purchase-order")
router.register("alerts", AlertViewSet, basename="alert")

urlpatterns: list[URLPattern | URLResolver] = [
    path("notifications/summary/", NotificationSummaryView.as_view(), name="notifications-summary"),
    *router.urls,
]
