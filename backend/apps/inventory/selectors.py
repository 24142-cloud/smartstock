"""Read queries of the inventory: movement and alert lists without N+1, the end-of-day
stock history and the header notification summary."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from django.db.models import Count, Q, QuerySet, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Product
from apps.inventory.models import Alert, AlertType, StockMovement
from apps.inventory.serializers import ALERT_SEVERITY
from apps.inventory.services import DELTA

#: Items listed in the bell's popover (the counts cover every open alert).
NOTIFICATION_ITEMS = 20


def movement_list() -> QuerySet[StockMovement]:
    """Movements with their product, supplier and author in one query."""
    return StockMovement.objects.select_related("product", "supplier", "created_by")


def alert_list() -> QuerySet[Alert]:
    """Alerts with their product and the user who closed them."""
    return Alert.objects.select_related("product", "resolved_by")


def stock_history(product: Product, days: int) -> dict[str, Any]:
    """End-of-day stock for the last ``days`` days (local time), oldest first.

    Rebuilt backwards from the current quantity with the signed delta of each day's
    movements, so a backdated movement lands on the day it happened (its
    ``quantity_after`` is the stock at the time it was entered). Days before the
    product existed are left out.
    """
    today = timezone.localdate()
    start = max(today - timedelta(days=days - 1), timezone.localtime(product.created_at).date())
    nets: dict[date, int] = {
        row["day"]: row["net"]
        for row in product.movements.annotate(  # pyright: ignore[reportAttributeAccessIssue]
            day=TruncDate("occurred_at", tzinfo=timezone.get_current_timezone())
        )
        .filter(day__gte=start)
        .values("day")
        .annotate(net=Sum(DELTA))
        .values("day", "net")
    }
    # Movements dated after today (clock tolerance) are not part of any shown day.
    level = product.quantity - sum(net for day, net in nets.items() if day > today)
    points: list[dict[str, Any]] = []
    day = today
    while day >= start:
        points.append({"date": day, "quantity": level})
        level -= nets.get(day, 0)
        day -= timedelta(days=1)
    points.reverse()
    return {
        "product_id": product.pk,
        "min_threshold": product.min_threshold,
        "reorder_point": None,
        "points": points,
    }


def _units(count: int) -> str:
    return f"{count} unité" if count == 1 else f"{count} unités"


def _notification_message(alert: Alert) -> str:
    product = alert.product
    if alert.type == AlertType.OUT_OF_STOCK:
        return f"{product.name} : plus aucune unité en stock."
    if alert.type == AlertType.LOW_STOCK:
        return f"{product.name} : {_units(product.quantity)} (seuil {product.min_threshold})."
    return f"{product.name} : {alert.message}"


def notification_summary() -> dict[str, Any]:
    """Counts of open alerts and the most recent ones for the header bell.

    ``new_high_risk_anomalies_count`` and anomaly items arrive with anomaly detection
    (Phase 7).
    """
    open_alerts = Alert.objects.filter(resolved_at__isnull=True)
    counts = open_alerts.aggregate(
        total=Count("id"),
        out=Count("id", filter=Q(type=AlertType.OUT_OF_STOCK)),
        low=Count("id", filter=Q(type=AlertType.LOW_STOCK)),
    )
    recent = open_alerts.select_related("product").order_by("-created_at", "-id")[
        :NOTIFICATION_ITEMS
    ]
    return {
        "open_alerts_count": counts["total"],
        "out_of_stock_count": counts["out"],
        "low_stock_count": counts["low"],
        "new_high_risk_anomalies_count": 0,
        "items": [
            {
                "kind": "ALERT",
                "id": alert.pk,
                "severity": ALERT_SEVERITY[alert.type],  # pyright: ignore[reportArgumentType]
                "title": alert.get_type_display(),  # pyright: ignore[reportAttributeAccessIssue]
                "message": _notification_message(alert),
                "created_at": alert.created_at,
                "link": f"/produits/{alert.product_id}",  # pyright: ignore[reportAttributeAccessIssue]
            }
            for alert in recent
        ],
    }


def movement_authors() -> QuerySet[User]:
    """Users who recorded at least one movement, by name (the « Saisi par » filter)."""
    return (
        User.objects.filter(stock_movements__isnull=False)
        .distinct()
        .order_by("first_name", "last_name", "id")
    )
