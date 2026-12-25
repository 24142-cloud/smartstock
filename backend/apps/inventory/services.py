"""Stock and purchase-order services (``docs/uml/sequences.md`` § 2 and 3).

``record_movement`` is the only code that changes ``Product.quantity``. It runs in one
transaction, locks the product row (``SELECT … FOR UPDATE``) so concurrent movements of
the same product are serialized, refuses a stock that would go below zero, stores
``quantity_after``, re-evaluates the stock alerts and writes the audit log.

Purchase orders: ``create_purchase_order``, ``update_purchase_order``,
``receive_purchase_order`` (one ``IN`` movement per received line, through
``record_movement``, in the same transaction) and ``cancel_purchase_order``. The status is
derived from the lines by ``_derive_status``, never set by hand.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.db.models import Case, F, IntegerField, Sum, When
from django.db.models.functions import Length
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from apps.catalog.models import Product, Supplier
from apps.core.exceptions import ArchivedObjectError, DomainError, InsufficientStockError
from apps.core.models import AuditAction
from apps.core.services import jsonable, record_audit
from apps.inventory.models import (
    STOCK_ALERT_TYPES,
    Alert,
    AlertType,
    MovementType,
    OrderStatus,
    OutReason,
    PurchaseOrder,
    PurchaseOrderLine,
    StockMovement,
)

INITIAL_STOCK_COMMENT = "Stock initial à la création du produit"

#: The signed change of stock of a movement, in SQL.
DELTA = Case(
    When(movement_type=MovementType.OUT, then=-F("quantity")),
    default=F("quantity"),
    output_field=IntegerField(),
)


def _units(count: int) -> str:
    return f"{count} unité" if count == 1 else f"{count} unités"


# ─── Movements ────────────────────────────────────────────────────────


def record_movement(
    *,
    product_id: int,
    movement_type: MovementType | str,
    quantity: int,
    user: Any,
    occurred_at: datetime | None = None,
    reason: OutReason | str | None = None,
    supplier_id: int | None = None,
    comment: str = "",
    purchase_order_line_id: int | None = None,
    request: Request | None = None,
) -> StockMovement:
    """Record one entry, exit or adjustment (``quantity`` is a signed delta for an
    adjustment). Raises ``ArchivedObjectError`` or ``InsufficientStockError`` (409);
    nothing is written then. ``purchase_order_line_id`` links an entry to the order line
    it receives (``receive_purchase_order`` only)."""
    with transaction.atomic():
        product = Product.objects.select_for_update().get(pk=product_id)
        if not product.is_active:
            raise ArchivedObjectError(
                f"Le produit « {product.name} » est archivé : restaurez-le pour enregistrer "
                "un mouvement."
            )
        delta = -quantity if movement_type == MovementType.OUT else quantity
        before = product.quantity
        after = before + delta
        if after < 0:
            raise InsufficientStockError(available=before, requested=-delta)
        if movement_type == MovementType.IN and supplier_id is None:
            supplier_id = product.supplier_id  # pyright: ignore[reportAttributeAccessIssue]

        product.quantity = after
        product.save(update_fields=["quantity", "updated_at"])
        movement = StockMovement.objects.create(
            product=product,
            movement_type=movement_type,
            reason=reason or None,
            quantity=quantity,
            quantity_after=after,
            occurred_at=occurred_at or timezone.now(),
            supplier_id=supplier_id,
            purchase_order_line_id=purchase_order_line_id,
            created_by=user,
            comment=comment,
        )
        evaluate_stock_alerts(product)
        record_audit(
            actor=user,
            action=AuditAction.STOCK_MOVEMENT,
            target=movement,
            changes={
                "product": jsonable(product.pk),
                "movement_type": jsonable(str(movement_type)),
                "reason": jsonable(reason or None),
                "quantity": quantity,
                "quantity_before": before,
                "quantity_after": after,
                "occurred_at": jsonable(movement.occurred_at),
                "supplier": supplier_id,
                "purchase_order_line": purchase_order_line_id,
                "comment": comment,
            },
            request=request,
        )
    return movement


def recompute_quantity(product: Product) -> int:
    """The stock as the sum of the product's movements (must equal ``product.quantity``)."""
    total = product.movements.aggregate(total=Sum(DELTA))["total"]  # pyright: ignore[reportAttributeAccessIssue]
    return int(total or 0)


# ─── Alerts ───────────────────────────────────────────────────────────


def stock_alert_message(alert_type: str, quantity: int, min_threshold: int) -> str:
    """The text of a ``LOW_STOCK`` or ``OUT_OF_STOCK`` alert."""
    if alert_type == AlertType.OUT_OF_STOCK:
        return "Rupture de stock : plus aucune unité disponible."
    return f"Stock faible : {_units(quantity)} pour un seuil de {min_threshold}."


def evaluate_stock_alerts(product: Product) -> list[Alert]:
    """Open the stock alert the product's level calls for and resolve the others.

    ``OUT_OF_STOCK`` at 0, ``LOW_STOCK`` from 1 to the threshold, none above. An archived
    product has no open stock alert. Call it inside the transaction that holds the
    product's row lock; the partial unique index ``alert_one_open_per_type`` is the last
    guard. Returns the alerts opened.
    """
    wanted: str | None = None
    if product.is_active:
        if product.quantity == 0:
            wanted = AlertType.OUT_OF_STOCK
        elif product.quantity <= product.min_threshold:
            wanted = AlertType.LOW_STOCK

    now = timezone.now()
    open_alerts = Alert.objects.filter(
        product=product, type__in=STOCK_ALERT_TYPES, resolved_at__isnull=True
    )
    open_alerts.exclude(type=wanted).update(resolved_at=now, resolved_by=None)
    if wanted is None or open_alerts.filter(type=wanted).exists():
        return []
    alert = Alert.objects.create(
        product=product,
        type=wanted,
        message=stock_alert_message(wanted, product.quantity, product.min_threshold),
        context={"quantity": product.quantity, "min_threshold": product.min_threshold},
        created_at=now,
    )
    return [alert]


def raise_class_change_alert(*, product_id: int, message: str, context: dict[str, Any]) -> Alert:
    """Open the ``CLASS_CHANGE`` alert of a product, or refresh the one still open (one
    open alert per type and product). Closed by hand (``resolve_alert``)."""
    alert = Alert.objects.filter(
        product_id=product_id, type=AlertType.CLASS_CHANGE, resolved_at__isnull=True
    ).first()
    if alert is None:
        return Alert.objects.create(
            product_id=product_id, type=AlertType.CLASS_CHANGE, message=message, context=context
        )
    alert.message = message
    alert.context = context
    alert.save(update_fields=["message", "context"])
    return alert


def resolve_alert(*, alert_id: int, user: Any, request: Request | None = None) -> Alert:
    """Close a ``CLASS_CHANGE`` alert by hand. Stock alerts close themselves (409)."""
    with transaction.atomic():
        alert = Alert.objects.select_for_update().select_related("product").get(pk=alert_id)
        if alert.resolved_at is not None:
            raise DomainError("Cette alerte est déjà résolue.")
        if alert.type in STOCK_ALERT_TYPES:
            raise DomainError(
                "Une alerte de stock se résout d'elle-même dès que le stock repasse au-dessus "
                "du seuil : enregistrez une entrée."
            )
        alert.resolved_at = timezone.now()
        alert.resolved_by = user
        alert.save(update_fields=["resolved_at", "resolved_by"])
        record_audit(
            actor=user,
            action=AuditAction.ALERT_RESOLVE,
            target=alert,
            changes={"resolved_at": [None, jsonable(alert.resolved_at)]},
            request=request,
        )
    return alert


# ─── Purchase orders ──────────────────────────────────────────────────

#: Key of the transaction-level advisory lock that serializes order numbering.
ORDER_NUMBER_LOCK = 4_202_612
# The largest total the order fields hold (14 digits, 2 decimals): a larger one could not
# be shown in the list.
MAX_ORDER_TOTAL = Decimal("999999999999.99")


@dataclass(frozen=True)
class LineInput:
    """One line of an order as the user entered it (``unit_cost`` ``None`` = the product's
    unit price)."""

    product: Product
    quantity: int
    unit_cost: Decimal | None = None
    #: The replenishment recommendation the line comes from (``create-orders``).
    recommendation_id: int | None = None


def _next_order_number(year: int) -> str:
    """``CMD-AAAA-NNNN``, an annual sequence. Call inside a transaction: the advisory lock
    makes concurrent creations wait for each other's number."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [ORDER_NUMBER_LOCK])
    prefix = f"CMD-{year}-"
    last = (
        PurchaseOrder.objects.filter(number__startswith=prefix)
        # By length first: as text, « CMD-2026-9999 » sorts after « CMD-2026-10000 ».
        .order_by(Length("number").desc(), "-number")
        .values_list("number", flat=True)
        .first()
    )
    following = int(last.removeprefix(prefix)) + 1 if last else 1
    return f"{prefix}{following:04d}"


def default_expected_date(supplier: Supplier) -> date:
    """Today + the supplier's effective lead time (measured, else declared), rounded up."""
    from apps.inventory.selectors import lead_time_stats

    days = lead_time_stats(supplier)["effective_days"]
    return timezone.localdate() + timedelta(days=math.ceil(days))


def _check_lines(supplier: Supplier, lines: list[LineInput]) -> None:
    """400 on the line at fault: product of another supplier, product twice. 409 for an
    archived product."""
    errors: dict[str, dict[str, list[str]]] = {}
    seen: dict[int, int] = {}
    for index, line in enumerate(lines):
        product = line.product
        if product.pk in seen:
            errors[str(index)] = {
                "product": [
                    f"Ce produit figure déjà sur la commande (ligne {seen[product.pk] + 1})."
                ]
            }
        elif product.supplier_id != supplier.pk:  # pyright: ignore[reportAttributeAccessIssue]
            errors[str(index)] = {"product": [f"Ce produit n'est pas fourni par {supplier.name}."]}
        seen.setdefault(product.pk, index)
    if errors:
        raise ValidationError({"lines": errors})
    total = sum(
        (
            line.quantity * (line.product.unit_price if line.unit_cost is None else line.unit_cost)
            for line in lines
        ),
        Decimal(0),
    )
    if total > MAX_ORDER_TOTAL:
        raise ValidationError(
            {"lines": ["Le total de la commande dépasse 999 999 999 999,99 : scindez-la."]}
        )
    for line in lines:
        if not line.product.is_active:
            raise ArchivedObjectError(
                f"Le produit « {line.product.name} » est archivé : retirez-le de la commande "
                "ou restaurez-le."
            )


def _create_lines(order: PurchaseOrder, lines: list[LineInput]) -> list[PurchaseOrderLine]:
    return PurchaseOrderLine.objects.bulk_create(
        PurchaseOrderLine(
            order=order,
            product=line.product,
            quantity=line.quantity,
            unit_cost=line.product.unit_price if line.unit_cost is None else line.unit_cost,
            recommendation_id=line.recommendation_id,
        )
        for line in lines
    )


def _lines_snapshot(order: PurchaseOrder) -> list[dict[str, Any]]:
    return [
        {
            "product": line.product_id,  # pyright: ignore[reportAttributeAccessIssue]
            "quantity": line.quantity,
            "quantity_received": line.quantity_received,
            "unit_cost": jsonable(line.unit_cost),
        }
        for line in order.lines.order_by("id")  # pyright: ignore[reportAttributeAccessIssue]
    ]


def create_purchase_order(
    *,
    supplier: Supplier,
    lines: list[LineInput],
    user: Any,
    expected_at: date | None = None,
    notes: str = "",
    request: Request | None = None,
) -> PurchaseOrder:
    """Create a ``PENDING`` order with its lines. ``expected_at`` defaults to today + the
    supplier's effective lead time; ``unit_cost`` to the product's unit price."""
    if not supplier.is_active:
        raise ArchivedObjectError(
            f"Le fournisseur « {supplier.name} » est archivé : restaurez-le pour le commander."
        )
    _check_lines(supplier, lines)
    with transaction.atomic():
        order = PurchaseOrder.objects.create(
            number=_next_order_number(timezone.localdate().year),
            supplier=supplier,
            expected_at=expected_at or default_expected_date(supplier),
            created_by=user,
            notes=notes,
        )
        _create_lines(order, lines)
        record_audit(
            actor=user,
            action=AuditAction.CREATE,
            target=order,
            changes={
                "number": [None, order.number],
                "supplier": [None, supplier.pk],
                "expected_at": [None, jsonable(order.expected_at)],
                "notes": [None, notes],
                "lines": [None, _lines_snapshot(order)],
            },
            request=request,
        )
    return order


def _locked_order(order_id: int) -> PurchaseOrder:
    return PurchaseOrder.objects.select_for_update().select_related("supplier").get(pk=order_id)


def update_purchase_order(
    *,
    order_id: int,
    user: Any,
    expected_at: date | None = None,
    notes: str | None = None,
    lines: list[LineInput] | None = None,
    request: Request | None = None,
) -> PurchaseOrder:
    """Change the expected date, the notes, or replace every line (``PENDING`` only)."""
    with transaction.atomic():
        order = _locked_order(order_id)
        if not order.is_open:
            raise DomainError(
                "Cette commande est déjà réceptionnée ou annulée : elle ne se modifie plus."
            )
        if lines is not None and order.status != OrderStatus.PENDING:
            raise DomainError(
                "Les lignes ne se modifient plus après une première réception : annulez la "
                "commande et créez-en une nouvelle si besoin.",
                field="lines",
            )
        changes: dict[str, Any] = {}
        if expected_at is not None and expected_at != order.expected_at:
            changes["expected_at"] = [jsonable(order.expected_at), jsonable(expected_at)]
            order.expected_at = expected_at
        if notes is not None and notes != order.notes:
            changes["notes"] = [order.notes, notes]
            order.notes = notes
        if lines is not None:
            _check_lines(order.supplier, lines)
            before = _lines_snapshot(order)
            order.lines.all().delete()  # pyright: ignore[reportAttributeAccessIssue]
            _create_lines(order, lines)
            after = _lines_snapshot(order)
            if after != before:
                changes["lines"] = [before, after]
        if not changes:
            return order
        order.save()
        record_audit(
            actor=user, action=AuditAction.UPDATE, target=order, changes=changes, request=request
        )
    return order


def _derive_status(lines: list[PurchaseOrderLine]) -> str:
    """``RECEIVED`` when every line is complete, ``PARTIALLY_RECEIVED`` when at least one
    unit arrived, else ``PENDING``."""
    if all(line.quantity_received == line.quantity for line in lines):
        return OrderStatus.RECEIVED
    if any(line.quantity_received for line in lines):
        return OrderStatus.PARTIALLY_RECEIVED
    return OrderStatus.PENDING


def receive_purchase_order(
    *,
    order_id: int,
    lines: list[tuple[int, int]],
    user: Any,
    received_at: datetime | None = None,
    comment: str = "",
    request: Request | None = None,
) -> PurchaseOrder:
    """Receive ``(line id, quantity)`` pairs (0 = not received now). Each received line
    becomes an ``IN`` movement linked to it; the status follows; ``received_at`` is set
    when the last line is complete. All or nothing."""
    received_at = received_at or timezone.now()
    with transaction.atomic():
        order = _locked_order(order_id)
        if not order.is_open:
            raise DomainError("Cette commande est déjà réceptionnée ou annulée.")
        # At the minute: the form's time field has no seconds, and a reception may follow
        # its order within the same minute.
        if received_at < order.ordered_at.replace(second=0, microsecond=0):
            raise ValidationError(
                {"received_at": ["La réception ne peut pas précéder la date de commande."]}
            )
        order_lines = {
            line.pk: line
            for line in order.lines.select_for_update().select_related("product")  # pyright: ignore[reportAttributeAccessIssue]
        }
        errors: dict[str, dict[str, list[str]]] = {}
        seen: set[int] = set()
        for index, (line_id, quantity) in enumerate(lines):
            line = order_lines.get(line_id)
            if line is None:
                errors[str(index)] = {"line": ["Cette ligne n'appartient pas à cette commande."]}
            elif line_id in seen:
                errors[str(index)] = {"line": ["Cette ligne figure deux fois dans la réception."]}
            elif quantity > line.remaining_qty:
                errors[str(index)] = {
                    "quantity": [f"Reste à recevoir : {_units(line.remaining_qty)}."]
                }
            seen.add(line_id)
        if errors:
            raise ValidationError({"lines": errors})

        received: dict[str, int] = {}
        default_comment = f"Réception de la commande {order.number}"
        for line_id, quantity in lines:
            if quantity <= 0:
                continue
            line = order_lines[line_id]
            record_movement(
                product_id=line.product_id,  # pyright: ignore[reportAttributeAccessIssue]
                movement_type=MovementType.IN,
                quantity=quantity,
                user=user,
                occurred_at=received_at,
                supplier_id=order.supplier_id,  # pyright: ignore[reportAttributeAccessIssue]
                comment=comment or default_comment,
                purchase_order_line_id=line.pk,
                request=request,
            )
            line.quantity_received += quantity
            line.save(update_fields=["quantity_received"])
            received[str(line.pk)] = quantity

        before = order.status
        order.status = _derive_status(list(order_lines.values()))
        if order.status == OrderStatus.RECEIVED:
            order.received_at = received_at
        order.save(update_fields=["status", "received_at", "updated_at"])
        record_audit(
            actor=user,
            action=AuditAction.PO_RECEIVE,
            target=order,
            changes={
                "lines": received,
                "status": [before, order.status],
                "received_at": jsonable(received_at),
            },
            request=request,
        )
    return order


def cancel_purchase_order(
    *, order_id: int, reason: str, user: Any, request: Request | None = None
) -> PurchaseOrder:
    """Cancel an open order. For a partially received order the remaining quantities are
    cancelled; what was received stays in stock. The reason is added to the notes."""
    with transaction.atomic():
        order = _locked_order(order_id)
        if order.status == OrderStatus.RECEIVED:
            raise DomainError("Cette commande est entièrement reçue : elle ne s'annule plus.")
        if order.status == OrderStatus.CANCELLED:
            raise DomainError("Cette commande est déjà annulée.")
        remaining = {
            str(line.pk): line.remaining_qty
            for line in order.lines.all()  # pyright: ignore[reportAttributeAccessIssue]
        }
        before = order.status
        order.status = OrderStatus.CANCELLED
        order.cancelled_at = timezone.now()
        note = f"Annulation : {reason}"
        order.notes = f"{order.notes}\n{note}" if order.notes else note
        order.save(update_fields=["status", "cancelled_at", "notes", "updated_at"])
        record_audit(
            actor=user,
            action=AuditAction.PO_CANCEL,
            target=order,
            changes={
                "status": [before, OrderStatus.CANCELLED],
                "reason": reason,
                "cancelled_quantities": remaining,
            },
            request=request,
        )
    return order
