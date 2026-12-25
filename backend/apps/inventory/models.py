"""Stock movements, purchase orders and stock alerts (``docs/database/erd.md`` § 2.5 to 2.7).

``Product.quantity`` changes only through ``services.record_movement``; a movement is
immutable once written (PostgreSQL trigger ``stockmovement_immutable``). A purchase
order's status is derived from its lines by the services, never typed.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.catalog.models import Product, Supplier


class MovementType(models.TextChoices):
    IN = "IN", "Entrée"
    OUT = "OUT", "Sortie"
    ADJUSTMENT = "ADJUSTMENT", "Ajustement"


class OutReason(models.TextChoices):
    """Why stock left. Demand = ``SALE`` and ``INTERNAL_USE`` (losses and returns are not)."""

    SALE = "SALE", "Vente"
    INTERNAL_USE = "INTERNAL_USE", "Usage interne"
    LOSS = "LOSS", "Perte ou casse"
    RETURN_TO_SUPPLIER = "RETURN_TO_SUPPLIER", "Retour fournisseur"


class StockMovement(models.Model):
    """One entry, exit or adjustment of a product's stock. Never updated, never deleted."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="movements")
    movement_type = models.CharField(max_length=10, choices=MovementType.choices)
    # NULL (not ""): the per-type CHECK constraints of the ERD test `reason IS NULL`.
    reason = models.CharField(  # noqa: DJ001
        max_length=20, choices=OutReason.choices, null=True, blank=True
    )
    quantity = models.IntegerField(
        help_text="> 0 pour une entrée ou une sortie ; delta signé ≠ 0 pour un ajustement."
    )
    quantity_after = models.IntegerField(help_text="Stock du produit juste après l'opération.")
    occurred_at = models.DateTimeField(help_text="Date de l'opération (réception, sortie…).")
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, null=True, blank=True, related_name="movements"
    )
    purchase_order_line = models.ForeignKey(
        "PurchaseOrderLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="receptions",
        help_text="Ligne de commande réceptionnée (entrées uniquement).",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="stock_movements"
    )
    comment = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "mouvement de stock"
        verbose_name_plural = "mouvements de stock"
        constraints = [
            models.CheckConstraint(
                condition=Q(movement_type__in=MovementType.values), name="movement_type_valid"
            ),
            models.CheckConstraint(
                condition=Q(reason__isnull=True) | Q(reason__in=OutReason.values),
                name="movement_reason_valid",
            ),
            models.CheckConstraint(
                condition=~Q(movement_type=MovementType.IN)
                | Q(quantity__gt=0, reason__isnull=True, supplier__isnull=False),
                name="movement_in_valid",
            ),
            models.CheckConstraint(
                condition=~Q(movement_type=MovementType.OUT)
                | Q(quantity__gt=0, reason__isnull=False, supplier__isnull=True),
                name="movement_out_valid",
            ),
            models.CheckConstraint(
                condition=~Q(movement_type=MovementType.ADJUSTMENT)
                | (~Q(quantity=0) & Q(reason__isnull=True, supplier__isnull=True) & ~Q(comment="")),
                name="movement_adjustment_valid",
            ),
            models.CheckConstraint(
                condition=Q(quantity_after__gte=0), name="movement_quantity_after_gte_0"
            ),
            models.CheckConstraint(
                condition=Q(purchase_order_line__isnull=True) | Q(movement_type=MovementType.IN),
                name="movement_po_only_in",
            ),
        ]
        indexes = [
            models.Index(fields=["product", "occurred_at"], name="movement_product_occurred_ix"),
            # Default order of the movement list: newest first, without sorting the table.
            models.Index(fields=["-occurred_at", "-id"], name="movement_occurred_ix"),
            models.Index(fields=["movement_type", "occurred_at"], name="movement_type_occurred_ix"),
            models.Index(fields=["created_by", "occurred_at"], name="movement_user_occurred_ix"),
        ]

    def __str__(self) -> str:
        return f"{self.get_movement_type_display()} de {abs(self.quantity)} · {self.product}"  # pyright: ignore[reportAttributeAccessIssue]


class OrderStatus(models.TextChoices):
    PENDING = "PENDING", "En attente"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED", "Partiellement reçue"
    RECEIVED = "RECEIVED", "Reçue"
    CANCELLED = "CANCELLED", "Annulée"


#: « En cours » : lines still expected (stock position, delete guards, overdue orders).
OPEN_ORDER_STATUSES = (OrderStatus.PENDING, OrderStatus.PARTIALLY_RECEIVED)


class PurchaseOrder(models.Model):
    """A supplier order with one or more lines. Every product on it has the order's
    supplier as main supplier; the status follows the lines (``services``)."""

    number = models.CharField(max_length=20, help_text="CMD-AAAA-NNNN.")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_orders")
    status = models.CharField(
        max_length=20, choices=OrderStatus.choices, default=OrderStatus.PENDING
    )
    ordered_at = models.DateTimeField(
        default=timezone.now, help_text="Début du délai de livraison."
    )
    expected_at = models.DateField(null=True, blank=True, help_text="Livraison prévue.")
    received_at = models.DateTimeField(
        null=True, blank=True, help_text="Réception qui complète la commande."
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchase_orders"
    )
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "commande fournisseur"
        verbose_name_plural = "commandes fournisseurs"
        constraints = [
            models.UniqueConstraint(fields=["number"], name="po_number_unique"),
            models.CheckConstraint(
                condition=Q(status__in=OrderStatus.values), name="po_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(status=OrderStatus.RECEIVED, received_at__isnull=False)
                | (~Q(status=OrderStatus.RECEIVED) & Q(received_at__isnull=True)),
                name="po_received_consistent",
            ),
            models.CheckConstraint(
                condition=Q(status=OrderStatus.CANCELLED, cancelled_at__isnull=False)
                | (~Q(status=OrderStatus.CANCELLED) & Q(cancelled_at__isnull=True)),
                name="po_cancelled_consistent",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "expected_at"], name="po_status_expected_ix"),
            models.Index(fields=["supplier", "ordered_at"], name="po_supplier_ordered_ix"),
        ]

    def __str__(self) -> str:
        return self.number

    @property
    def is_open(self) -> bool:
        return self.status in OPEN_ORDER_STATUSES


class PurchaseOrderLine(models.Model):
    """One product of an order. ``quantity_received`` is the sum of its linked entries;
    ``recommendation`` is the replenishment recommendation it comes from (one line at most
    per recommendation)."""

    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="purchase_order_lines"
    )
    quantity = models.PositiveIntegerField()
    quantity_received = models.PositiveIntegerField(default=0)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2)
    recommendation = models.OneToOneField(
        "analytics.Recommendation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_order_line",
    )

    class Meta:
        verbose_name = "ligne de commande"
        verbose_name_plural = "lignes de commande"
        constraints = [
            models.UniqueConstraint(
                fields=["order", "product"], name="po_line_order_product_unique"
            ),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="po_line_quantity_gt_0"),
            models.CheckConstraint(
                condition=Q(quantity_received__gte=0, quantity_received__lte=F("quantity")),
                name="po_line_received_range",
            ),
            models.CheckConstraint(condition=Q(unit_cost__gte=0), name="po_line_unit_cost_gte_0"),
        ]
        indexes = [models.Index(fields=["product"], name="po_line_product_ix")]

    def __str__(self) -> str:
        return f"{self.order} · {self.product}"

    @property
    def remaining_qty(self) -> int:
        return self.quantity - self.quantity_received


class AlertType(models.TextChoices):
    LOW_STOCK = "LOW_STOCK", "Stock faible"
    OUT_OF_STOCK = "OUT_OF_STOCK", "Rupture de stock"
    CLASS_CHANGE = "CLASS_CHANGE", "Changement de classe"


STOCK_ALERT_TYPES = (AlertType.LOW_STOCK, AlertType.OUT_OF_STOCK)


class Alert(models.Model):
    """A stock alert (opened and resolved by the stock services) or a class change
    (Phase 7, closed by hand). History is kept: a resolved alert stays in the table."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="alerts")
    type = models.CharField(max_length=15, choices=AlertType.choices)
    message = models.CharField(max_length=255)
    context = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_alerts",
        help_text="Vide pour une résolution automatique.",
    )

    class Meta:
        verbose_name = "alerte"
        constraints = [
            models.CheckConstraint(condition=Q(type__in=AlertType.values), name="alert_type_valid"),
            models.UniqueConstraint(
                fields=["product", "type"],
                condition=Q(resolved_at__isnull=True),
                name="alert_one_open_per_type",
            ),
        ]
        indexes = [models.Index(fields=["resolved_at", "created_at"], name="alert_open_ix")]

    def __str__(self) -> str:
        return f"{self.get_type_display()} · {self.product}"  # pyright: ignore[reportAttributeAccessIssue]

    @property
    def is_open(self) -> bool:
        return self.resolved_at is None
