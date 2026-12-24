"""Database guarantees of the inventory tables (``erd.md`` § 2.5, 2.7 and 3)."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory
from apps.inventory.models import StockMovement
from apps.inventory.tests.helpers import receive, sell

pytestmark = pytest.mark.django_db


def test_immutable_trigger_blocks_update_delete(manager_user: User) -> None:
    movement = receive(ProductFactory(), 10, manager_user)

    with pytest.raises(DatabaseError, match="immuables"), transaction.atomic():
        StockMovement.objects.filter(pk=movement.pk).update(quantity=99)
    with pytest.raises(DatabaseError, match="immuables"), transaction.atomic():
        StockMovement.objects.filter(pk=movement.pk).delete()

    assert StockMovement.objects.get(pk=movement.pk).quantity == 10


def test_a_product_with_movements_cannot_be_deleted(manager_user: User) -> None:
    product = ProductFactory()
    receive(product, 1, manager_user)

    with pytest.raises(DatabaseError), transaction.atomic():
        Product.objects.filter(pk=product.pk).delete()


def _row(user: User, product: Product, **fields: Any) -> dict[str, Any]:
    return {
        "product": product,
        "created_by": user,
        "quantity": 5,
        "quantity_after": 5,
        "occurred_at": timezone.now(),
        **fields,
    }


@pytest.mark.parametrize(
    ("fields", "constraint"),
    [
        ({"movement_type": "IN"}, "movement_in_valid"),  # no supplier
        (
            {"movement_type": "IN", "supplier_from_product": True, "reason": "SALE"},
            "movement_in_valid",
        ),
        (
            {"movement_type": "IN", "supplier_from_product": True, "quantity": 0},
            "movement_in_valid",
        ),
        ({"movement_type": "OUT"}, "movement_out_valid"),  # no reason
        (
            {"movement_type": "OUT", "reason": "SALE", "supplier_from_product": True},
            "movement_out_valid",
        ),
        ({"movement_type": "OUT", "reason": "SALE", "quantity": -2}, "movement_out_valid"),
        ({"movement_type": "ADJUSTMENT"}, "movement_adjustment_valid"),  # no comment
        (
            {"movement_type": "ADJUSTMENT", "comment": "x", "quantity": 0},
            "movement_adjustment_valid",
        ),
        (
            {"movement_type": "ADJUSTMENT", "comment": "x", "reason": "LOSS"},
            "movement_adjustment_valid",
        ),
        ({"movement_type": "TRANSFER", "comment": "x"}, "movement_type_valid"),
        ({"movement_type": "OUT", "reason": "THEFT"}, "movement_reason_valid"),
        (
            {"movement_type": "ADJUSTMENT", "comment": "x", "quantity_after": -1},
            "movement_quantity_after_gte_0",
        ),
    ],
)
def test_db_check_constraints_by_type(
    manager_user: User, fields: dict[str, Any], constraint: str
) -> None:
    product = ProductFactory()
    if fields.pop("supplier_from_product", False):
        fields["supplier"] = product.supplier

    with pytest.raises(IntegrityError, match=constraint), transaction.atomic():
        StockMovement.objects.create(**_row(manager_user, product, **fields))


def test_valid_rows_pass_the_constraints(manager_user: User) -> None:
    product = ProductFactory()
    receive(product, 10, manager_user)
    sell(product, 4, manager_user)

    assert StockMovement.objects.filter(product=product).count() == 2


def test_indexes_and_trigger_exist() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT indexname FROM pg_indexes WHERE tablename IN "
            "('inventory_stockmovement', 'inventory_alert')"
        )
        indexes = {row[0] for row in cursor.fetchall()}
        cursor.execute(
            "SELECT tgname FROM pg_trigger WHERE tgrelid = 'inventory_stockmovement'::regclass"
        )
        triggers = {row[0] for row in cursor.fetchall()}

    assert {
        "movement_product_occurred_ix",
        "movement_occurred_ix",
        "movement_type_occurred_ix",
        "movement_user_occurred_ix",
        "alert_open_ix",
        "alert_one_open_per_type",
    } <= indexes
    assert "stockmovement_immutable" in triggers
