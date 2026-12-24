"""Consistency check run at the end of ``seed_demo_data`` (and by its tests).

Each problem is one French sentence; an empty list means the data is consistent.
"""

from __future__ import annotations

from django.db.models import Count, F, OuterRef, Q, Subquery, Sum, Window
from django.db.models.functions import Coalesce

from apps.catalog.models import Product
from apps.core.models import AuditAction, AuditLog
from apps.inventory.models import (
    STOCK_ALERT_TYPES,
    Alert,
    AlertType,
    MovementType,
    OrderStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    StockMovement,
)
from apps.inventory.selectors import stock_inconsistencies
from apps.inventory.services import DELTA

MAX_LISTED = 5


def _running_stock() -> Window:
    return Window(
        Sum(DELTA),
        partition_by=[F("product_id")],
        order_by=[F("occurred_at").asc(), F("id").asc()],
    )


def check_demo_data() -> list[str]:
    """Stock, orders, alerts and audit log tell the same story."""
    problems: list[str] = []

    for row in stock_inconsistencies()[:MAX_LISTED]:
        problems.append(
            f"{row['reference']} : stock {row['quantity']}, somme des mouvements "
            f"{row['recomputed']}."
        )

    movements = StockMovement.objects.annotate(running=_running_stock())
    negative = movements.filter(running__lt=0).count()
    if negative:
        problems.append(f"{negative} mouvements laissent un stock négatif.")
    mismatched = movements.filter(~Q(quantity_after=F("running"))).count()
    if mismatched:
        problems.append(f"{mismatched} mouvements ont un « stock après » faux.")

    linked = (
        StockMovement.objects.filter(purchase_order_line=OuterRef("pk"))
        .order_by()
        .values("purchase_order_line")
        .annotate(total=Sum("quantity"))
        .values("total")
    )
    lines = PurchaseOrderLine.objects.annotate(linked=Coalesce(Subquery(linked), 0)).exclude(
        quantity_received=F("linked")
    )
    if count := lines.count():
        problems.append(f"{count} lignes de commande ne correspondent pas à leurs entrées.")
    wrong_type = StockMovement.objects.filter(purchase_order_line__isnull=False).exclude(
        movement_type=MovementType.IN
    )
    if count := wrong_type.count():
        problems.append(f"{count} mouvements liés à une commande ne sont pas des entrées.")

    orders = PurchaseOrder.objects.annotate(
        ordered=Sum("lines__quantity"),
        received=Sum("lines__quantity_received"),
        incomplete=Count("lines", filter=Q(lines__quantity_received__lt=F("lines__quantity"))),
    )
    wrong_status = orders.filter(
        Q(status=OrderStatus.PENDING, received__gt=0)
        | Q(status=OrderStatus.PARTIALLY_RECEIVED, received=0)
        | Q(status=OrderStatus.PARTIALLY_RECEIVED, incomplete=0)
        | Q(status=OrderStatus.RECEIVED, incomplete__gt=0)
    )
    if count := wrong_status.count():
        problems.append(f"{count} commandes ont un état qui ne suit pas leurs lignes.")

    open_alerts = {
        (alert.product_id, alert.type)  # pyright: ignore[reportAttributeAccessIssue]
        for alert in Alert.objects.filter(type__in=STOCK_ALERT_TYPES, resolved_at__isnull=True)
    }
    expected: set[tuple[int, str]] = set()
    for product in Product.objects.filter(is_active=True).only("pk", "quantity", "min_threshold"):
        if product.quantity == 0:
            expected.add((product.pk, AlertType.OUT_OF_STOCK))
        elif product.quantity <= product.min_threshold:
            expected.add((product.pk, AlertType.LOW_STOCK))
    if open_alerts != expected:
        problems.append(
            f"Alertes ouvertes incohérentes : {len(expected - open_alerts)} manquantes, "
            f"{len(open_alerts - expected)} en trop."
        )

    audited = AuditLog.objects.filter(action=AuditAction.STOCK_MOVEMENT).count()
    if audited != StockMovement.objects.count():
        problems.append(
            f"{StockMovement.objects.count()} mouvements pour {audited} entrées du journal."
        )
    return problems
