"""Serializers of stock movements, purchase orders, alerts and notifications
(``endpoints.md`` § 5, 7, 8, 9 and 13).

French messages throughout. Input serializers only validate the shape of a request
(types, required fields, date windows); the business rules (archived product,
insufficient stock, product of another supplier, order status) belong to the services.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.catalog.models import Product, StockStatus, Supplier, stock_status_of
from apps.inventory.models import (
    Alert,
    AlertType,
    MovementType,
    OrderStatus,
    OutReason,
    PurchaseOrder,
    PurchaseOrderLine,
    StockMovement,
)

#: A movement may be entered late, but at most this far back (decision 2026-12-22).
MAX_BACKDATE = timedelta(days=7)
#: Clock difference tolerated between the browser and the server.
FUTURE_TOLERANCE = timedelta(minutes=5)
#: Largest quantity of a movement (an adjustment's delta in absolute value) or an order line.
MAX_LINE_QUANTITY = 1_000_000
QUANTITY_CAP_MESSAGE = "La quantité ne peut pas dépasser 1 000 000."


class ProductRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "reference", "name"]
        read_only_fields = fields


class MovementSupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name"]
        read_only_fields = fields


class UserRefSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "full_name"]
        read_only_fields = fields


def _check_not_future(value: Any) -> Any:
    if value > timezone.now() + FUTURE_TOLERANCE:
        raise serializers.ValidationError("La date ne peut pas être dans le futur.")
    return value


def _check_backdate(value: Any) -> Any:
    _check_not_future(value)
    if value < timezone.now() - MAX_BACKDATE:
        raise serializers.ValidationError("La date ne peut pas remonter à plus de 7 jours.")
    return value


# ─── Movements ────────────────────────────────────────────────────────


class MovementOrderLineSerializer(serializers.Serializer):
    """La ligne de commande réceptionnée par une entrée."""

    id = serializers.IntegerField()
    order_id = serializers.IntegerField()
    order_number = serializers.CharField(source="order.number")


class MovementSerializer(serializers.ModelSerializer):
    """Mouvement de stock (``Movement``). ``quantity`` est signé pour un ajustement."""

    product = ProductRefSerializer(read_only=True)
    supplier = MovementSupplierSerializer(read_only=True, allow_null=True)
    created_by = UserRefSerializer(read_only=True)
    movement_type_display = serializers.CharField(
        source="get_movement_type_display", read_only=True
    )
    reason_display = serializers.SerializerMethodField()
    purchase_order_line = MovementOrderLineSerializer(read_only=True, allow_null=True)

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "product",
            "movement_type",
            "movement_type_display",
            "reason",
            "reason_display",
            "quantity",
            "quantity_after",
            "occurred_at",
            "supplier",
            "purchase_order_line",
            "created_by",
            "comment",
            "created_at",
        ]
        read_only_fields = fields

    def get_reason_display(self, movement: StockMovement) -> str | None:
        return movement.get_reason_display() if movement.reason else None  # pyright: ignore[reportAttributeAccessIssue]


class MovementCreateSerializer(serializers.Serializer):
    """Enregistrement d'une entrée, d'une sortie ou d'un ajustement."""

    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(),
        error_messages={
            "does_not_exist": "Ce produit n'existe pas.",
            "required": "Choisissez un produit.",
            "null": "Choisissez un produit.",
        },
    )
    movement_type = serializers.ChoiceField(
        choices=MovementType.choices,
        error_messages={"invalid_choice": "Type de mouvement inconnu."},
    )
    quantity = serializers.IntegerField(
        help_text="Entrée ou sortie : de 1 à 1 000 000. Ajustement : delta signé, différent de 0, "
        "au plus 1 000 000 en valeur absolue.",
        error_messages={
            "invalid": "Saisissez un nombre entier.",
            "required": "Saisissez une quantité.",
        },
    )
    occurred_at = serializers.DateTimeField(
        required=False,
        help_text="Par défaut maintenant ; au plus 7 jours dans le passé, jamais dans le futur.",
    )
    reason = serializers.ChoiceField(
        choices=OutReason.choices,
        required=False,
        allow_null=True,
        help_text="Obligatoire pour une sortie, interdit sinon.",
        error_messages={"invalid_choice": "Motif inconnu."},
    )
    supplier = serializers.PrimaryKeyRelatedField(
        queryset=Supplier.objects.all(),
        required=False,
        allow_null=True,
        help_text="Entrée uniquement ; par défaut le fournisseur principal du produit.",
        error_messages={"does_not_exist": "Ce fournisseur n'existe pas."},
    )
    comment = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=1000,
        help_text="Obligatoire pour un ajustement.",
    )

    def validate_occurred_at(self, value: Any) -> Any:
        return _check_backdate(value)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        kind = attrs["movement_type"]
        quantity = attrs["quantity"]
        reason = attrs.get("reason")
        supplier = attrs.get("supplier")
        comment = attrs.get("comment", "").strip()
        attrs["comment"] = comment
        errors: dict[str, list[str]] = {}

        if kind == MovementType.ADJUSTMENT:
            if quantity == 0:
                errors["quantity"] = ["Un ajustement doit modifier le stock (différent de 0)."]
            if not comment:
                errors["comment"] = ["Expliquez la raison de l'ajustement."]
        elif quantity < 1:
            errors["quantity"] = ["La quantité doit être au moins 1."]
        if abs(quantity) > MAX_LINE_QUANTITY:
            errors["quantity"] = [QUANTITY_CAP_MESSAGE]

        if kind == MovementType.OUT and not reason:
            errors["reason"] = ["Choisissez le motif de la sortie."]
        if kind != MovementType.OUT and reason:
            errors["reason"] = ["Le motif ne s'applique qu'à une sortie."]
        if kind != MovementType.IN and supplier is not None:
            errors["supplier"] = ["Le fournisseur ne s'applique qu'à une entrée."]
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


# ─── Purchase orders ──────────────────────────────────────────────────

MAX_ORDER_LINES = 100
MAX_DELIVERY_DAYS = 365


class OrderSupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name"]
        read_only_fields = fields


class PurchaseOrderSerializer(serializers.ModelSerializer):
    """Commande fournisseur (``PurchaseOrder``, liste). ``is_overdue`` : en cours et
    livraison prévue dépassée."""

    supplier = OrderSupplierSerializer(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    is_overdue = serializers.SerializerMethodField()
    lines_count = serializers.IntegerField(read_only=True)
    total_qty = serializers.IntegerField(read_only=True)
    received_qty = serializers.IntegerField(read_only=True)
    total_cost = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    created_by = UserRefSerializer(read_only=True)

    class Meta:
        model = PurchaseOrder
        fields = [
            "id",
            "number",
            "supplier",
            "status",
            "status_display",
            "is_overdue",
            "lines_count",
            "total_qty",
            "received_qty",
            "total_cost",
            "ordered_at",
            "expected_at",
            "received_at",
            "cancelled_at",
            "created_by",
            "notes",
        ]
        read_only_fields = fields

    def get_is_overdue(self, order: PurchaseOrder) -> bool:
        return bool(
            order.is_open and order.expected_at and order.expected_at < timezone.localdate()
        )


class PurchaseOrderLineSerializer(serializers.ModelSerializer):
    product = ProductRefSerializer(read_only=True)
    remaining_qty = serializers.IntegerField(read_only=True)
    line_total = serializers.SerializerMethodField()
    recommendation_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
        help_text="Recommandation de réapprovisionnement d'origine.",
    )

    class Meta:
        model = PurchaseOrderLine
        fields = [
            "id",
            "product",
            "quantity",
            "quantity_received",
            "remaining_qty",
            "unit_cost",
            "line_total",
            "recommendation_id",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=2))
    def get_line_total(self, line: PurchaseOrderLine) -> str:
        return f"{line.quantity * line.unit_cost:.2f}"


class PurchaseOrderDetailSerializer(PurchaseOrderSerializer):
    """``PurchaseOrder`` + ses lignes et ses réceptions (entrées liées)."""

    lines = serializers.SerializerMethodField()
    receptions = serializers.SerializerMethodField()

    class Meta(PurchaseOrderSerializer.Meta):
        fields = [*PurchaseOrderSerializer.Meta.fields, "lines", "receptions"]
        read_only_fields = fields

    @extend_schema_field(PurchaseOrderLineSerializer(many=True))
    def get_lines(self, order: PurchaseOrder) -> list[dict[str, Any]]:
        from apps.inventory.selectors import order_lines

        return PurchaseOrderLineSerializer(order_lines(order), many=True).data  # pyright: ignore[reportReturnType]

    @extend_schema_field(MovementSerializer(many=True))
    def get_receptions(self, order: PurchaseOrder) -> list[dict[str, Any]]:
        from apps.inventory.selectors import order_receptions

        return MovementSerializer(order_receptions(order), many=True).data  # pyright: ignore[reportReturnType]


class PurchaseOrderLineInputSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(),
        error_messages={
            "does_not_exist": "Ce produit n'existe pas.",
            "required": "Choisissez un produit.",
            "null": "Choisissez un produit.",
        },
    )
    quantity = serializers.IntegerField(
        min_value=1,
        max_value=MAX_LINE_QUANTITY,
        error_messages={
            "min_value": "La quantité doit être au moins 1.",
            "max_value": QUANTITY_CAP_MESSAGE,
            "invalid": "Saisissez un nombre entier.",
            "required": "Saisissez une quantité.",
        },
    )
    unit_cost = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        allow_null=True,
        help_text="Par défaut le prix unitaire du produit.",
        error_messages={
            "min_value": "Le coût ne peut pas être négatif.",
            "invalid": "Saisissez un montant, par exemple 410 ou 410.50.",
            "max_decimal_places": "Deux décimales au plus.",
            "max_digits": "Montant trop grand.",
        },
    )


def _order_lines_field(*, required: bool) -> Any:
    # ``many=True`` builds a ListSerializer, which takes ``max_length`` (not in the stubs).
    # Empty lists are refused by ``_check_not_empty``: a plain message on ``lines``.
    return PurchaseOrderLineInputSerializer(
        many=True,
        required=required,
        max_length=MAX_ORDER_LINES,  # pyright: ignore[reportCallIssue]
        error_messages={
            "required": "Ajoutez au moins une ligne.",
            "max_length": f"Une commande compte au plus {MAX_ORDER_LINES} lignes.",
        },
    )


def _check_not_empty(lines: list[Any]) -> list[Any]:
    if not lines:
        raise serializers.ValidationError("Ajoutez au moins une ligne.")
    return lines


class PurchaseOrderCreateSerializer(serializers.Serializer):
    """Nouvelle commande : un fournisseur, une ou plusieurs lignes."""

    supplier = serializers.PrimaryKeyRelatedField(
        queryset=Supplier.objects.all(),
        error_messages={
            "does_not_exist": "Ce fournisseur n'existe pas.",
            "required": "Choisissez un fournisseur.",
            "null": "Choisissez un fournisseur.",
        },
    )
    expected_at = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Par défaut aujourd'hui + délai effectif du fournisseur.",
    )
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000, default="")
    lines = _order_lines_field(required=True)

    def validate_lines(self, value: list[Any]) -> list[Any]:
        return _check_not_empty(value)

    def validate_expected_at(self, value: Any) -> Any:
        if value is not None and value < timezone.localdate():
            raise serializers.ValidationError("La livraison prévue ne peut pas être passée.")
        return _check_not_too_far(value)


def _check_not_too_far(value: Any) -> Any:
    """A planned delivery is at most a year ahead, like the longest lead time."""
    if value is not None and value > timezone.localdate() + timedelta(days=MAX_DELIVERY_DAYS):
        raise serializers.ValidationError("La livraison prévue ne peut pas être à plus d'un an.")
    return value


class PurchaseOrderUpdateSerializer(serializers.Serializer):
    """Modification : date prévue, remarques, ou toutes les lignes (commande en attente)."""

    expected_at = serializers.DateField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    lines = _order_lines_field(required=False)

    def validate_lines(self, value: list[Any]) -> list[Any]:
        return _check_not_empty(value)

    def validate_expected_at(self, value: Any) -> Any:
        order = self.instance
        if order is not None and value < timezone.localtime(order.ordered_at).date():
            raise serializers.ValidationError(
                "La livraison prévue ne peut pas précéder la date de commande."
            )
        return _check_not_too_far(value)


class ReceptionLineSerializer(serializers.Serializer):
    line = serializers.IntegerField(
        help_text="Identifiant de la ligne de commande.",
        error_messages={"required": "Ligne manquante.", "invalid": "Ligne inconnue."},
    )
    quantity = serializers.IntegerField(
        min_value=0,
        max_value=MAX_LINE_QUANTITY,
        help_text="Quantité reçue maintenant (0 = rien).",
        error_messages={
            "min_value": "La quantité ne peut pas être négative.",
            "max_value": QUANTITY_CAP_MESSAGE,
            "invalid": "Saisissez un nombre entier.",
            "required": "Saisissez une quantité.",
        },
    )


class ReceiveSerializer(serializers.Serializer):
    """Réception : une quantité par ligne ; partielle autorisée."""

    received_at = serializers.DateTimeField(
        required=False,
        help_text="Par défaut maintenant ; au plus 7 jours dans le passé, jamais dans le futur.",
    )
    comment = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    lines = ReceptionLineSerializer(
        many=True,
        error_messages={"required": "Saisissez au moins une quantité à recevoir."},
    )

    def validate_received_at(self, value: Any) -> Any:
        return _check_backdate(value)

    def validate_lines(self, value: list[dict[str, int]]) -> list[dict[str, int]]:
        if not any(line["quantity"] > 0 for line in value):
            raise serializers.ValidationError("Saisissez au moins une quantité à recevoir.")
        return value


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=500,
        error_messages={
            "required": "Indiquez le motif de l'annulation.",
            "blank": "Indiquez le motif de l'annulation.",
        },
    )


# ─── Supplier history and lead time ───────────────────────────────────


class SupplyOrderSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    number = serializers.CharField()
    status = serializers.ChoiceField(choices=OrderStatus.choices)
    line_id = serializers.IntegerField()


class SupplyEntrySerializer(serializers.Serializer):
    """Une entrée de stock venant du fournisseur (avec sa commande s'il y en a une)."""

    movement_id = serializers.IntegerField(source="id")
    occurred_at = serializers.DateTimeField()
    product = ProductRefSerializer()
    quantity = serializers.IntegerField()
    purchase_order = serializers.SerializerMethodField()
    unit_cost = serializers.SerializerMethodField(help_text="Coût de la ligne de commande.")
    total_cost = serializers.SerializerMethodField()
    created_by = UserRefSerializer()

    @extend_schema_field(SupplyOrderSerializer(allow_null=True))
    def get_purchase_order(self, movement: StockMovement) -> dict[str, Any] | None:
        line = movement.purchase_order_line
        if line is None:
            return None
        order = line.order
        return {"id": order.pk, "number": order.number, "status": order.status, "line_id": line.pk}

    @extend_schema_field(serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True))
    def get_unit_cost(self, movement: StockMovement) -> str | None:
        line = movement.purchase_order_line
        return f"{line.unit_cost:.2f}" if line else None

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True))
    def get_total_cost(self, movement: StockMovement) -> str | None:
        line = movement.purchase_order_line
        return f"{line.unit_cost * movement.quantity:.2f}" if line else None


LEAD_TIME_SOURCES = [("HISTORY", "Historique"), ("DECLARED", "Déclaré")]


class MeasuredLeadTimeSerializer(serializers.Serializer):
    mean_days = serializers.FloatField(allow_null=True)
    std_days = serializers.FloatField(allow_null=True, help_text="Écart type (échantillon).")
    min_days = serializers.FloatField(allow_null=True)
    max_days = serializers.FloatField(allow_null=True)
    sample_size = serializers.IntegerField(help_text="Commandes reçues en totalité.")


class MonthlyLeadTimeSerializer(serializers.Serializer):
    month = serializers.CharField(help_text="AAAA-MM.")
    mean_days = serializers.FloatField(allow_null=True)
    orders = serializers.IntegerField()


class LeadTimeStatsSerializer(serializers.Serializer):
    """Délai de livraison mesuré (commande → réception complète) sur la période."""

    declared_days = serializers.IntegerField()
    measured = MeasuredLeadTimeSerializer()
    effective_days = serializers.FloatField(
        help_text="Moyenne mesurée dès 3 commandes reçues, sinon délai déclaré."
    )
    # Declared fields leave the class namespace (DRF metaclass): no clash with Field.source.
    source = serializers.ChoiceField(choices=LEAD_TIME_SOURCES)  # pyright: ignore[reportAssignmentType]
    on_time_rate = serializers.DecimalField(
        max_digits=4, decimal_places=3, allow_null=True, help_text="Part reçue à la date prévue."
    )
    orders_received = serializers.IntegerField()
    orders_pending = serializers.IntegerField(help_text="Commandes en cours (toutes dates).")
    # A sum over many orders: no digit limit, so no stored value can fail to render.
    received_value = serializers.DecimalField(max_digits=None, decimal_places=2)
    monthly = MonthlyLeadTimeSerializer(many=True)
    period_start = serializers.DateField()


class LeadTimeQuerySerializer(serializers.Serializer):
    months = serializers.IntegerField(
        required=False,
        default=12,
        min_value=1,
        max_value=36,
        error_messages={
            "min_value": "Au moins 1 mois.",
            "max_value": "Au plus 36 mois.",
            "invalid": "Saisissez un nombre de mois.",
        },
    )


# ─── Stock history ────────────────────────────────────────────────────


class StockPointSerializer(serializers.Serializer):
    date = serializers.DateField()
    quantity = serializers.IntegerField(help_text="Stock en fin de journée.")


class StockHistorySerializer(serializers.Serializer):
    """Stock en fin de journée sur la période, reconstruit depuis les mouvements."""

    product_id = serializers.IntegerField()
    min_threshold = serializers.IntegerField()
    reorder_point = serializers.IntegerField(
        allow_null=True,
        help_text="Point de commande du dernier réapprovisionnement (`null` avant le premier).",
    )
    points = StockPointSerializer(many=True)


class StockHistoryQuerySerializer(serializers.Serializer):
    days = serializers.IntegerField(
        required=False,
        default=180,
        min_value=1,
        max_value=730,
        error_messages={
            "min_value": "Au moins 1 jour.",
            "max_value": "Au plus 730 jours.",
            "invalid": "Saisissez un nombre de jours.",
        },
    )


# ─── Alerts ───────────────────────────────────────────────────────────


class AlertProductSerializer(serializers.ModelSerializer):
    stock_status = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ["id", "reference", "name", "quantity", "min_threshold", "stock_status"]
        read_only_fields = fields

    @extend_schema_field(serializers.ChoiceField(choices=StockStatus.choices))
    def get_stock_status(self, product: Product) -> str:
        return stock_status_of(product.quantity, product.min_threshold)


class AlertSerializer(serializers.ModelSerializer):
    """Alerte (``Alert``) ; ``resolved_by`` vide avec ``resolved_at`` = résolution
    automatique."""

    product = AlertProductSerializer(read_only=True)
    type_display = serializers.CharField(source="get_type_display", read_only=True)
    resolved_by = UserRefSerializer(read_only=True, allow_null=True)
    open_recommendation_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
        help_text="Recommandation à traiter du dernier réapprovisionnement pour ce produit : "
        "« Créer la commande » passe par elle.",
    )

    class Meta:
        model = Alert
        fields = [
            "id",
            "product",
            "type",
            "type_display",
            "message",
            "context",
            "created_at",
            "resolved_at",
            "resolved_by",
            "open_recommendation_id",
        ]
        read_only_fields = fields


# ─── Notifications ────────────────────────────────────────────────────


NOTIFICATION_KINDS = [("ALERT", "Alerte"), ("ANOMALY", "Anomalie")]
NOTIFICATION_SEVERITIES = [("warning", "Attention"), ("danger", "Urgent")]


class NotificationItemSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=NOTIFICATION_KINDS)
    id = serializers.IntegerField()
    severity = serializers.ChoiceField(choices=NOTIFICATION_SEVERITIES)
    title = serializers.CharField()
    message = serializers.CharField()
    created_at = serializers.DateTimeField()
    link = serializers.CharField(help_text="Page de l'interface à ouvrir.")


class NotificationSummarySerializer(serializers.Serializer):
    open_alerts_count = serializers.IntegerField()
    out_of_stock_count = serializers.IntegerField()
    low_stock_count = serializers.IntegerField()
    new_high_risk_anomalies_count = serializers.IntegerField(
        help_text="Anomalies à risque élevé encore à vérifier (état « Nouvelle »)."
    )
    items = NotificationItemSerializer(many=True)


ALERT_SEVERITY = {
    AlertType.OUT_OF_STOCK: "danger",
    AlertType.LOW_STOCK: "warning",
    AlertType.CLASS_CHANGE: "warning",
}
