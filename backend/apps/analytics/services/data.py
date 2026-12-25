"""Querysets → pandas DataFrames: the only analytics code that talks to the ORM.

The analytics math (``abc_xyz``, and later forecasting, replenishment and anomalies)
takes and returns DataFrames, so it can be tested on hand-made data without a database.

Demand = stock exits with reason ``SALE`` or ``INTERNAL_USE`` (losses and returns are not
demand), in the business time zone.
"""

from __future__ import annotations

from datetime import date, timedelta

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


def daily_demand(start: date, end: date) -> pd.DataFrame:
    """Demand per product and local day between ``start`` and ``end`` (both included):
    columns ``product_id``, ``day``, ``qty``; only days with demand appear."""
    rows = (
        StockMovement.objects.filter(
            movement_type=MovementType.OUT,
            reason__in=DEMAND_REASONS,
            occurred_at__date__gte=start,
            occurred_at__date__lte=end,
            product__is_active=True,
        )
        .annotate(day=TruncDate("occurred_at", tzinfo=timezone.get_current_timezone()))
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
