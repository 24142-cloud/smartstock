"""Read queries of the inventory: movement, order and alert lists without N+1, the
end-of-day stock history, supplier lead times and the header notification summary."""

from __future__ import annotations

import statistics
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import (
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Product, Supplier
from apps.inventory.models import (
    OPEN_ORDER_STATUSES,
    Alert,
    AlertType,
    MovementType,
    OrderStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    StockMovement,
)
from apps.inventory.serializers import ALERT_SEVERITY
from apps.inventory.services import DELTA

#: Items listed in the bell's popover (the counts cover every open alert).
NOTIFICATION_ITEMS = 20


def movement_list() -> QuerySet[StockMovement]:
    """Movements with their product, supplier, author and order line in one query."""
    return StockMovement.objects.select_related(
        "product", "supplier", "created_by", "purchase_order_line__order"
    )


def alert_list() -> QuerySet[Alert]:
    """Alerts with their product, the user who closed them and the product's open
    replenishment recommendation (``open_recommendation_id``)."""
    from apps.analytics.selectors import open_recommendation_id

    return Alert.objects.select_related("product", "resolved_by").annotate(
        open_recommendation_id=open_recommendation_id()
    )


def stock_inconsistencies() -> list[dict[str, Any]]:
    """Products whose stored quantity differs from the sum of their movements.

    Empty when the stock is consistent; read by the consistency check of
    ``seed_demo_data`` and by the ``STOCK_INCONSISTENCY`` anomaly rule.
    """
    movements = StockMovement.objects.filter(product=OuterRef("pk")).order_by().values("product")
    rows = (
        Product.objects.annotate(
            recomputed=Coalesce(Subquery(movements.annotate(total=Sum(DELTA)).values("total")), 0)
        )
        .exclude(quantity=F("recomputed"))
        .order_by("pk")
        .values("pk", "reference", "quantity", "recomputed")
    )
    return list(rows)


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
    from apps.analytics.selectors import latest_reorder_point

    return {
        "product_id": product.pk,
        "min_threshold": product.min_threshold,
        "reorder_point": latest_reorder_point(product.pk),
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
    """The header bell: counts of open alerts and new high-risk anomalies, and the 20 most
    recent of both. The badge counts what is still to handle — open alerts plus new
    high-risk anomalies — the same alerts the sidebar « Alertes » badge counts."""
    from apps.analytics.models import Anomaly, AnomalyStatus, RiskLevel

    open_alerts = Alert.objects.filter(resolved_at__isnull=True)
    counts = open_alerts.aggregate(
        total=Count("id"),
        out=Count("id", filter=Q(type=AlertType.OUT_OF_STOCK)),
        low=Count("id", filter=Q(type=AlertType.LOW_STOCK)),
    )
    anomalies = Anomaly.objects.filter(status=AnomalyStatus.NEW, risk_level=RiskLevel.HIGH)
    recent = open_alerts.select_related("product").order_by("-created_at", "-id")[
        :NOTIFICATION_ITEMS
    ]
    items: list[dict[str, Any]] = [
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
    ]
    items += [
        {
            "kind": "ANOMALY",
            "id": anomaly.pk,
            "severity": "danger",
            "title": "Anomalie à risque élevé",
            "message": f"{anomaly.product.name} : {anomaly.explanation}",
            "created_at": anomaly.detected_at,
            "link": f"/anomalies/{anomaly.pk}",
        }
        for anomaly in anomalies.select_related("product").order_by("-detected_at", "-id")[
            :NOTIFICATION_ITEMS
        ]
    ]
    items.sort(key=lambda item: (item["created_at"], item["id"]), reverse=True)
    return {
        "open_alerts_count": counts["total"],
        "out_of_stock_count": counts["out"],
        "low_stock_count": counts["low"],
        "new_high_risk_anomalies_count": anomalies.count(),
        "items": items[:NOTIFICATION_ITEMS],
    }


def movement_authors() -> QuerySet[User]:
    """Users who recorded at least one movement, by name (the « Saisi par » filter)."""
    return (
        User.objects.filter(stock_movements__isnull=False)
        .distinct()
        .order_by("first_name", "last_name", "id")
    )


# ─── Purchase orders ──────────────────────────────────────────────────

#: Orders received in full before the measured lead time replaces the declared one.
MIN_LEAD_TIME_SAMPLE = 3

LINE_VALUE = ExpressionWrapper(
    F("quantity") * F("unit_cost"), output_field=DecimalField(max_digits=14, decimal_places=2)
)


def _line_total(expression: Any, output: Any) -> Subquery:
    """A per-order total over its lines, as a subquery: joins added by filters or search
    on the lines cannot multiply it."""
    return Subquery(
        PurchaseOrderLine.objects.filter(order=OuterRef("pk"))
        .order_by()
        .values("order")
        .annotate(total=expression)
        .values("total"),
        output_field=output,
    )


def purchase_order_list() -> QuerySet[PurchaseOrder]:
    """Orders with their supplier, author and line totals (``lines_count``, ``total_qty``,
    ``received_qty``, ``total_cost``) in one query."""
    integer = IntegerField()
    money = DecimalField(max_digits=14, decimal_places=2)
    return PurchaseOrder.objects.select_related("supplier", "created_by").annotate(
        lines_count=Coalesce(_line_total(Count("id"), integer), Value(0)),
        total_qty=Coalesce(_line_total(Sum("quantity"), integer), Value(0)),
        received_qty=Coalesce(_line_total(Sum("quantity_received"), integer), Value(0)),
        total_cost=Coalesce(
            _line_total(Sum(LINE_VALUE), money), Value(Decimal("0.00")), output_field=money
        ),
    )


def order_lines(order: PurchaseOrder) -> QuerySet[PurchaseOrderLine]:
    return order.lines.select_related("product").order_by("id")  # pyright: ignore[reportAttributeAccessIssue]


def order_receptions(order: PurchaseOrder) -> QuerySet[StockMovement]:
    """The entries that received the order's lines, most recent first."""
    return movement_list().filter(purchase_order_line__order=order).order_by("-occurred_at", "-id")


def quantity_on_order(product: Product) -> int:
    """Units still expected on open orders (``PENDING`` or ``PARTIALLY_RECEIVED``)."""
    total = PurchaseOrderLine.objects.filter(
        product=product, order__status__in=OPEN_ORDER_STATUSES
    ).aggregate(total=Sum(F("quantity") - F("quantity_received")))["total"]
    return int(total or 0)


def open_orders_of_product(product: Product) -> list[str]:
    """Numbers of the open orders carrying the product (delete guard)."""
    return list(
        PurchaseOrder.objects.filter(status__in=OPEN_ORDER_STATUSES, lines__product=product)
        .order_by("number")
        .values_list("number", flat=True)
    )


def supply_history(supplier: Supplier) -> QuerySet[StockMovement]:
    """Entries received from the supplier, with their order line when there is one."""
    return movement_list().filter(supplier=supplier, movement_type=MovementType.IN)


def _months_back(today: date, months: int) -> date:
    """First day of the month ``months - 1`` months before ``today``'s month."""
    index = today.year * 12 + today.month - 1 - (months - 1)
    return date(index // 12, index % 12 + 1, 1)


def _round(value: float) -> float:
    return round(value, 1)


def lead_time_stats(supplier: Supplier, months: int = 12) -> dict[str, Any]:
    """Measured lead time of the supplier over the last ``months`` calendar months.

    Delay = ``ordered_at → received_at`` of the orders received in full in the period, in
    days. ``effective_days`` is the measured mean from ``MIN_LEAD_TIME_SAMPLE`` orders on
    (``source = HISTORY``), the declared ``lead_time_days`` before (``DECLARED``).
    """
    tz = timezone.get_current_timezone()
    today = timezone.localdate()
    start = _months_back(today, months)
    since = timezone.make_aware(datetime.combine(start, time.min))
    received = list(
        PurchaseOrder.objects.filter(
            supplier=supplier, status=OrderStatus.RECEIVED, received_at__gte=since
        )
        .order_by("received_at")
        .values("ordered_at", "received_at", "expected_at")
    )
    delays = [(row["received_at"] - row["ordered_at"]).total_seconds() / 86_400 for row in received]
    sample = len(delays)
    mean = statistics.fmean(delays) if delays else None
    measured = {
        "mean_days": _round(mean) if mean is not None else None,
        "std_days": _round(statistics.stdev(delays)) if sample >= 2 else (0.0 if sample else None),
        "min_days": _round(min(delays)) if delays else None,
        "max_days": _round(max(delays)) if delays else None,
        "sample_size": sample,
    }
    from_history = sample >= MIN_LEAD_TIME_SAMPLE and mean is not None
    with_expected = [row for row in received if row["expected_at"] is not None]
    on_time = sum(
        row["received_at"].astimezone(tz).date() <= row["expected_at"] for row in with_expected
    )
    received_value = StockMovement.objects.filter(
        purchase_order_line__order__supplier=supplier, occurred_at__gte=since
    ).aggregate(
        total=Sum(
            F("quantity") * F("purchase_order_line__unit_cost"),
            output_field=DecimalField(max_digits=14, decimal_places=2),
        )
    )["total"]

    monthly: list[dict[str, Any]] = []
    for offset in range(months):
        index = start.year * 12 + start.month - 1 + offset
        year, month = index // 12, index % 12 + 1
        in_month = [
            delay
            for delay, row in zip(delays, received, strict=True)
            if (local := row["received_at"].astimezone(tz)).year == year and local.month == month
        ]
        monthly.append(
            {
                "month": f"{year}-{month:02d}",
                "mean_days": _round(statistics.fmean(in_month)) if in_month else None,
                "orders": len(in_month),
            }
        )
    return {
        "declared_days": supplier.lead_time_days,
        "measured": measured,
        "effective_days": _round(mean)
        if from_history and mean is not None
        else float(supplier.lead_time_days),
        "source": "HISTORY" if from_history else "DECLARED",
        "on_time_rate": (f"{on_time / len(with_expected):.3f}" if with_expected else None),
        "orders_received": sample,
        "orders_pending": PurchaseOrder.objects.filter(
            supplier=supplier, status__in=OPEN_ORDER_STATUSES
        ).count(),
        "received_value": f"{(received_value or Decimal('0')):.2f}",
        "monthly": monthly,
        "period_start": start,
    }
