"""Serializers of stock movements, alerts and notifications (``endpoints.md`` § 7, 9, 13).

French messages throughout. The create serializer only validates the shape of the
request (types, required fields per movement type, date window); the stock rules
(archived product, insufficient stock) belong to ``services.record_movement``.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.catalog.models import Product, StockStatus, Supplier, stock_status_of
from apps.inventory.models import Alert, AlertType, MovementType, OutReason, StockMovement

#: A movement may be entered late, but at most this far back (decision 2026-12-22).
MAX_BACKDATE = timedelta(days=7)
#: Clock difference tolerated between the browser and the server.
FUTURE_TOLERANCE = timedelta(minutes=5)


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


# ─── Movements ────────────────────────────────────────────────────────


class MovementSerializer(serializers.ModelSerializer):
    """Mouvement de stock (``Movement``). ``quantity`` est signé pour un ajustement."""

    product = ProductRefSerializer(read_only=True)
    supplier = MovementSupplierSerializer(read_only=True, allow_null=True)
    created_by = UserRefSerializer(read_only=True)
    movement_type_display = serializers.CharField(
        source="get_movement_type_display", read_only=True
    )
    reason_display = serializers.SerializerMethodField()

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
        help_text="Entrée ou sortie : ≥ 1. Ajustement : delta signé, différent de 0.",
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
        now = timezone.now()
        if value > now + FUTURE_TOLERANCE:
            raise serializers.ValidationError("La date ne peut pas être dans le futur.")
        if value < now - MAX_BACKDATE:
            raise serializers.ValidationError("La date ne peut pas remonter à plus de 7 jours.")
        return value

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

        if kind == MovementType.OUT and not reason:
            errors["reason"] = ["Choisissez le motif de la sortie."]
        if kind != MovementType.OUT and reason:
            errors["reason"] = ["Le motif ne s'applique qu'à une sortie."]
        if kind != MovementType.IN and supplier is not None:
            errors["supplier"] = ["Le fournisseur ne s'applique qu'à une entrée."]
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


# ─── Stock history ────────────────────────────────────────────────────


class StockPointSerializer(serializers.Serializer):
    date = serializers.DateField()
    quantity = serializers.IntegerField(help_text="Stock en fin de journée.")


class StockHistorySerializer(serializers.Serializer):
    """Stock en fin de journée sur la période, reconstruit depuis les mouvements."""

    product_id = serializers.IntegerField()
    min_threshold = serializers.IntegerField()
    reorder_point = serializers.IntegerField(
        allow_null=True, help_text="Point de commande de la dernière recommandation (Phase 7)."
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
        ]
        read_only_fields = fields


# ─── Notifications ────────────────────────────────────────────────────


NOTIFICATION_KINDS = [("ALERT", "Alerte")]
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
        help_text="Anomalies à risque élevé non vérifiées (Phase 7 ; 0 d'ici là)."
    )
    items = NotificationItemSerializer(many=True)


ALERT_SEVERITY = {
    AlertType.OUT_OF_STOCK: "danger",
    AlertType.LOW_STOCK: "warning",
    AlertType.CLASS_CHANGE: "warning",
}
