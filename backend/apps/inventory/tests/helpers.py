"""Helpers of the inventory tests: stock is always built through ``record_movement``."""

from __future__ import annotations

from typing import Any

from apps.catalog.models import Product
from apps.inventory.models import StockMovement
from apps.inventory.services import record_movement


def receive(product: Product, quantity: int, user: Any, **details: Any) -> StockMovement:
    """An entry (``IN``) of ``quantity`` units from the product's supplier."""
    return record_movement(
        product_id=product.pk, movement_type="IN", quantity=quantity, user=user, **details
    )


def sell(
    product: Product, quantity: int, user: Any, reason: str = "SALE", **details: Any
) -> StockMovement:
    """An exit (``OUT``, reason ``SALE`` unless given) of ``quantity`` units."""
    return record_movement(
        product_id=product.pk,
        movement_type="OUT",
        quantity=quantity,
        user=user,
        reason=reason,
        **details,
    )


def adjust(product: Product, delta: int, user: Any, comment: str = "Inventaire") -> StockMovement:
    """An adjustment of ``delta`` units (signed)."""
    return record_movement(
        product_id=product.pk,
        movement_type="ADJUSTMENT",
        quantity=delta,
        user=user,
        comment=comment,
    )


def stocked(quantity: int, user: Any, **product_fields: Any) -> Product:
    """A product holding ``quantity`` units, received through one entry."""
    from apps.catalog.tests.factories import ProductFactory

    product = ProductFactory(**product_fields)
    if quantity:
        receive(product, quantity, user)
    product.refresh_from_db()
    return product


def order(supplier: Any, lines: list[tuple[Product, int]], user: Any, **fields: Any) -> Any:
    """A ``PENDING`` order of ``(product, quantity)`` lines, through the service."""
    from apps.inventory.services import LineInput, create_purchase_order

    return create_purchase_order(
        supplier=supplier,
        lines=[LineInput(product=product, quantity=quantity) for product, quantity in lines],
        user=user,
        **fields,
    )
