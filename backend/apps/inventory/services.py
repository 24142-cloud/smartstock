"""Stock services (``docs/uml/sequences.md`` § 2).

``record_movement`` is the only code that changes ``Product.quantity``. It runs in one
transaction, locks the product row (``SELECT … FOR UPDATE``) so concurrent movements of
the same product are serialized, refuses a stock that would go below zero, stores
``quantity_after``, re-evaluates the stock alerts and writes the audit log.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.db import transaction
from django.db.models import Case, F, IntegerField, Sum, When
from django.utils import timezone
from rest_framework.request import Request

from apps.catalog.models import Product
from apps.core.exceptions import ArchivedObjectError, DomainError, InsufficientStockError
from apps.core.models import AuditAction
from apps.core.services import jsonable, record_audit
from apps.inventory.models import (
    STOCK_ALERT_TYPES,
    Alert,
    AlertType,
    MovementType,
    OutReason,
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
    request: Request | None = None,
) -> StockMovement:
    """Record one entry, exit or adjustment (``quantity`` is a signed delta for an
    adjustment). Raises ``ArchivedObjectError`` or ``InsufficientStockError`` (409);
    nothing is written then."""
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


def _stock_alert_message(alert_type: str, product: Product) -> str:
    if alert_type == AlertType.OUT_OF_STOCK:
        return "Rupture de stock : plus aucune unité disponible."
    return f"Stock faible : {_units(product.quantity)} pour un seuil de {product.min_threshold}."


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
        message=_stock_alert_message(wanted, product),
        context={"quantity": product.quantity, "min_threshold": product.min_threshold},
        created_at=now,
    )
    return [alert]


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
