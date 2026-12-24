"""Write services of the catalog: every create / update / archive / delete is audited in
the same transaction (``endpoints.md`` § 1.7).

Deletion rule (``endpoints.md`` § 4): an object nothing references is deleted (``DELETE``
in the audit log); one with history is archived (``is_active = False``, ``ARCHIVE``). The
database decides what « referenced » means: every foreign key to the catalog is
``PROTECT``, so a ``ProtectedError`` means history exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import models, transaction
from django.db.models import ProtectedError
from rest_framework.request import Request

from apps.catalog.models import Category, Product, Supplier
from apps.core.exceptions import DomainError
from apps.core.models import AuditAction
from apps.core.services import diff, jsonable, record_audit


@dataclass(frozen=True)
class DeleteResult:
    """``archived`` is ``False`` when the object was deleted for good."""

    archived: bool
    obj: models.Model


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


# ─── Guards ───────────────────────────────────────────────────────────


def _active_products(obj: Category | Supplier) -> int:
    return obj.products.filter(is_active=True).count()  # pyright: ignore[reportAttributeAccessIssue]


def _check_category_can_leave(category: Category, verb: str) -> None:
    count = _active_products(category)
    if count:
        attached = (
            "1 produit actif y est rattaché"
            if count == 1
            else f"{count} produits actifs y sont rattachés"
        )
        raise DomainError(
            f"Impossible {verb} cette catégorie : {attached}. "
            "Archivez-les ou changez-les de catégorie."
        )


def _check_supplier_can_leave(supplier: Supplier, verb: str) -> None:
    from apps.inventory.models import OPEN_ORDER_STATUSES

    open_orders = supplier.purchase_orders.filter(status__in=OPEN_ORDER_STATUSES).count()  # pyright: ignore[reportAttributeAccessIssue]
    if open_orders:
        orders = (
            "1 commande est en cours"
            if open_orders == 1
            else f"{open_orders} commandes sont en cours"
        )
        raise DomainError(
            f"Impossible {verb} ce fournisseur : {orders} chez lui. "
            "Réceptionnez-les ou annulez-les d'abord."
        )
    count = _active_products(supplier)
    if count:
        attached = (
            "1 produit actif lui est associé"
            if count == 1
            else f"{count} produits actifs lui sont associés"
        )
        raise DomainError(
            f"Impossible {verb} ce fournisseur : {attached}. "
            "Archivez-les ou associez-les à un autre fournisseur."
        )


def _check_product_can_leave(product: Product, verb: str) -> None:
    from apps.inventory.selectors import open_orders_of_product

    if product.quantity > 0:
        raise DomainError(
            f"Impossible {verb} ce produit : il reste "
            f"{_plural(product.quantity, 'unité', 'unités')} en stock. "
            "Enregistrez une sortie ou un ajustement d'abord."
        )
    orders = open_orders_of_product(product)
    if orders:
        listed = ", ".join(orders)
        on = (
            f"la commande en cours {listed}"
            if len(orders) == 1
            else f"les commandes en cours {listed}"
        )
        raise DomainError(
            f"Impossible {verb} ce produit : il figure sur {on}. Réceptionnez ou annulez d'abord."
        )


_GUARDS = {
    Category: _check_category_can_leave,
    Supplier: _check_supplier_can_leave,
    Product: _check_product_can_leave,
}


def _guard(obj: models.Model, verb: str) -> None:
    _GUARDS[type(obj)](obj, verb)  # pyright: ignore[reportArgumentType]


# ─── Shared create / update / delete ──────────────────────────────────


def _create[CatalogObject: (Category, Supplier, Product)](
    model: type[CatalogObject], *, actor: Any, data: dict[str, Any], request: Request
) -> CatalogObject:
    with transaction.atomic():
        obj = model.objects.create(**data)
        record_audit(
            actor=actor,
            action=AuditAction.CREATE,
            target=obj,
            changes={field: [None, jsonable(value)] for field, value in data.items()},
            request=request,
        )
    return obj


def _update[CatalogObject: (Category, Supplier, Product)](
    obj: CatalogObject, *, actor: Any, data: dict[str, Any], request: Request
) -> CatalogObject:
    """Apply ``data``; a change of ``is_active`` is logged as ``ARCHIVE`` / ``UPDATE``.

    Archiving through ``PATCH {"is_active": false}`` follows the same rules as ``DELETE``.
    """
    with transaction.atomic():
        obj = type(obj).objects.select_for_update().get(pk=obj.pk)
        changes = diff(obj, data)
        if not changes:
            return obj
        if changes.get("is_active") == [True, False]:
            _guard(obj, "d'archiver")
        for field, value in data.items():
            setattr(obj, field, value)
        obj.save(update_fields=[*changes, "updated_at"])
        archived = changes.get("is_active") == [True, False]
        record_audit(
            actor=actor,
            action=AuditAction.ARCHIVE if archived and len(changes) == 1 else AuditAction.UPDATE,
            target=obj,
            changes=changes,
            request=request,
        )
    return obj


def _delete(obj: models.Model, *, actor: Any, request: Request) -> DeleteResult:
    """Delete when nothing references ``obj``, otherwise archive it."""
    with transaction.atomic():
        obj = type(obj).objects.select_for_update().get(pk=obj.pk)  # pyright: ignore[reportAttributeAccessIssue]
        _guard(obj, "de supprimer")
        try:
            with transaction.atomic():
                # Logged first: the entry needs the id, and it is rolled back with the
                # delete if the database refuses it.
                record_audit(actor=actor, action=AuditAction.DELETE, target=obj, request=request)
                obj.delete()
        except ProtectedError:
            pass
        else:
            return DeleteResult(archived=False, obj=obj)

        if obj.is_active:  # pyright: ignore[reportAttributeAccessIssue]
            obj.is_active = False  # pyright: ignore[reportAttributeAccessIssue]
            obj.save(update_fields=["is_active", "updated_at"])
            record_audit(
                actor=actor,
                action=AuditAction.ARCHIVE,
                target=obj,
                changes={"is_active": [True, False]},
                request=request,
            )
    return DeleteResult(archived=True, obj=obj)


# ─── Categories ───────────────────────────────────────────────────────


def create_category(*, actor: Any, data: dict[str, Any], request: Request) -> Category:
    return _create(Category, actor=actor, data=data, request=request)


def update_category(
    *, actor: Any, category: Category, data: dict[str, Any], request: Request
) -> Category:
    return _update(category, actor=actor, data=data, request=request)


def delete_category(*, actor: Any, category: Category, request: Request) -> DeleteResult:
    """409 while active products are attached; archived when archived products remain."""
    return _delete(category, actor=actor, request=request)


# ─── Suppliers ────────────────────────────────────────────────────────


def create_supplier(*, actor: Any, data: dict[str, Any], request: Request) -> Supplier:
    return _create(Supplier, actor=actor, data=data, request=request)


def update_supplier(
    *, actor: Any, supplier: Supplier, data: dict[str, Any], request: Request
) -> Supplier:
    return _update(supplier, actor=actor, data=data, request=request)


def delete_supplier(*, actor: Any, supplier: Supplier, request: Request) -> DeleteResult:
    return _delete(supplier, actor=actor, request=request)


# ─── Products ─────────────────────────────────────────────────────────


def create_product(
    *,
    actor: Any,
    data: dict[str, Any],
    request: Request,
    initial_quantity: int | None = None,
) -> Product:
    """Create a product. Its stock starts at 0; ``initial_quantity`` is recorded in the
    same transaction as an ``ADJUSTMENT`` movement — the quantity is never written
    directly. The stock alerts follow (a product created without stock is out of stock).
    """
    # Imported here: the inventory services build on the catalog models.
    from apps.inventory import services as inventory

    with transaction.atomic():
        product = _create(Product, actor=actor, data=data, request=request)
        if initial_quantity:
            inventory.record_movement(
                product_id=product.pk,
                movement_type="ADJUSTMENT",
                quantity=initial_quantity,
                user=actor,
                comment=inventory.INITIAL_STOCK_COMMENT,
                request=request,
            )
        else:
            inventory.evaluate_stock_alerts(product)
    product.refresh_from_db()
    return product


def update_product(
    *, actor: Any, product: Product, data: dict[str, Any], request: Request
) -> Product:
    """A new threshold, an archiving or a restore re-evaluates the stock alerts (an
    archived product keeps none open)."""
    from apps.inventory import services as inventory

    with transaction.atomic():
        product = _update(product, actor=actor, data=data, request=request)
        if {"min_threshold", "is_active"} & data.keys():
            inventory.evaluate_stock_alerts(product)
    return product


def delete_product(*, actor: Any, product: Product, request: Request) -> DeleteResult:
    """409 while stock remains; archived once movements or orders reference it."""
    return _delete(product, actor=actor, request=request)
