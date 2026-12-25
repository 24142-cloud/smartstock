"""Helpers of the analytics tests: demand written as real movements, dated in the past."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from django.utils import timezone

from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory
from apps.inventory.models import MovementType, OutReason, StockMovement

#: The tests freeze the clock here: the 12 complete months are 01/12/2025 to 30/11/2026.
TODAY = date(2026, 12, 15)


def at(day: date, hour: int = 10) -> datetime:
    return timezone.make_aware(datetime.combine(day, time(hour)))


def demand_product(
    monthly: list[int], *, price: str = "10.00", user: Any, **fields: Any
) -> Product:
    """A product created before the period whose demand is ``monthly`` units in each of
    the 12 months of the period (written directly: the 7-day backdating limit of
    ``record_movement`` does not apply to a history)."""
    product = ProductFactory(unit_price=price, **fields)
    Product.objects.filter(pk=product.pk).update(created_at=at(date(2025, 1, 1)))
    total = sum(monthly)
    quantity = total
    rows = [
        StockMovement(
            product=product,
            movement_type=MovementType.IN,
            quantity=total,
            quantity_after=total,
            supplier=product.supplier,
            occurred_at=at(date(2025, 11, 1)),
            created_by=user,
        )
    ]
    for index, units in enumerate(monthly):
        if not units:
            continue
        year, month = (2025, 12) if index == 0 else (2026, index)
        quantity -= units
        rows.append(
            StockMovement(
                product=product,
                movement_type=MovementType.OUT,
                reason=OutReason.SALE,
                quantity=units,
                quantity_after=quantity,
                occurred_at=at(date(year, month, 10)),
                created_by=user,
            )
        )
    StockMovement.objects.bulk_create(rows)
    Product.objects.filter(pk=product.pk).update(quantity=0)
    product.refresh_from_db()
    return product


#: The last complete week before ``TODAY`` (Tuesday 15/12/2026) starts Monday 07/12.
LAST_WEEK = date(2026, 12, 7)


def weekly_product(weekly: list[int], *, price: str = "10.00", user: Any, **fields: Any) -> Product:
    """A product created the Monday of its first week whose demand is ``weekly`` units in
    each week, the last one being the last complete week before ``TODAY``."""
    product = ProductFactory(unit_price=price, **fields)
    first = LAST_WEEK - timedelta(weeks=len(weekly) - 1)
    Product.objects.filter(pk=product.pk).update(created_at=at(first, 8))
    total = sum(weekly)
    rows = []
    if total:
        rows.append(
            StockMovement(
                product=product,
                movement_type=MovementType.IN,
                quantity=total,
                quantity_after=total,
                supplier=product.supplier,
                occurred_at=at(first, 9),
                created_by=user,
            )
        )
    quantity = total
    for index, units in enumerate(weekly):
        if not units:
            continue
        quantity -= units
        rows.append(
            StockMovement(
                product=product,
                movement_type=MovementType.OUT,
                reason=OutReason.SALE,
                quantity=units,
                quantity_after=quantity,
                occurred_at=at(first + timedelta(weeks=index, days=1)),
                created_by=user,
            )
        )
    StockMovement.objects.bulk_create(rows)
    Product.objects.filter(pk=product.pk).update(quantity=0)
    product.refresh_from_db()
    return product
