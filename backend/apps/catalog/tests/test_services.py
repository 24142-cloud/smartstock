"""Catalog services: delete or archive, guards, audit entries."""

import pytest
from rest_framework.test import APIRequestFactory

from apps.accounts.models import User
from apps.catalog import services
from apps.catalog.models import Category, Product, Supplier
from apps.catalog.tests.factories import CategoryFactory, ProductFactory, SupplierFactory
from apps.core.exceptions import DomainError
from apps.core.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db


@pytest.fixture
def request_():
    return APIRequestFactory().post("/")


def test_create_and_update_are_audited(admin_user: User, request_) -> None:
    category = services.create_category(
        actor=admin_user, data={"name": "Boissons", "description": ""}, request=request_
    )
    services.update_category(
        actor=admin_user, category=category, data={"name": "Boissons fraîches"}, request=request_
    )

    created, updated = AuditLog.objects.filter(target_id=category.pk).order_by("id")
    assert created.action == AuditAction.CREATE
    assert created.target_type == "catalog.category"
    assert created.changes["name"] == [None, "Boissons"]
    assert updated.action == AuditAction.UPDATE
    assert updated.changes == {"name": ["Boissons", "Boissons fraîches"]}


def test_update_without_change_writes_nothing(admin_user: User, request_) -> None:
    product = ProductFactory()

    services.update_product(
        actor=admin_user, product=product, data={"name": product.name}, request=request_
    )

    assert not AuditLog.objects.exists()


def test_delete_without_history_is_hard_delete(admin_user: User, request_) -> None:
    product = ProductFactory()
    category = CategoryFactory()

    assert (
        services.delete_product(actor=admin_user, product=product, request=request_).archived
        is False
    )
    assert (
        services.delete_category(actor=admin_user, category=category, request=request_).archived
        is False
    )

    assert not Product.objects.filter(pk=product.pk).exists()
    assert not Category.objects.filter(pk=category.pk).exists()
    entries = AuditLog.objects.filter(action=AuditAction.DELETE)
    assert {entry.target_repr for entry in entries} == {str(product), str(category)}


def test_delete_with_history_archives(admin_user: User, request_) -> None:
    """A category or supplier still referenced by archived products is archived."""
    product = ProductFactory(is_active=False)

    category = services.delete_category(
        actor=admin_user, category=product.category, request=request_
    )
    supplier = services.delete_supplier(
        actor=admin_user, supplier=product.supplier, request=request_
    )

    assert category.archived
    assert supplier.archived
    assert Category.objects.get(pk=product.category_id).is_active is False
    assert Supplier.objects.get(pk=product.supplier_id).is_active is False
    assert AuditLog.objects.filter(action=AuditAction.ARCHIVE).count() == 2
    assert not AuditLog.objects.filter(action=AuditAction.DELETE).exists()


def test_delete_with_stock_or_pending_order_409(admin_user: User, request_) -> None:
    product = ProductFactory()
    Product.objects.filter(pk=product.pk).update(quantity=12)
    product.refresh_from_db()

    with pytest.raises(DomainError, match="il reste 12 unités en stock"):
        services.delete_product(actor=admin_user, product=product, request=request_)
    with pytest.raises(DomainError, match="d'archiver ce produit"):
        services.update_product(
            actor=admin_user, product=product, data={"is_active": False}, request=request_
        )
    assert Product.objects.get(pk=product.pk).is_active


@pytest.mark.parametrize(
    ("count", "message"),
    [(1, "1 produit actif y est rattaché."), (3, "3 produits actifs y sont rattachés.")],
)
def test_category_with_active_products_cannot_leave(
    admin_user: User, request_, count: int, message: str
) -> None:
    category = CategoryFactory()
    ProductFactory.create_batch(count, category=category)

    with pytest.raises(DomainError, match=message):
        services.delete_category(actor=admin_user, category=category, request=request_)
    with pytest.raises(DomainError, match="Impossible d'archiver cette catégorie"):
        services.update_category(
            actor=admin_user, category=category, data={"is_active": False}, request=request_
        )


def test_supplier_with_active_products_cannot_leave(admin_user: User, request_) -> None:
    supplier = SupplierFactory()
    ProductFactory.create_batch(2, supplier=supplier)

    with pytest.raises(DomainError, match="2 produits actifs lui sont associés"):
        services.delete_supplier(actor=admin_user, supplier=supplier, request=request_)


def test_archive_and_restore_are_audited(admin_user: User, request_) -> None:
    product = ProductFactory()

    services.update_product(
        actor=admin_user, product=product, data={"is_active": False}, request=request_
    )
    services.update_product(
        actor=admin_user, product=product, data={"is_active": True}, request=request_
    )

    archive, restore = AuditLog.objects.filter(target_id=product.pk).order_by("id")
    assert archive.action == AuditAction.ARCHIVE
    assert restore.action == AuditAction.UPDATE
    assert restore.changes == {"is_active": [False, True]}
