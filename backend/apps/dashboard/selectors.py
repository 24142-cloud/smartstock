"""Read queries of the dashboard: the KPI summary with its « À traiter » list, the
entries / exits chart and the most and least requested products. Every query is a
fixed number of aggregates, whatever the volume of movements."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal

from django.db.models import (
    Case,
    Count,
    DecimalField,
    Exists,
    F,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, TruncDay, TruncMonth, TruncWeek
from django.utils import timezone

from apps.analytics.models import ATTENTION_CELLS
from apps.catalog.models import Category, Product, StockStatus, Supplier
from apps.catalog.selectors import STOCK_STATUS_Q, STOCK_VALUE
from apps.inventory.models import (
    OPEN_ORDER_STATUSES,
    Alert,
    AlertType,
    MovementType,
    OutReason,
    PurchaseOrder,
    PurchaseOrderLine,
    StockMovement,
)
from apps.inventory.selectors import alert_list, movement_list, purchase_order_list
from apps.inventory.services import DELTA

Granularity = Literal["day", "week", "month"]

#: Items of each « À traiter » group and rows of « Dernières opérations ».
TO_PROCESS_ITEMS = 5
RECENT_MOVEMENTS = 10
#: The stock value is compared with its value this many days ago.
STOCK_VALUE_COMPARISON_DAYS = 30
#: Demand = sales and internal use (losses and returns are not demand).
DEMAND_REASONS = (OutReason.SALE, OutReason.INTERNAL_USE)

MONEY = DecimalField(max_digits=16, decimal_places=2)
ZERO = Value(Decimal("0.00"), output_field=MONEY)
TRUNC = {"day": TruncDay, "week": TruncWeek, "month": TruncMonth}

#: Stock-outs first, then low stock, then the other alerts; the newest first in each.
ALERT_URGENCY = Case(
    When(type=AlertType.OUT_OF_STOCK, then=Value(0)),
    When(type=AlertType.LOW_STOCK, then=Value(1)),
    default=Value(2),
    output_field=IntegerField(),
)


def _midnight(day: date) -> datetime:
    """The start of ``day`` in the business time zone."""
    return timezone.make_aware(datetime.combine(day, time.min))


# ─── Summary ──────────────────────────────────────────────────────────


def summary(now: datetime | None = None) -> dict[str, Any]:
    """KPIs with the facts behind their secondary line, the « À traiter » list (open
    alerts, stock-outs first; open orders due today or late) and the latest operations.

    « Produits à surveiller » = cells AY, AZ, BZ and the class changes of the latest
    ABC/XYZ classification; « Risque de rupture » = products whose stock should run out
    before their next delivery, by the latest forecast; ``forecast_summary`` = the next
    4 weeks against the last 4; « Commandes à passer » = the open recommendations of the
    latest replenishment run due today or late, by priority; « Anomalies à risque élevé » =
    the new high-risk anomalies.
    """
    from apps.analytics import selectors as analytics

    now = now or timezone.now()
    today = timezone.localdate(now)
    products = Product.objects.filter(is_active=True)

    on_order = Exists(
        PurchaseOrderLine.objects.filter(
            product=OuterRef("pk"),
            order__status__in=OPEN_ORDER_STATUSES,
            quantity_received__lt=F("quantity"),
        )
    )
    out, low = STOCK_STATUS_Q[StockStatus.OUT], STOCK_STATUS_Q[StockStatus.LOW]
    stock = products.annotate(on_order=on_order).aggregate(
        active=Count("id"),
        added_this_month=Count("id", filter=Q(created_at__gte=_midnight(today.replace(day=1)))),
        value=Coalesce(Sum(STOCK_VALUE), ZERO, output_field=MONEY),
        out=Count("id", filter=out),
        out_on_order=Count("id", filter=out & Q(on_order=True)),
        low=Count("id", filter=low),
        low_on_order=Count("id", filter=low & Q(on_order=True)),
    )
    # The value of the units that came in or went out since then, at today's prices.
    since = now - timedelta(days=STOCK_VALUE_COMPARISON_DAYS)
    value_change = StockMovement.objects.filter(
        product__is_active=True, occurred_at__gt=since
    ).aggregate(total=Coalesce(Sum(DELTA * F("product__unit_price"), output_field=MONEY), ZERO))[
        "total"
    ]

    open_orders = PurchaseOrder.objects.filter(status__in=OPEN_ORDER_STATUSES).aggregate(
        total=Count("id"), late=Count("id", filter=Q(expected_at__lt=today))
    )
    open_alerts = Alert.objects.filter(resolved_at__isnull=True)
    due_orders = purchase_order_list().filter(
        status__in=OPEN_ORDER_STATUSES, expected_at__lte=today
    )
    risks = analytics.stockout_risks(today)

    return {
        "generated_at": now,
        "kpis": {
            "active_products": stock["active"],
            "products_added_this_month": stock["added_this_month"],
            "categories": Category.objects.filter(is_active=True).count(),
            "categories_with_open_alerts": Category.objects.filter(
                Exists(
                    open_alerts.filter(product__category=OuterRef("pk"), product__is_active=True)
                ),
                is_active=True,
            ).count(),
            "suppliers": Supplier.objects.filter(is_active=True).count(),
            "open_orders": open_orders["total"],
            "late_orders": open_orders["late"],
            "stock_value": stock["value"],
            "stock_value_30_days_ago": stock["value"] - value_change,
            "out_of_stock": stock["out"],
            "out_of_stock_on_order": stock["out_on_order"],
            "low_stock": stock["low"],
            "low_stock_on_order": stock["low_on_order"],
        },
        "to_process": {
            "open_alerts": {
                "count": open_alerts.count(),
                "items": list(
                    alert_list()
                    .filter(resolved_at__isnull=True)
                    .order_by(ALERT_URGENCY, "-created_at", "-id")[:TO_PROCESS_ITEMS]
                ),
            },
            "due_orders": {
                "count": due_orders.count(),
                "items": list(due_orders.order_by("expected_at", "ordered_at")[:TO_PROCESS_ITEMS]),
            },
            "watch_products": watch_products(),
            "stockout_risks": {**risks, "items": risks["items"][:TO_PROCESS_ITEMS]},
            "recommendations": analytics.urgent_recommendations(TO_PROCESS_ITEMS, today),
            "high_risk_anomalies": analytics.high_risk_anomalies(TO_PROCESS_ITEMS),
        },
        "forecast_summary": analytics.dashboard_forecast(today, risk_count=risks["count"]),
        "recent_movements": list(
            movement_list().order_by("-occurred_at", "-id")[:RECENT_MOVEMENTS]
        ),
    }


def watch_products() -> dict[str, Any]:
    """Products to watch in the latest successful classification: class changes first,
    then the attention cells (AY, AZ, BZ) by consumption value."""
    from apps.analytics import selectors as analytics

    run = analytics.latest_run()
    if run is None:
        return {"count": 0, "run_id": None, "items": []}
    attention = Q()
    for cell in ATTENTION_CELLS:
        attention |= Q(abc_class=cell[0], xyz_class=cell[1])
    changed = analytics.changed_q()
    watched = analytics.classification_list().filter(run=run, product__is_active=True)
    watched = watched.filter(attention | changed).annotate(
        changed_first=Case(When(changed, then=Value(0)), default=Value(1))
    )
    return {
        "count": watched.count(),
        "run_id": run.pk,
        "items": list(
            watched.order_by("changed_first", "-consumption_value", "product__name")[
                :TO_PROCESS_ITEMS
            ]
        ),
    }


# ─── Periods ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Window:
    """A run of consecutive buckets (days, weeks or months) ending with today's."""

    granularity: Granularity
    buckets: list[date]
    today: date

    @property
    def start(self) -> datetime:
        return _midnight(self.buckets[0])

    def previous(self) -> tuple[datetime, datetime]:
        """The same length just before: the comparison period."""
        length = self.today - self.buckets[0] + timedelta(days=1)
        return _midnight(self.buckets[0] - length), self.start


def _month_start(day: date, back: int = 0) -> date:
    index = day.year * 12 + day.month - 1 - back
    return date(index // 12, index % 12 + 1, 1)


def window(granularity: Granularity, count: int, today: date | None = None) -> Window:
    """The last ``count`` buckets, the current (incomplete) one included."""
    today = today or timezone.localdate()
    if granularity == "day":
        buckets = [today - timedelta(days=back) for back in range(count - 1, -1, -1)]
    elif granularity == "week":
        monday = today - timedelta(days=today.weekday())
        buckets = [monday - timedelta(weeks=back) for back in range(count - 1, -1, -1)]
    else:
        buckets = [_month_start(today, back) for back in range(count - 1, -1, -1)]
    return Window(granularity, buckets, today)


#: Period of the chart → its buckets (endpoints.md: day for 7 / 30 days, week for 90 days,
#: month for 12 months).
CHART_PERIODS: dict[str, tuple[Granularity, int]] = {
    "7d": ("day", 7),
    "30d": ("day", 30),
    "90d": ("week", 13),
    "12m": ("month", 12),
}


def _bucket_of(moment: datetime) -> date:
    """The local date of a truncated timestamp (the first day of its week or month)."""
    return timezone.localtime(moment).date()


# ─── Movements chart ──────────────────────────────────────────────────


def movements_chart(period: str) -> dict[str, Any]:
    """Units and value (at today's unit price) that came in (``IN``) and went out (every
    ``OUT``) per bucket, empty buckets included, with the totals of the period and of the
    one before (``None`` when the history does not cover all of it). Adjustments are
    corrections, not flows: they are left out."""
    granularity, count = CHART_PERIODS[period]
    span = window(granularity, count)
    flows = StockMovement.objects.filter(movement_type__in=(MovementType.IN, MovementType.OUT))
    value = F("quantity") * F("product__unit_price")
    is_in, is_out = Q(movement_type=MovementType.IN), Q(movement_type=MovementType.OUT)
    sums = {
        "in_qty": Coalesce(Sum("quantity", filter=is_in), 0),
        "out_qty": Coalesce(Sum("quantity", filter=is_out), 0),
        "in_value": Coalesce(Sum(value, filter=is_in, output_field=MONEY), ZERO),
        "out_value": Coalesce(Sum(value, filter=is_out, output_field=MONEY), ZERO),
    }
    rows = (
        flows.filter(occurred_at__gte=span.start)
        .annotate(bucket=TRUNC[granularity]("occurred_at", tzinfo=timezone.get_current_timezone()))
        .values("bucket")
        .order_by("bucket")
        .annotate(**sums)
    )
    by_bucket = {_bucket_of(row.pop("bucket")): row for row in rows}
    empty = {"in_qty": 0, "out_qty": 0, "in_value": Decimal("0.00"), "out_value": Decimal("0.00")}
    points = [{"date": day, **by_bucket.get(day, empty)} for day in span.buckets]

    previous_start, previous_end = span.previous()
    # A comparison with a period the history only partly covers would mislead.
    first = StockMovement.objects.order_by("occurred_at").values_list("occurred_at", flat=True)
    covered = bool(first) and first[0] <= previous_start
    previous = (
        flows.filter(occurred_at__gte=previous_start, occurred_at__lt=previous_end).aggregate(
            **sums
        )
        if covered
        else None
    )
    totals = {key: sum((point[key] for point in points), start=empty[key]) for key in empty}
    return {
        "period": period,
        "granularity": granularity,
        "points": points,
        "totals": totals,
        "previous_totals": previous,
    }


# ─── Top products ─────────────────────────────────────────────────────


def trend_window(days: int, today: date | None = None) -> Window:
    """The buckets of a product's small trend line over the last ``days`` days: days up to
    a month, weeks up to four months, months beyond."""
    today = today or timezone.localdate()
    first = today - timedelta(days=days - 1)
    if days <= 31:
        return window("day", days, today)
    if days <= 120:
        weeks = (today - first + timedelta(days=first.weekday() - today.weekday())).days // 7
        return window("week", weeks + 1, today)
    months = (today.year - first.year) * 12 + today.month - first.month + 1
    return window("month", months, today)


def _demand(start: datetime) -> QuerySet[StockMovement]:
    return StockMovement.objects.filter(
        movement_type=MovementType.OUT, reason__in=DEMAND_REASONS, occurred_at__gte=start
    )


def top_products(order: Literal["most", "least"], days: int, limit: int) -> list[dict[str, Any]]:
    """Active products by demand over the last ``days`` days (today included), with the
    demand of each bucket of the period for a small trend line. « least » keeps products
    without any demand: they are the dormant stock."""
    today = timezone.localdate()
    start = _midnight(today - timedelta(days=days - 1))
    demand_qty = Subquery(
        _demand(start)
        .filter(product=OuterRef("pk"))
        .order_by()
        .values("product")
        .annotate(total=Sum("quantity"))
        .values("total"),
        output_field=IntegerField(),
    )
    products = Product.objects.filter(is_active=True).annotate(demand_qty=Coalesce(demand_qty, 0))
    if order == "most":
        products = products.filter(demand_qty__gt=0).order_by("-demand_qty", "name", "id")
    else:
        products = products.order_by("demand_qty", "name", "id")
    chosen = list(products[:limit])

    span = trend_window(days, today)
    series: dict[int, dict[date, int]] = defaultdict(dict)
    rows = (
        _demand(max(start, span.start))
        .filter(product__in=[product.pk for product in chosen])
        .annotate(
            bucket=TRUNC[span.granularity]("occurred_at", tzinfo=timezone.get_current_timezone())
        )
        .values("product", "bucket")
        .order_by()
        .annotate(total=Sum("quantity"))
    )
    for row in rows:
        series[row["product"]][_bucket_of(row["bucket"])] = row["total"]
    return [
        {
            "product": product,
            "demand_qty": product.demand_qty,  # pyright: ignore[reportAttributeAccessIssue]
            "demand_value": product.demand_qty * product.unit_price,  # pyright: ignore[reportAttributeAccessIssue]
            "trend": [series[product.pk].get(day, 0) for day in span.buckets],
        }
        for product in chosen
    ]
