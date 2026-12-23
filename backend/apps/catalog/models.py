"""Catalog: categories, suppliers and products (ERD § 2.2 to 2.4).

``Product.quantity`` is never written here or in a serializer: it changes only through
``inventory.services.record_movement`` (Part B). Archiving = ``is_active = False``.
"""

from __future__ import annotations

from decimal import Decimal

from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models.functions import Lower, Upper


class StockStatus(models.TextChoices):
    """Computed from ``quantity`` and ``min_threshold`` (never stored)."""

    OK = "ok", "En stock"
    LOW = "low", "Stock faible"
    OUT = "out", "Rupture"


def stock_status_of(quantity: int, min_threshold: int) -> StockStatus:
    """``out`` at 0, ``low`` while ``0 < quantity <= min_threshold``, else ``ok``."""
    if quantity == 0:
        return StockStatus.OUT
    if quantity <= min_threshold:
        return StockStatus.LOW
    return StockStatus.OK


class TimestampedModel(models.Model):
    created_at = models.DateTimeField("créé le", auto_now_add=True)
    updated_at = models.DateTimeField("modifié le", auto_now=True)

    class Meta:
        abstract = True


class Category(TimestampedModel):
    name = models.CharField("nom", max_length=100)
    description = models.TextField("description", blank=True)
    is_active = models.BooleanField("active", default=True)

    class Meta:
        verbose_name = "catégorie"
        verbose_name_plural = "catégories"
        ordering = ["name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="category_name_ci_unique")]
        indexes = [models.Index(fields=["is_active"], name="category_active_ix")]

    def __str__(self) -> str:
        return self.name


class Supplier(TimestampedModel):
    name = models.CharField("raison sociale", max_length=200)
    contact_person = models.CharField("interlocuteur", max_length=150, blank=True)
    phone = models.CharField("téléphone", max_length=20, blank=True)
    email = models.EmailField("email", blank=True)
    address = models.TextField("adresse", blank=True)
    lead_time_days = models.PositiveSmallIntegerField("délai de livraison (jours)", default=7)
    is_active = models.BooleanField("actif", default=True)

    class Meta:
        verbose_name = "fournisseur"
        verbose_name_plural = "fournisseurs"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="supplier_name_ci_unique"),
            models.CheckConstraint(
                condition=models.Q(lead_time_days__gte=1, lead_time_days__lte=365),
                name="supplier_lead_time_range",
            ),
        ]
        indexes = [models.Index(fields=["is_active"], name="supplier_active_ix")]

    def __str__(self) -> str:
        return self.name


class Product(TimestampedModel):
    name = models.CharField("nom", max_length=200)
    reference = models.CharField("référence", max_length=50)
    description = models.TextField("description", blank=True)
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products", verbose_name="catégorie"
    )
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, related_name="products", verbose_name="fournisseur"
    )
    unit_price = models.DecimalField("prix unitaire", max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField("quantité disponible", default=0, editable=False)
    min_threshold = models.PositiveIntegerField("seuil minimal", default=0)
    lead_time_days = models.PositiveSmallIntegerField("délai propre (jours)", null=True, blank=True)
    is_active = models.BooleanField("actif", default=True)

    class Meta:
        verbose_name = "produit"
        verbose_name_plural = "produits"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Upper("reference"), name="product_reference_ci_unique"),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0), name="product_quantity_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=Decimal("0")), name="product_unit_price_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(min_threshold__gte=0), name="product_min_threshold_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(lead_time_days__isnull=True)
                | models.Q(lead_time_days__gte=1, lead_time_days__lte=365),
                name="product_lead_time_range",
            ),
        ]
        indexes = [
            # ``?search=`` is ``icontains``, which Django sends as ``UPPER(col) LIKE UPPER(…)``:
            # the trigram indexes are on the same expression, so PostgreSQL can use them.
            GinIndex(OpClass(Upper("name"), name="gin_trgm_ops"), name="product_name_trgm"),
            GinIndex(
                OpClass(Upper("reference"), name="gin_trgm_ops"), name="product_reference_trgm"
            ),
            models.Index(fields=["is_active", "category"], name="product_active_category_ix"),
        ]

    def __str__(self) -> str:
        return f"{self.reference} — {self.name}"

    # ``stock_value`` is an SQL annotation (``selectors.product_list``), so lists can sort
    # on it; ``stock_status`` is computed by ``stock_status_of``.

    @property
    def effective_lead_time_days(self) -> int:
        """The product's own lead time, else its supplier's declared one."""
        return self.lead_time_days or self.supplier.lead_time_days
