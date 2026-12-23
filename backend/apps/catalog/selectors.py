"""Read queries of the catalog: list querysets with their annotations, no N+1."""

from __future__ import annotations

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, QuerySet

from apps.catalog.models import Category, Product, StockStatus, Supplier

_ACTIVE_PRODUCTS = Count("products", filter=Q(products__is_active=True))

STOCK_VALUE = ExpressionWrapper(
    F("quantity") * F("unit_price"), output_field=DecimalField(max_digits=14, decimal_places=2)
)

STOCK_STATUS_Q: dict[str, Q] = {
    StockStatus.OUT: Q(quantity=0),
    StockStatus.LOW: Q(quantity__gt=0, quantity__lte=F("min_threshold")),
    StockStatus.OK: Q(quantity__gt=F("min_threshold")) & Q(quantity__gt=0),
}


def category_list() -> QuerySet[Category]:
    """Categories with ``product_count`` = number of active products."""
    return Category.objects.annotate(product_count=_ACTIVE_PRODUCTS)


def supplier_list() -> QuerySet[Supplier]:
    """Suppliers with ``product_count`` = number of active products supplied."""
    return Supplier.objects.annotate(product_count=_ACTIVE_PRODUCTS)


def product_list() -> QuerySet[Product]:
    """Products with their category, supplier and ``stock_value`` in one query."""
    return Product.objects.select_related("category", "supplier").annotate(stock_value=STOCK_VALUE)
