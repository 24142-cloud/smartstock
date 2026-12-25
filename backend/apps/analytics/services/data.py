"""Querysets → pandas DataFrames: the only analytics code that talks to the ORM.

The analytics math (``abc_xyz``, and later forecasting, replenishment and anomalies)
takes and returns DataFrames, so it can be tested on hand-made data without a database.

Demand = stock exits with reason ``SALE`` or ``INTERNAL_USE`` (losses and returns are not
demand), in the business time zone.
"""

from __future__ import annotations

import math
import statistics
from datetime import date, datetime, time, timedelta
from typing import Any

import pandas as pd
from django.db.models import F, Sum
from django.db.models.functions import TruncDate, TruncWeek
from django.utils import timezone

from apps.catalog.models import Product
from apps.inventory.models import MovementType, OutReason, StockMovement

DEMAND_REASONS = (OutReason.SALE, OutReason.INTERNAL_USE)

PRODUCT_COLUMNS = ["product_id", "reference", "name", "unit_price", "created_on"]
FORECAST_PRODUCT_COLUMNS = [*PRODUCT_COLUMNS, "category_id"]


def complete_months(months: int, today: date | None = None) -> tuple[date, date]:
    """The last ``months`` complete calendar months before ``today``: (first day, last day).

    On 22/12/2026 with 12 months: 01/12/2025 to 30/11/2026. A month in progress is left out,
    so its partial demand does not look like a drop.
    """
    today = today or timezone.localdate()
    end = today.replace(day=1) - timedelta(days=1)
    year, month = end.year, end.month - months + 1
    while month <= 0:
        month += 12
        year -= 1
    return date(year, month, 1), end


def active_products() -> pd.DataFrame:
    """Every active product: id, reference, name, unit price (float) and creation day."""
    rows = [
        {
            "product_id": product.pk,
            "reference": product.reference,
            "name": product.name,
            "unit_price": float(product.unit_price),
            "created_on": timezone.localtime(product.created_at).date(),
        }
        for product in Product.objects.filter(is_active=True).order_by("pk")
    ]
    return pd.DataFrame(rows, columns=PRODUCT_COLUMNS)


def daily_demand(start: date, end: date, product_ids: list[int] | None = None) -> pd.DataFrame:
    """Demand per product and local day between ``start`` and ``end`` (both included):
    columns ``product_id``, ``day``, ``qty``; only days with demand appear (active
    products, or the ``product_ids`` given)."""
    queryset = StockMovement.objects.filter(
        movement_type=MovementType.OUT,
        reason__in=DEMAND_REASONS,
        occurred_at__date__gte=start,
        occurred_at__date__lte=end,
    )
    if product_ids is None:
        queryset = queryset.filter(product__is_active=True)
    else:
        queryset = queryset.filter(product_id__in=product_ids)
    rows = (
        queryset.annotate(day=TruncDate("occurred_at", tzinfo=timezone.get_current_timezone()))
        .values("product_id", "day")
        .annotate(qty=Sum(F("quantity")))
        .order_by("product_id", "day")
    )
    frame = pd.DataFrame(list(rows), columns=["product_id", "day", "qty"])
    frame["qty"] = frame["qty"].astype("int64")
    return frame


def monday(day: date) -> date:
    """The Monday of the week of ``day`` (weeks run Monday → Sunday)."""
    return day - timedelta(days=day.weekday())


def forecast_products(product_ids: list[int] | None = None) -> pd.DataFrame:
    """Active products with their category (``product_ids``: only these)."""
    queryset = Product.objects.filter(is_active=True).order_by("pk")
    if product_ids is not None:
        queryset = queryset.filter(pk__in=product_ids)
    rows = [
        {
            "product_id": product.pk,
            "reference": product.reference,
            "name": product.name,
            "unit_price": float(product.unit_price),
            "created_on": timezone.localtime(product.created_at).date(),
            "category_id": product.category_id,  # pyright: ignore[reportAttributeAccessIssue]
        }
        for product in queryset
    ]
    return pd.DataFrame(rows, columns=FORECAST_PRODUCT_COLUMNS)


def weekly_demand(start: date, end: date, product_ids: list[int] | None = None) -> pd.DataFrame:
    """Demand per product and week (Monday, business time zone) for the weeks starting
    in [``start``, ``end``): columns ``product_id``, ``week``, ``qty``; only weeks with
    demand appear (aggregated by the database, so only weekly totals are loaded).
    Active products only, unless ``product_ids`` names them."""
    tz = timezone.get_current_timezone()
    queryset = StockMovement.objects.filter(
        movement_type=MovementType.OUT,
        reason__in=DEMAND_REASONS,
        occurred_at__date__gte=start,
        occurred_at__date__lt=end,
    )
    if product_ids is None:
        queryset = queryset.filter(product__is_active=True)
    else:
        queryset = queryset.filter(product_id__in=product_ids)
    rows = (
        queryset.annotate(week=TruncWeek("occurred_at", tzinfo=tz))
        .values("product_id", "week")
        .annotate(qty=Sum(F("quantity")))
        .order_by("product_id", "week")
    )
    frame = pd.DataFrame(
        [
            {
                "product_id": row["product_id"],
                "week": timezone.localtime(row["week"], tz).date(),
                "qty": int(row["qty"]),
            }
            for row in rows
        ],
        columns=["product_id", "week", "qty"],
    )
    frame["qty"] = frame["qty"].astype("int64")
    return frame


def latest_classes() -> dict[int, tuple[str, str, str]]:
    """{product id: (ABC class, XYZ class, demand profile)} of the latest successful
    classification; empty before the first one."""
    from apps.analytics.models import AnalyticsRun, ProductClassification, RunModule, RunStatus

    run = (
        AnalyticsRun.objects.filter(module=RunModule.ABC_XYZ, status=RunStatus.SUCCESS)
        .order_by("-finished_at", "-pk")
        .first()
    )
    if run is None:
        return {}
    rows = ProductClassification.objects.filter(run=run).values_list(
        "product_id", "abc_class", "xyz_class", "demand_profile"
    )
    return {product_id: (abc, xyz, profile) for product_id, abc, xyz, profile in rows}


# ─── Replenishment ────────────────────────────────────────────────────


def replenishment_products(product_ids: list[int]) -> list[dict[str, Any]]:
    """The products of a replenishment batch with what the policy needs."""
    queryset = (
        Product.objects.filter(pk__in=product_ids, is_active=True)
        .select_related("supplier")
        .order_by("pk")
    )
    return [
        {
            "product_id": product.pk,
            "reference": product.reference,
            "unit_price": float(product.unit_price),
            "quantity": product.quantity,
            "min_threshold": product.min_threshold,
            "supplier_id": product.supplier_id,  # pyright: ignore[reportAttributeAccessIssue]
            "declared_lead_time_days": product.effective_lead_time_days,
            "created_on": timezone.localtime(product.created_at).date(),
        }
        for product in queryset
    ]


def lead_times(today: date, months: int = 12) -> dict[int, tuple[float, float, int]]:
    """{supplier id: (mean, standard deviation, number of orders)} of the delays
    ``ordered_at → received_at`` (days) of the orders received in full in the last
    ``months`` months."""
    from apps.inventory.models import OrderStatus, PurchaseOrder

    since = timezone.make_aware(datetime.combine(today - timedelta(days=months * 30), time.min))
    delays: dict[int, list[float]] = {}
    rows = PurchaseOrder.objects.filter(
        status=OrderStatus.RECEIVED, received_at__gte=since, received_at__isnull=False
    ).values_list("supplier_id", "ordered_at", "received_at")
    for supplier_id, ordered_at, received_at in rows:
        delays.setdefault(supplier_id, []).append(
            (received_at - ordered_at).total_seconds() / 86_400
        )
    return {
        supplier_id: (
            statistics.fmean(values),
            statistics.stdev(values) if len(values) >= 2 else 0.0,
            len(values),
        )
        for supplier_id, values in delays.items()
    }


def supplier_delays(
    supplier_ids: list[int], start: date, end: date
) -> dict[int, list[tuple[date, float]]]:
    """{supplier id: [(local day received, delay in days)]} of the orders received in full
    between ``start`` and ``end`` (both included), oldest first — the simulation picks the
    ones known on each day."""
    from apps.inventory.models import OrderStatus, PurchaseOrder

    tz = timezone.get_current_timezone()
    delays: dict[int, list[tuple[date, float]]] = {}
    rows = (
        PurchaseOrder.objects.filter(
            supplier_id__in=supplier_ids,
            status=OrderStatus.RECEIVED,
            received_at__isnull=False,
            received_at__date__gte=start,
            received_at__date__lte=end,
        )
        .order_by("received_at")
        .values_list("supplier_id", "ordered_at", "received_at")
    )
    for supplier_id, ordered_at, received_at in rows:
        delays.setdefault(supplier_id, []).append(
            (
                received_at.astimezone(tz).date(),
                (received_at - ordered_at).total_seconds() / 86_400,
            )
        )
    return delays


def consumption_values(start: date, end: date) -> dict[int, float]:
    """{product id: demand quantity × today's unit price} between ``start`` and ``end``
    for every active product (0 without demand): the input of an ABC classification."""
    values = dict.fromkeys(Product.objects.filter(is_active=True).values_list("pk", flat=True), 0.0)
    rows = (
        StockMovement.objects.filter(
            movement_type=MovementType.OUT,
            reason__in=DEMAND_REASONS,
            occurred_at__date__gte=start,
            occurred_at__date__lte=end,
            product__is_active=True,
        )
        .values("product_id")
        .annotate(value=Sum(F("quantity") * F("product__unit_price")))
    )
    for row in rows:
        values[row["product_id"]] = float(row["value"] or 0)
    return values


def pending_quantities(product_ids: list[int]) -> dict[int, int]:
    """{product id: units still to receive on ``PENDING`` / ``PARTIALLY_RECEIVED`` orders}."""
    from apps.inventory.models import OPEN_ORDER_STATUSES, PurchaseOrderLine

    rows = (
        PurchaseOrderLine.objects.filter(
            product_id__in=product_ids, order__status__in=OPEN_ORDER_STATUSES
        )
        .values("product_id")
        .annotate(remaining=Sum(F("quantity") - F("quantity_received")))
    )
    return {row["product_id"]: int(row["remaining"] or 0) for row in rows}


def stock_before(day: date, product_ids: list[int]) -> dict[int, int]:
    """{product id: stock at the start of ``day``}, from the last movement before it
    (0 when the product had none)."""
    start = timezone.make_aware(datetime.combine(day, time.min))
    rows = (
        StockMovement.objects.filter(product_id__in=product_ids, occurred_at__lt=start)
        .order_by("product_id", "-occurred_at", "-id")
        .distinct("product_id")
        .values_list("product_id", "quantity_after")
    )
    return {product_id: int(quantity) for product_id, quantity in rows}


def usual_order_quantities(product_ids: list[int], before: date) -> dict[int, int]:
    """{product id: median quantity of its order lines} of the orders (not cancelled)
    placed before ``before`` — the simulation must not learn from the months it replays."""
    from apps.inventory.models import OrderStatus, PurchaseOrderLine

    quantities: dict[int, list[int]] = {}
    limit = timezone.make_aware(datetime.combine(before, time.min))
    rows = (
        PurchaseOrderLine.objects.filter(product_id__in=product_ids, order__ordered_at__lt=limit)
        .exclude(order__status=OrderStatus.CANCELLED)
        .values_list("product_id", "quantity")
    )
    for product_id, quantity in rows:
        quantities.setdefault(product_id, []).append(int(quantity))
    return {
        product_id: math.ceil(statistics.median(values))
        for product_id, values in quantities.items()
    }


# ─── Anomaly detection ────────────────────────────────────────────────

MOVEMENT_COLUMNS = [
    "id",
    "product_id",
    "user_id",
    "movement_type",
    "reason",
    "quantity",
    "delta",
    "quantity_after",
    "comment",
    "occurred_at",
    "created_at",
]


def movement_frame(
    created_from: datetime | None, created_to: datetime, product_ids: list[int] | None = None
) -> pd.DataFrame:
    """Movements entered in [``created_from``, ``created_to``) — what was known at that
    moment — with their signed ``delta`` and the time they happened in the business time
    zone, oldest first. Only the columns the detectors use are loaded."""
    queryset = StockMovement.objects.filter(created_at__lt=created_to)
    if created_from is not None:
        queryset = queryset.filter(created_at__gte=created_from)
    if product_ids is not None:
        queryset = queryset.filter(product_id__in=product_ids)
    tz = timezone.get_current_timezone()
    rows = queryset.order_by("occurred_at", "id").values_list(
        "id",
        "product_id",
        "created_by_id",
        "movement_type",
        "reason",
        "quantity",
        "quantity_after",
        "comment",
        "occurred_at",
        "created_at",
    )
    sign = {MovementType.IN: 1, MovementType.OUT: -1, MovementType.ADJUSTMENT: 1}
    records = [
        (
            *row[:4],
            row[4] or "",
            int(row[5]),
            sign[row[3]] * int(row[5]),
            int(row[6]),
            row[7],
            row[8].astimezone(tz),
            row[9].astimezone(tz),
        )
        for row in rows
    ]
    return pd.DataFrame(records, columns=MOVEMENT_COLUMNS)


def first_movement_entered() -> datetime | None:
    """When the oldest movement was entered (the start of the first detection)."""
    first = StockMovement.objects.order_by("created_at").values_list("created_at", flat=True)
    return first.first()


def cleared_reviews() -> tuple[set[int], set[tuple[str, int]]]:
    """What reviews said was normal (``JUSTIFIED`` / ``FALSE_POSITIVE``): the movements
    to keep out of ML training, and the (kind, movement) pairs never to flag again."""
    from apps.analytics.models import CLEARED_STATUSES, Anomaly

    movements: set[int] = set()
    reasons: set[tuple[str, int]] = set()
    cleared = Anomaly.objects.filter(status__in=CLEARED_STATUSES)
    for kind, movement_id in cleared.exclude(movement__isnull=True).values_list(
        "kind", "movement_id"
    ):
        movements.add(movement_id)
        reasons.add((kind, movement_id))
    related = Anomaly.related_movements.through.objects.filter(anomaly__in=cleared).values_list(
        "anomaly__kind", "stockmovement_id"
    )
    for kind, movement_id in related:
        movements.add(movement_id)
        reasons.add((kind, movement_id))
    return movements, reasons


def user_names() -> dict[int, str]:
    """{user id: full name} of everyone who recorded a movement (explanations)."""
    from apps.accounts.models import User

    rows = User.objects.filter(stock_movements__isnull=False).distinct()
    return {user.pk: user.get_full_name() or user.email for user in rows}


def product_labels(product_ids: list[int]) -> dict[int, str]:
    """{product id: name} (explanations)."""
    return dict(Product.objects.filter(pk__in=product_ids).values_list("pk", "name"))
