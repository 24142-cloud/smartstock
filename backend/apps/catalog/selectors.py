"""Read queries of the catalog: list querysets with their annotations, no N+1."""

from __future__ import annotations

from django.db.models import (
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
)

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
    """Suppliers with ``product_count`` = number of active products supplied and
    ``pending_orders_count`` = open orders (``PENDING`` or ``PARTIALLY_RECEIVED``)."""
    from apps.inventory.models import OPEN_ORDER_STATUSES

    return Supplier.objects.annotate(
        product_count=Count("products", filter=Q(products__is_active=True), distinct=True),
        pending_orders_count=Count(
            "purchase_orders",
            filter=Q(purchase_orders__status__in=OPEN_ORDER_STATUSES),
            distinct=True,
        ),
    )


def latest_class(field: str, product: str = "pk") -> Subquery:
    """``abc_class`` or ``xyz_class`` of the product in the latest successful ABC/XYZ run
    (``NULL`` before the first run or for a product created since). ``product`` is the
    outer field holding the product id: ``"pk"`` on products, ``"product"`` elsewhere."""
    from apps.analytics.models import AnalyticsRun, ProductClassification, RunModule, RunStatus

    latest_run = (
        AnalyticsRun.objects.filter(module=RunModule.ABC_XYZ, status=RunStatus.SUCCESS)
        .order_by("-finished_at", "-pk")
        .values("pk")[:1]
    )
    return Subquery(
        ProductClassification.objects.filter(
            product=OuterRef(product), run=Subquery(latest_run)
        ).values(field)[:1]
    )


def product_list() -> QuerySet[Product]:
    """Products with their category, supplier, ``stock_value`` and current ABC/XYZ classes
    in one query."""
    return Product.objects.select_related("category", "supplier").annotate(
        stock_value=STOCK_VALUE,
        abc_class=latest_class("abc_class"),
        xyz_class=latest_class("xyz_class"),
    )
