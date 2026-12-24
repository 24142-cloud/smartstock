"""Serializers of the catalog (``endpoints.md`` § 4 to 6). French messages throughout."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Model
from django.db.models.functions import Lower, Upper
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.catalog.models import Category, Product, StockStatus, Supplier, stock_status_of
from apps.core.validators import PHONE_VALIDATOR

QUANTITY_READ_ONLY = "La quantité se modifie uniquement par un mouvement de stock."


def _unique_ci(
    model: type[Model], field: str, value: str, instance: Model | None, message: str
) -> None:
    """Case-insensitive uniqueness, the same rule as the database constraint."""
    function = Upper if field == "reference" else Lower
    others = model._default_manager.annotate(_key=function(field)).filter(  # pyright: ignore[reportAttributeAccessIssue]
        _key=value.upper() if function is Upper else value.lower()
    )
    if instance is not None:
        others = others.exclude(pk=instance.pk)
    if others.exists():
        raise serializers.ValidationError(message)


# ─── Categories ───────────────────────────────────────────────────────


class CategorySerializer(serializers.ModelSerializer):
    """Catégorie (``Category``) ; ``product_count`` = produits actifs."""

    product_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "description",
            "is_active",
            "product_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class CategoryCreateSerializer(serializers.ModelSerializer):
    """Création d'une catégorie."""

    class Meta:
        model = Category
        fields = ["name", "description"]

    def validate_name(self, value: str) -> str:
        value = value.strip()
        _unique_ci(Category, "name", value, self.instance, "Une catégorie porte déjà ce nom.")
        return value


class CategoryUpdateSerializer(CategoryCreateSerializer):
    """Modification, archivage (``is_active: false``) ou restauration d'une catégorie."""

    class Meta(CategoryCreateSerializer.Meta):
        fields = ["name", "description", "is_active"]


# ─── Suppliers ────────────────────────────────────────────────────────


class SupplierSerializer(serializers.ModelSerializer):
    """Fournisseur (``Supplier``) ; ``product_count`` = produits actifs fournis,
    ``pending_orders_count`` = commandes en cours."""

    product_count = serializers.IntegerField(read_only=True)
    pending_orders_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Supplier
        fields = [
            "id",
            "name",
            "contact_person",
            "phone",
            "email",
            "address",
            "lead_time_days",
            "is_active",
            "product_count",
            "pending_orders_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class SupplierCreateSerializer(serializers.ModelSerializer):
    """Création d'un fournisseur."""

    phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True, validators=[PHONE_VALIDATOR]
    )
    lead_time_days = serializers.IntegerField(
        min_value=1,
        max_value=365,
        help_text="Délai de livraison déclaré, en jours (1 à 365).",
        error_messages={
            "min_value": "Le délai doit être d'au moins 1 jour.",
            "max_value": "Le délai ne peut pas dépasser 365 jours.",
        },
    )

    class Meta:
        model = Supplier
        fields = ["name", "contact_person", "phone", "email", "address", "lead_time_days"]

    def validate_name(self, value: str) -> str:
        value = value.strip()
        _unique_ci(Supplier, "name", value, self.instance, "Un fournisseur porte déjà ce nom.")
        return value

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class SupplierUpdateSerializer(SupplierCreateSerializer):
    """Modification, archivage (``is_active: false``) ou restauration d'un fournisseur."""

    class Meta(SupplierCreateSerializer.Meta):
        fields = [*SupplierCreateSerializer.Meta.fields, "is_active"]


# ─── Products ─────────────────────────────────────────────────────────


class CategoryRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "is_active"]
        read_only_fields = fields


class SupplierRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "is_active"]
        read_only_fields = fields


class ProductListSerializer(serializers.ModelSerializer):
    """Produit dans une liste (``ProductListItem``)."""

    category = CategoryRefSerializer(read_only=True)
    supplier = SupplierRefSerializer(read_only=True)
    stock_status = serializers.SerializerMethodField()
    stock_status_display = serializers.SerializerMethodField()
    stock_value = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
        help_text="Valeur du stock : quantité multipliée par le prix unitaire.",
    )
    abc_class = serializers.CharField(
        read_only=True,
        allow_null=True,
        help_text="Classe ABC de la dernière classification (`null` avant la première).",
    )
    xyz_class = serializers.CharField(
        read_only=True,
        allow_null=True,
        help_text="Classe XYZ de la dernière classification (`null` avant la première).",
    )

    class Meta:
        model = Product
        fields = [
            "id",
            "reference",
            "name",
            "category",
            "supplier",
            "unit_price",
            "quantity",
            "min_threshold",
            "stock_status",
            "stock_status_display",
            "stock_value",
            "abc_class",
            "xyz_class",
            "is_active",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.ChoiceField(choices=StockStatus.choices))
    def get_stock_status(self, product: Product) -> str:
        return stock_status_of(product.quantity, product.min_threshold).value

    def get_stock_status_display(self, product: Product) -> str:
        return str(stock_status_of(product.quantity, product.min_threshold).label)


class OpenAlertSerializer(serializers.Serializer):
    """Alerte ouverte d'un produit (résumé)."""

    id = serializers.IntegerField()
    type = serializers.CharField()
    type_display = serializers.CharField(source="get_type_display")
    message = serializers.CharField()
    created_at = serializers.DateTimeField()


class ProductDetailSerializer(ProductListSerializer):
    """Fiche produit (``ProductDetail``)."""

    effective_lead_time_days = serializers.IntegerField(
        read_only=True,
        help_text="Délai propre au produit, sinon délai déclaré du fournisseur (jours).",
    )
    open_alerts = serializers.SerializerMethodField(
        help_text="Alertes ouvertes, la plus récente d'abord."
    )
    quantity_on_order = serializers.SerializerMethodField(
        help_text="Unités restant à recevoir sur les commandes en cours."
    )

    def get_quantity_on_order(self, product: Product) -> int:
        from apps.inventory.selectors import quantity_on_order

        return quantity_on_order(product)

    @extend_schema_field(OpenAlertSerializer(many=True))
    def get_open_alerts(self, product: Product) -> list[dict[str, Any]]:
        alerts = product.alerts.filter(resolved_at__isnull=True).order_by("-created_at")  # pyright: ignore[reportAttributeAccessIssue]
        return OpenAlertSerializer(alerts, many=True).data  # pyright: ignore[reportReturnType]

    class Meta(ProductListSerializer.Meta):
        fields = [
            *ProductListSerializer.Meta.fields,
            "description",
            "lead_time_days",
            "effective_lead_time_days",
            "open_alerts",
            "quantity_on_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProductCreateSerializer(serializers.ModelSerializer):
    """Création d'un produit. ``initial_quantity`` enregistre le stock de départ comme un
    ajustement (« Stock initial à la création du produit ») ; sans lui, le produit commence
    à 0."""

    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        error_messages={"does_not_exist": "Cette catégorie n'existe pas."},
    )
    supplier = serializers.PrimaryKeyRelatedField(
        queryset=Supplier.objects.all(),
        error_messages={"does_not_exist": "Ce fournisseur n'existe pas."},
    )
    unit_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
        error_messages={"min_value": "Le prix ne peut pas être négatif."},
        help_text="Prix unitaire en MRU.",
    )
    min_threshold = serializers.IntegerField(
        min_value=0,
        error_messages={"min_value": "Le seuil ne peut pas être négatif."},
        help_text="Seuil minimal : à ce niveau ou en dessous, le stock est « faible ».",
    )
    lead_time_days = serializers.IntegerField(
        min_value=1,
        max_value=365,
        required=False,
        allow_null=True,
        error_messages={
            "min_value": "Le délai doit être d'au moins 1 jour.",
            "max_value": "Le délai ne peut pas dépasser 365 jours.",
        },
        help_text="Délai propre au produit ; vide = délai du fournisseur.",
    )
    initial_quantity = serializers.IntegerField(
        min_value=1,
        max_value=1_000_000,
        required=False,
        allow_null=True,
        write_only=True,
        error_messages={
            "min_value": "Le stock initial doit être d'au moins 1 unité (laissez vide sinon).",
            "max_value": "Le stock initial ne peut pas dépasser 1 000 000 unités.",
            "invalid": "Saisissez un nombre entier.",
        },
        help_text="Stock de départ, enregistré comme un ajustement ; vide = 0.",
    )

    class Meta:
        model = Product
        fields = [
            "name",
            "reference",
            "description",
            "category",
            "supplier",
            "unit_price",
            "min_threshold",
            "lead_time_days",
            "initial_quantity",
        ]

    def validate_name(self, value: str) -> str:
        return value.strip()

    def validate_reference(self, value: str) -> str:
        value = value.strip().upper()
        _unique_ci(Product, "reference", value, self.instance, "Cette référence est déjà utilisée.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if "quantity" in self.initial_data:
            raise serializers.ValidationError({"quantity": [QUANTITY_READ_ONLY]})
        instance: Product | None = self.instance  # pyright: ignore[reportAssignmentType]
        active = attrs.get("is_active", instance.is_active if instance else True)
        if not active:
            return attrs
        errors: dict[str, list[str]] = {}
        category = attrs.get("category", instance.category if instance else None)
        if category is not None and not category.is_active:
            errors["category"] = [
                f"La catégorie « {category.name} » est archivée : restaurez-la ou "
                "choisissez-en une autre."
            ]
        supplier = attrs.get("supplier", instance.supplier if instance else None)
        if supplier is not None and not supplier.is_active:
            errors["supplier"] = [
                f"Le fournisseur « {supplier.name} » est archivé : restaurez-le ou "
                "choisissez-en un autre."
            ]
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class ProductUpdateSerializer(ProductCreateSerializer):
    """Modification, archivage (``is_active: false``) ou restauration d'un produit.
    ``quantity`` est refusé : le stock ne change que par un mouvement."""

    initial_quantity = None  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    class Meta(ProductCreateSerializer.Meta):
        fields = [
            *(f for f in ProductCreateSerializer.Meta.fields if f != "initial_quantity"),
            "is_active",
        ]


class DeleteResultSerializer(serializers.Serializer):
    """Réponse 200 d'une suppression transformée en archivage (l'objet a un historique)."""

    result = serializers.ChoiceField(choices=[("archived", "Archivé")])


class CategoryArchivedSerializer(DeleteResultSerializer):
    """Catégorie archivée au lieu d'être supprimée."""

    object = CategorySerializer()


class SupplierArchivedSerializer(DeleteResultSerializer):
    """Fournisseur archivé au lieu d'être supprimé."""

    object = SupplierSerializer()


class ProductArchivedSerializer(DeleteResultSerializer):
    """Produit archivé au lieu d'être supprimé."""

    object = ProductDetailSerializer()
