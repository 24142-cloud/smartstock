"""Database rules of the catalog (ERD § 2.2 to 2.4 and § 3)."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from apps.catalog.models import Category, Product, StockStatus, Supplier, stock_status_of
from apps.catalog.tests.factories import CategoryFactory, ProductFactory, SupplierFactory

pytestmark = pytest.mark.django_db


def _refused(update: dict[str, object], model: type = Product) -> None:
    obj = {Product: ProductFactory, Supplier: SupplierFactory}[model]()
    with pytest.raises(IntegrityError), transaction.atomic():
        model.objects.filter(pk=obj.pk).update(**update)


def test_product_constraints() -> None:
    _refused({"quantity": -1})
    _refused({"unit_price": Decimal("-0.01")})
    _refused({"min_threshold": -5})
    _refused({"lead_time_days": 0})
    _refused({"lead_time_days": 366})
    ProductFactory(reference="PRD-00777")
    with pytest.raises(IntegrityError), transaction.atomic():
        ProductFactory(reference="prd-00777")


def test_names_are_unique_whatever_the_case() -> None:
    CategoryFactory(name="Boissons")
    with pytest.raises(IntegrityError), transaction.atomic():
        CategoryFactory(name="BOISSONS")
    SupplierFactory(name="Sahel Distribution")
    with pytest.raises(IntegrityError), transaction.atomic():
        SupplierFactory(name="sahel distribution")


def test_supplier_lead_time_range() -> None:
    _refused({"lead_time_days": 0}, Supplier)
    _refused({"lead_time_days": 400}, Supplier)


def test_category_in_use_cannot_be_deleted_by_the_database() -> None:
    product = ProductFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        Category.objects.filter(pk=product.category_id).delete()


@pytest.mark.parametrize(
    ("quantity", "threshold", "expected"),
    [
        (0, 0, StockStatus.OUT),
        (0, 10, StockStatus.OUT),
        (10, 10, StockStatus.LOW),
        (1, 10, StockStatus.LOW),
        (11, 10, StockStatus.OK),
        (5, 0, StockStatus.OK),
    ],
)
def test_stock_status_boundaries(quantity: int, threshold: int, expected: StockStatus) -> None:
    assert stock_status_of(quantity, threshold) == expected


def test_trigram_search_indexes_exist() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")
        assert cursor.fetchone() is not None
        cursor.execute(
            "SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'catalog_product'"
        )
        indexes = dict(cursor.fetchall())
    for name in ("product_name_trgm", "product_reference_trgm"):
        assert "gin" in indexes[name].lower()
        assert "gin_trgm_ops" in indexes[name]
        assert "upper" in indexes[name].lower()
    assert "product_active_category_ix" in indexes
