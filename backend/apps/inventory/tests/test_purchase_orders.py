"""Purchase-order services (``sequences.md`` § 3, ``erd.md`` § 2.6): numbering, line
rules, reception per line, derived status, edits, cancellation, lead times."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
import time_machine
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.catalog.models import Product, Supplier
from apps.catalog.services import delete_product, delete_supplier
from apps.catalog.tests.factories import ProductFactory, SupplierFactory
from apps.core.exceptions import ArchivedObjectError, DomainError
from apps.core.models import AuditAction, AuditLog
from apps.inventory.models import Alert, AlertType, OrderStatus, PurchaseOrder, StockMovement
from apps.inventory.selectors import lead_time_stats, quantity_on_order
from apps.inventory.services import (
    LineInput,
    cancel_purchase_order,
    create_purchase_order,
    receive_purchase_order,
    recompute_quantity,
    update_purchase_order,
)
from apps.inventory.tests.helpers import order

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.get_fixed_timezone(0))


@pytest.fixture
def supplier() -> Supplier:
    return SupplierFactory(name="Sahel Distribution", lead_time_days=7)


@pytest.fixture
def rice(supplier: Supplier) -> Product:
    return ProductFactory(name="Riz parfumé 5 kg", supplier=supplier, unit_price=Decimal("410"))


@pytest.fixture
def oil(supplier: Supplier) -> Product:
    return ProductFactory(name="Huile végétale 5 L", supplier=supplier, unit_price=Decimal("405"))


def _lines(po: PurchaseOrder) -> dict[str, tuple[int, int]]:
    return {
        line.product.name: (line.quantity, line.quantity_received)
        for line in po.lines.select_related("product")  # pyright: ignore[reportAttributeAccessIssue]
    }


def _line_id(po: PurchaseOrder, product: Product) -> int:
    return po.lines.get(product=product).pk  # pyright: ignore[reportAttributeAccessIssue]


# ─── Create ───────────────────────────────────────────────────────────


@time_machine.travel(NOW, tick=False)
def test_create_numbers_orders_per_year_and_fills_defaults(
    supplier: Supplier, rice: Product, oil: Product, manager_user: User
) -> None:
    first = order(supplier, [(rice, 200), (oil, 60)], manager_user)
    second = order(supplier, [(rice, 10)], manager_user)

    assert (first.number, second.number) == ("CMD-2026-0001", "CMD-2026-0002")
    assert first.status == OrderStatus.PENDING
    assert first.expected_at == date(2026, 12, 29)  # today + declared 7 days
    assert {line.unit_cost for line in first.lines.all()} == {Decimal("410"), Decimal("405")}  # pyright: ignore[reportAttributeAccessIssue]
    entry = AuditLog.objects.get(action=AuditAction.CREATE, target_id=first.pk)
    assert entry.changes["number"] == [None, "CMD-2026-0001"]
    assert len(entry.changes["lines"][1]) == 2

    with time_machine.travel(datetime(2027, 1, 2, 9, 0, tzinfo=timezone.get_fixed_timezone(0))):
        assert order(supplier, [(rice, 5)], manager_user).number == "CMD-2027-0001"


@time_machine.travel(NOW, tick=False)
def test_create_continues_after_the_highest_number(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 1)], manager_user)
    PurchaseOrder.objects.filter(pk=po.pk).update(number="CMD-2026-0041")

    assert order(supplier, [(rice, 1)], manager_user).number == "CMD-2026-0042"


def test_create_keeps_the_given_cost_and_date(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    expected = timezone.localdate() + timedelta(days=3)
    po = create_purchase_order(
        supplier=supplier,
        lines=[LineInput(product=rice, quantity=20, unit_cost=Decimal("399.50"))],
        user=manager_user,
        expected_at=expected,
        notes="Livraison au dépôt de Ksar",
    )

    line = po.lines.get()  # pyright: ignore[reportAttributeAccessIssue]
    assert (line.unit_cost, po.expected_at, po.notes) == (
        Decimal("399.50"),
        expected,
        "Livraison au dépôt de Ksar",
    )


def test_product_of_another_supplier_is_refused(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    other = ProductFactory(name="Thé vert 500 g")

    with pytest.raises(ValidationError) as error:
        order(supplier, [(rice, 5), (other, 3)], manager_user)

    assert error.value.detail == {
        "lines": {"1": {"product": ["Ce produit n'est pas fourni par Sahel Distribution."]}}
    }
    assert not PurchaseOrder.objects.exists()


def test_duplicate_product_is_refused(
    supplier: Supplier, rice: Product, oil: Product, manager_user: User
) -> None:
    with pytest.raises(ValidationError) as error:
        order(supplier, [(rice, 5), (oil, 2), (rice, 3)], manager_user)

    assert error.value.detail == {
        "lines": {"2": {"product": ["Ce produit figure déjà sur la commande (ligne 1)."]}}
    }


def test_archived_product_or_supplier_is_refused(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    Product.objects.filter(pk=rice.pk).update(is_active=False)
    rice.refresh_from_db()
    with pytest.raises(ArchivedObjectError, match="Riz parfumé 5 kg"):
        order(supplier, [(rice, 5)], manager_user)

    Supplier.objects.filter(pk=supplier.pk).update(is_active=False)
    supplier.refresh_from_db()
    with pytest.raises(ArchivedObjectError, match="Sahel Distribution"):
        order(supplier, [(rice, 5)], manager_user)


# ─── Receive ──────────────────────────────────────────────────────────


def test_partial_then_full_reception(
    supplier: Supplier, rice: Product, oil: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 200), (oil, 60)], manager_user)
    PurchaseOrder.objects.filter(pk=po.pk).update(ordered_at=timezone.now() - timedelta(days=6))

    receive_purchase_order(order_id=po.pk, lines=[(_line_id(po, rice), 120)], user=manager_user)
    po.refresh_from_db()
    rice.refresh_from_db()
    assert po.status == OrderStatus.PARTIALLY_RECEIVED
    assert po.received_at is None
    assert rice.quantity == 120
    assert _lines(po) == {"Riz parfumé 5 kg": (200, 120), "Huile végétale 5 L": (60, 0)}
    entry = StockMovement.objects.get(product=rice)
    assert entry.purchase_order_line_id == _line_id(po, rice)  # pyright: ignore[reportAttributeAccessIssue]
    assert entry.supplier_id == supplier.pk  # pyright: ignore[reportAttributeAccessIssue]
    assert entry.comment == f"Réception de la commande {po.number}"

    done_at = timezone.now() - timedelta(hours=2)
    receive_purchase_order(
        order_id=po.pk,
        lines=[(_line_id(po, rice), 80), (_line_id(po, oil), 60)],
        user=manager_user,
        received_at=done_at,
    )
    po.refresh_from_db()
    assert po.status == OrderStatus.RECEIVED
    assert po.received_at == done_at
    assert quantity_on_order(rice) == 0
    for product, expected in ((rice, 200), (oil, 60)):
        product.refresh_from_db()
        assert product.quantity == expected == recompute_quantity(product)
    audit = AuditLog.objects.filter(action=AuditAction.PO_RECEIVE, target_id=po.pk)
    assert [entry.changes["status"] for entry in audit.order_by("id")] == [
        ["PENDING", "PARTIALLY_RECEIVED"],
        ["PARTIALLY_RECEIVED", "RECEIVED"],
    ]


def test_reception_resolves_the_stock_alert(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    Alert.objects.create(product=rice, type=AlertType.OUT_OF_STOCK, message="Rupture")
    po = order(supplier, [(rice, 50)], manager_user)

    receive_purchase_order(order_id=po.pk, lines=[(_line_id(po, rice), 50)], user=manager_user)

    assert not Alert.objects.filter(product=rice, resolved_at__isnull=True).exists()


def test_over_reception_is_refused_and_nothing_is_saved(
    supplier: Supplier, rice: Product, oil: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 200), (oil, 60)], manager_user)
    receive_purchase_order(order_id=po.pk, lines=[(_line_id(po, rice), 150)], user=manager_user)

    with pytest.raises(ValidationError) as error:
        receive_purchase_order(
            order_id=po.pk,
            lines=[(_line_id(po, oil), 10), (_line_id(po, rice), 51)],
            user=manager_user,
        )

    assert error.value.detail == {"lines": {"1": {"quantity": ["Reste à recevoir : 50 unités."]}}}
    oil.refresh_from_db()
    assert oil.quantity == 0
    assert _lines(PurchaseOrder.objects.get(pk=po.pk))["Huile végétale 5 L"] == (60, 0)


def test_line_of_another_order_is_refused(
    supplier: Supplier, rice: Product, oil: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 10)], manager_user)
    other = order(supplier, [(oil, 10)], manager_user)

    with pytest.raises(ValidationError) as error:
        receive_purchase_order(order_id=po.pk, lines=[(_line_id(other, oil), 5)], user=manager_user)

    assert error.value.detail == {
        "lines": {"0": {"line": ["Cette ligne n'appartient pas à cette commande."]}}
    }


def test_reception_before_the_order_date_is_refused(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 10)], manager_user)

    with pytest.raises(ValidationError, match="précéder"):
        receive_purchase_order(
            order_id=po.pk,
            lines=[(_line_id(po, rice), 5)],
            user=manager_user,
            received_at=po.ordered_at - timedelta(minutes=1),
        )


@pytest.mark.parametrize("closed", ["received", "cancelled"])
def test_closed_order_cannot_be_received(
    closed: str, supplier: Supplier, rice: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 10)], manager_user)
    line = _line_id(po, rice)
    if closed == "received":
        receive_purchase_order(order_id=po.pk, lines=[(line, 10)], user=manager_user)
    else:
        cancel_purchase_order(order_id=po.pk, reason="Erreur de saisie", user=manager_user)

    with pytest.raises(DomainError, match="déjà réceptionnée ou annulée"):
        receive_purchase_order(order_id=po.pk, lines=[(line, 1)], user=manager_user)


# ─── Edit ─────────────────────────────────────────────────────────────


def test_lines_are_replaced_while_pending(
    supplier: Supplier, rice: Product, oil: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 200)], manager_user)

    update_purchase_order(
        order_id=po.pk,
        user=manager_user,
        lines=[LineInput(product=oil, quantity=40), LineInput(product=rice, quantity=150)],
        notes="Quantités revues avec le fournisseur",
    )

    po.refresh_from_db()
    assert _lines(po) == {"Huile végétale 5 L": (40, 0), "Riz parfumé 5 kg": (150, 0)}
    entry = AuditLog.objects.get(action=AuditAction.UPDATE, target_id=po.pk)
    assert set(entry.changes) == {"lines", "notes"}


def test_lines_cannot_change_after_a_first_reception(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 200)], manager_user)
    receive_purchase_order(order_id=po.pk, lines=[(_line_id(po, rice), 1)], user=manager_user)

    with pytest.raises(DomainError, match="première réception") as error:
        update_purchase_order(
            order_id=po.pk, user=manager_user, lines=[LineInput(product=rice, quantity=300)]
        )
    assert error.value.field == "lines"

    # The expected date and the notes still change while the order is open.
    later = timezone.localdate() + timedelta(days=4)
    update_purchase_order(order_id=po.pk, user=manager_user, expected_at=later, notes="Relancé")
    po.refresh_from_db()
    assert (po.expected_at, po.notes) == (later, "Relancé")


def test_closed_order_cannot_be_edited(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 5)], manager_user)
    cancel_purchase_order(order_id=po.pk, reason="Doublon", user=manager_user)

    with pytest.raises(DomainError, match="ne se modifie plus"):
        update_purchase_order(order_id=po.pk, user=manager_user, notes="Trop tard")


# ─── Cancel ───────────────────────────────────────────────────────────


def test_cancel_a_pending_order(supplier: Supplier, rice: Product, manager_user: User) -> None:
    po = order(supplier, [(rice, 20)], manager_user, notes="Urgent")

    cancel_purchase_order(order_id=po.pk, reason="Fournisseur en rupture", user=manager_user)

    po.refresh_from_db()
    assert po.status == OrderStatus.CANCELLED
    assert po.cancelled_at is not None
    assert po.notes == "Urgent\nAnnulation : Fournisseur en rupture"
    assert quantity_on_order(rice) == 0
    entry = AuditLog.objects.get(action=AuditAction.PO_CANCEL, target_id=po.pk)
    assert entry.changes["status"] == ["PENDING", "CANCELLED"]


def test_cancel_after_a_partial_reception_keeps_what_was_received(
    supplier: Supplier, rice: Product, oil: Product, manager_user: User
) -> None:
    po = order(supplier, [(rice, 200), (oil, 60)], manager_user)
    receive_purchase_order(order_id=po.pk, lines=[(_line_id(po, rice), 120)], user=manager_user)

    cancel_purchase_order(order_id=po.pk, reason="Reste livré trop tard", user=manager_user)

    po.refresh_from_db()
    rice.refresh_from_db()
    assert po.status == OrderStatus.CANCELLED
    assert po.received_at is None
    assert rice.quantity == 120
    assert quantity_on_order(rice) == quantity_on_order(oil) == 0
    entry = AuditLog.objects.get(action=AuditAction.PO_CANCEL, target_id=po.pk)
    assert sorted(entry.changes["cancelled_quantities"].values()) == [60, 80]


def test_received_or_cancelled_order_cannot_be_cancelled(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    received = order(supplier, [(rice, 5)], manager_user)
    receive_purchase_order(
        order_id=received.pk, lines=[(_line_id(received, rice), 5)], user=manager_user
    )
    with pytest.raises(DomainError, match="entièrement reçue"):
        cancel_purchase_order(order_id=received.pk, reason="x", user=manager_user)

    cancelled = order(supplier, [(rice, 5)], manager_user)
    cancel_purchase_order(order_id=cancelled.pk, reason="Doublon", user=manager_user)
    with pytest.raises(DomainError, match="déjà annulée"):
        cancel_purchase_order(order_id=cancelled.pk, reason="x", user=manager_user)


# ─── Quantity on order, delete guards ─────────────────────────────────


def test_quantity_on_order_counts_open_orders_only(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    pending = order(supplier, [(rice, 100)], manager_user)
    partial = order(supplier, [(rice, 50)], manager_user)
    receive_purchase_order(
        order_id=partial.pk, lines=[(_line_id(partial, rice), 20)], user=manager_user
    )
    cancelled = order(supplier, [(rice, 70)], manager_user)
    cancel_purchase_order(order_id=cancelled.pk, reason="Doublon", user=manager_user)

    assert quantity_on_order(rice) == 100 + 30
    assert pending.status == OrderStatus.PENDING


def test_product_or_supplier_on_an_open_order_cannot_be_deleted(
    supplier: Supplier, rice: Product, admin_user: User
) -> None:
    po = order(supplier, [(rice, 10)], admin_user)

    with pytest.raises(DomainError, match=f"commande en cours {po.number}"):
        delete_product(actor=admin_user, product=rice, request=None)  # pyright: ignore[reportArgumentType]
    with pytest.raises(DomainError, match="1 commande est en cours"):
        delete_supplier(actor=admin_user, supplier=supplier, request=None)  # pyright: ignore[reportArgumentType]

    cancel_purchase_order(order_id=po.pk, reason="Doublon", user=admin_user)
    assert delete_product(actor=admin_user, product=rice, request=None).archived  # pyright: ignore[reportArgumentType]


# ─── Lead time ────────────────────────────────────────────────────────


def _received_order(
    supplier: Supplier, product: Product, user: User, ordered: datetime, days: float, expected: date
) -> None:
    po = order(supplier, [(product, 1)], user)
    PurchaseOrder.objects.filter(pk=po.pk).update(
        ordered_at=ordered,
        expected_at=expected,
        status=OrderStatus.RECEIVED,
        received_at=ordered + timedelta(days=days),
    )


@time_machine.travel(NOW, tick=False)
def test_lead_time_stats_with_known_values(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    base = datetime(2026, 9, 1, 9, 0, tzinfo=timezone.get_fixed_timezone(0))
    # Delays 5, 8 and 11 days: mean 8, sample standard deviation 3; one late.
    for days, offset in ((5, 0), (8, 31), (11, 61)):
        ordered = base + timedelta(days=offset)
        _received_order(
            supplier, rice, manager_user, ordered, days, (ordered + timedelta(days=9)).date()
        )
    order(supplier, [(rice, 4)], manager_user)  # pending

    stats = lead_time_stats(supplier, months=6)

    assert stats["measured"] == {
        "mean_days": 8.0,
        "std_days": 3.0,
        "min_days": 5.0,
        "max_days": 11.0,
        "sample_size": 3,
    }
    assert (stats["source"], stats["effective_days"]) == ("HISTORY", 8.0)
    assert stats["on_time_rate"] == "0.667"
    assert (stats["orders_received"], stats["orders_pending"]) == (3, 1)
    assert stats["period_start"] == date(2026, 7, 1)
    by_month = {row["month"]: (row["mean_days"], row["orders"]) for row in stats["monthly"]}
    assert by_month["2026-09"] == (5.0, 1)
    assert by_month["2026-10"] == (8.0, 1)
    assert by_month["2026-11"] == (11.0, 1)
    assert by_month["2026-07"] == (None, 0)
    assert len(stats["monthly"]) == 6


@time_machine.travel(NOW, tick=False)
def test_lead_time_falls_back_to_the_declared_delay(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    ordered = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.get_fixed_timezone(0))
    _received_order(supplier, rice, manager_user, ordered, 12, ordered.date())
    _received_order(supplier, rice, manager_user, ordered, 14, ordered.date())

    stats = lead_time_stats(supplier)

    assert (stats["source"], stats["effective_days"]) == ("DECLARED", 7.0)
    assert stats["measured"]["mean_days"] == 13.0
    assert stats["on_time_rate"] == "0.000"


def test_lead_time_without_any_order(supplier: Supplier) -> None:
    stats = lead_time_stats(supplier)

    assert stats["measured"] == {
        "mean_days": None,
        "std_days": None,
        "min_days": None,
        "max_days": None,
        "sample_size": 0,
    }
    assert (stats["on_time_rate"], stats["received_value"]) == (None, "0.00")


@time_machine.travel(NOW, tick=False)
def test_measured_lead_time_sets_the_default_expected_date(
    supplier: Supplier, rice: Product, manager_user: User
) -> None:
    ordered = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.get_fixed_timezone(0))
    for days in (9.5, 10, 10.5):
        _received_order(supplier, rice, manager_user, ordered, days, ordered.date())

    assert order(supplier, [(rice, 1)], manager_user).expected_at == date(2027, 1, 1)


def test_numbering_goes_past_9999(supplier: Supplier, rice: Product, admin_user: User) -> None:
    year = timezone.localdate().year
    first = order(supplier, [(rice, 1)], admin_user)
    PurchaseOrder.objects.filter(pk=first.pk).update(number=f"CMD-{year}-9999")

    following = order(supplier, [(rice, 1)], admin_user)
    after = order(supplier, [(rice, 1)], admin_user)

    assert (following.number, after.number) == (f"CMD-{year}-10000", f"CMD-{year}-10001")


def test_an_order_total_too_large_to_show_is_refused(
    supplier: Supplier, rice: Product, admin_user: User
) -> None:
    Product.objects.filter(pk=rice.pk).update(unit_price=Decimal("9999999999.99"))
    rice.refresh_from_db()

    with pytest.raises(ValidationError) as error:
        create_purchase_order(
            supplier=supplier, lines=[LineInput(rice, 1_000_000)], user=admin_user
        )

    assert "dépasse" in str(error.value.detail["lines"][0])  # pyright: ignore[reportIndexIssue, reportCallIssue, reportArgumentType]
    assert not PurchaseOrder.objects.exists()


def test_a_reception_may_follow_its_order_in_the_same_minute(
    supplier: Supplier, rice: Product, admin_user: User
) -> None:
    ordered = timezone.now().replace(second=23, microsecond=0) - timedelta(minutes=5)
    po = order(supplier, [(rice, 4)], admin_user)
    PurchaseOrder.objects.filter(pk=po.pk).update(ordered_at=ordered)
    line = po.lines.get().pk  # pyright: ignore[reportAttributeAccessIssue]

    # The form sends minutes only: 10:00:00 for an order placed at 10:00:23.
    received = receive_purchase_order(
        order_id=po.pk, lines=[(line, 4)], user=admin_user, received_at=ordered.replace(second=0)
    )

    assert received.status == OrderStatus.RECEIVED
    with pytest.raises(ValidationError):
        receive_purchase_order(
            order_id=order(supplier, [(rice, 1)], admin_user).pk,
            lines=[(0, 1)],
            user=admin_user,
            received_at=ordered - timedelta(days=1),
        )
