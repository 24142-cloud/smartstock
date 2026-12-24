"""``record_movement``: the only path that changes ``Product.quantity``."""

from __future__ import annotations

import random
import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory, SupplierFactory
from apps.core.exceptions import ArchivedObjectError, InsufficientStockError
from apps.core.models import AuditAction, AuditLog
from apps.inventory.models import MovementType, StockMovement
from apps.inventory.services import recompute_quantity, record_movement
from apps.inventory.tests.helpers import adjust, receive, sell, stocked


@pytest.mark.django_db
def test_in_increases_quantity(manager_user: User) -> None:
    product = stocked(10, manager_user)

    movement = receive(product, 25, manager_user)

    product.refresh_from_db()
    assert product.quantity == 35
    assert movement.movement_type == MovementType.IN
    assert movement.created_by == manager_user


@pytest.mark.django_db
def test_in_defaults_to_the_products_supplier(manager_user: User) -> None:
    product = ProductFactory()
    other = SupplierFactory()

    assert receive(product, 5, manager_user).supplier == product.supplier
    assert receive(product, 5, manager_user, supplier_id=other.pk).supplier == other


@pytest.mark.django_db
def test_out_decreases_quantity(manager_user: User) -> None:
    product = stocked(42, manager_user)

    sell(product, 8, manager_user)

    product.refresh_from_db()
    assert product.quantity == 34


@pytest.mark.django_db
def test_out_larger_than_stock_rejected_nothing_saved(manager_user: User) -> None:
    product = stocked(42, manager_user)
    movements, audits = StockMovement.objects.count(), AuditLog.objects.count()

    with pytest.raises(InsufficientStockError) as error:
        sell(product, 50, manager_user)

    assert error.value.message == "Stock insuffisant : 42 unités disponibles, 50 demandées."
    assert error.value.field == "quantity"
    assert (error.value.available, error.value.requested) == (42, 50)
    product.refresh_from_db()
    assert product.quantity == 42
    assert StockMovement.objects.count() == movements
    assert AuditLog.objects.count() == audits


@pytest.mark.django_db
def test_out_of_an_empty_product_message_is_singular_when_it_should_be(
    manager_user: User,
) -> None:
    product = stocked(1, manager_user)

    with pytest.raises(InsufficientStockError, match="1 unité disponible, 2 demandées"):
        sell(product, 2, manager_user)


@pytest.mark.django_db
def test_negative_adjustment_beyond_stock_409(manager_user: User) -> None:
    product = stocked(5, manager_user)

    with pytest.raises(InsufficientStockError, match="5 unités disponibles, 6 demandées"):
        adjust(product, -6, manager_user)

    adjust(product, -5, manager_user)
    product.refresh_from_db()
    assert product.quantity == 0


@pytest.mark.django_db
def test_adjustment_is_a_signed_delta(manager_user: User) -> None:
    product = stocked(10, manager_user)

    adjust(product, 4, manager_user)
    adjust(product, -3, manager_user)

    product.refresh_from_db()
    assert product.quantity == 11


@pytest.mark.django_db
def test_archived_product_409(manager_user: User) -> None:
    product = stocked(10, manager_user)
    Product.objects.filter(pk=product.pk).update(is_active=False)

    with pytest.raises(ArchivedObjectError, match="archivé"):
        sell(product, 1, manager_user)


@pytest.mark.django_db
def test_quantity_after_stored(manager_user: User) -> None:
    product = ProductFactory()

    assert receive(product, 30, manager_user).quantity_after == 30
    assert sell(product, 12, manager_user).quantity_after == 18
    assert adjust(product, -3, manager_user).quantity_after == 15


@pytest.mark.django_db
def test_occurred_at_kept_and_defaults_to_now(manager_user: User) -> None:
    product = ProductFactory()
    earlier = timezone.now() - timedelta(days=3)

    assert receive(product, 5, manager_user, occurred_at=earlier).occurred_at == earlier
    recent = receive(product, 5, manager_user).occurred_at
    assert abs(recent - timezone.now()) < timedelta(seconds=5)


@pytest.mark.django_db
def test_quantity_equals_sum_of_movements(manager_user: User) -> None:
    """Property: after any sequence of accepted or refused movements, the stock equals
    the sum of the recorded movements and the last ``quantity_after``."""
    rng = random.Random(42)  # noqa: S311 - a reproducible test sequence, not a secret
    product = ProductFactory()
    for _ in range(200):
        kind = rng.choice(["IN", "OUT", "OUT", "ADJUSTMENT"])
        try:
            if kind == "IN":
                receive(product, rng.randint(1, 40), manager_user)
            elif kind == "OUT":
                sell(product, rng.randint(1, 30), manager_user)
            else:
                adjust(product, rng.choice([-1, 1]) * rng.randint(1, 10), manager_user)
        except InsufficientStockError:
            pass
        product.refresh_from_db()
        assert product.quantity == recompute_quantity(product)
        assert product.quantity >= 0
    last = product.movements.order_by("-id").first()  # pyright: ignore[reportAttributeAccessIssue]
    assert last is not None
    assert last.quantity_after == product.quantity


@pytest.mark.django_db
def test_audit_log_written_in_same_transaction(manager_user: User) -> None:
    product = stocked(20, manager_user)

    movement = sell(product, 8, manager_user, comment="Client Boutique Tevragh Zeina")

    entry = AuditLog.objects.get(action=AuditAction.STOCK_MOVEMENT, target_id=movement.pk)
    assert entry.actor == manager_user
    assert entry.target_type == "inventory.stockmovement"
    assert entry.changes["quantity_before"] == 20
    assert entry.changes["quantity_after"] == 12
    assert entry.changes["reason"] == "SALE"
    assert entry.changes["comment"] == "Client Boutique Tevragh Zeina"


# ─── Concurrency (real PostgreSQL transactions) ──────────────────────


@pytest.mark.django_db(transaction=True)
def test_concurrent_outs_never_go_negative() -> None:
    """Five exits of 3 units start together on a stock of 10: the row lock serializes
    them, exactly three pass, the others get 409 and the stock ends at 1, never below."""
    user = UserFactory(role=Role.MANAGER)
    product = stocked(10, user)
    start = threading.Barrier(5)
    outcomes: list[str] = []
    lock = threading.Lock()

    def exit_three() -> None:
        try:
            start.wait()
            sell(product, 3, user)
            result = "ok"
        except InsufficientStockError:
            result = "refused"
        finally:
            connection.close()
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=exit_three) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    product.refresh_from_db()
    assert sorted(outcomes) == ["ok", "ok", "ok", "refused", "refused"]
    assert product.quantity == 1
    assert recompute_quantity(product) == 1
    exits = StockMovement.objects.filter(product=product, movement_type="OUT")
    after = sorted(exits.values_list("quantity_after", flat=True))
    assert after == [1, 4, 7]


@pytest.mark.django_db(transaction=True)
def test_without_the_row_lock_the_race_is_real(monkeypatch: pytest.MonkeyPatch) -> None:
    """Control experiment: the same race without ``select_for_update`` loses updates —
    the lock in ``record_movement`` is what makes the test above pass."""
    user = UserFactory(role=Role.MANAGER)
    # Threshold 0: no stock alert is opened, so only the stock race is observed.
    product = stocked(10, user, min_threshold=0)
    both_read = threading.Barrier(2)
    original_get = Product.objects.get

    class NoLock:
        def get(self, **kwargs: object) -> Product:
            found = original_get(**kwargs)
            both_read.wait(timeout=10)  # both transactions read the same stock
            return found

    monkeypatch.setattr(
        type(Product.objects), "select_for_update", lambda self, *args, **kwargs: NoLock()
    )
    outcomes: list[str] = []

    def exit_seven() -> None:
        try:
            record_movement(
                product_id=product.pk, movement_type="OUT", quantity=7, user=user, reason="SALE"
            )
            outcomes.append("ok")
        except Exception:
            outcomes.append("failed")
        finally:
            connection.close()

    threads = [threading.Thread(target=exit_seven) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    product.refresh_from_db()
    # Both exits believed 10 units were there: 14 units left a stock of 10.
    assert outcomes == ["ok", "ok"]
    assert product.quantity == 3
    assert recompute_quantity(product) == -4
