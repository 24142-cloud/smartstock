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
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.catalog.models import Product
from apps.inventory.models import MovementType, OutReason, StockMovement

DEMAND_REASONS = (OutReason.SALE, OutReason.INTERNAL_USE)

PRODUCT_COLUMNS = ["product_id", "reference", "name", "unit_price", "created_on"]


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
