"""``purchase-orders/``, ``suppliers/{id}/supply-history/``, ``suppliers/{id}/lead-time-stats/``
and the order fields of products, suppliers and movements (``endpoints.md`` § 5 to 8)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import Product, Supplier
from apps.catalog.tests.factories import ProductFactory, SupplierFactory
from apps.inventory.models import OrderStatus, PurchaseOrder
from apps.inventory.services import cancel_purchase_order, receive_purchase_order
from apps.inventory.tests.helpers import order, receive

pytestmark = pytest.mark.django_db

URL = "/api/v1/purchase-orders/"


@pytest.fixture
def supplier() -> Supplier:
    return SupplierFactory(name="Sahel Distribution", lead_time_days=7)


@pytest.fixture
def rice(supplier: Supplier) -> Product:
    return ProductFactory(
        name="Riz parfumé 5 kg", reference="EPI-00012", supplier=supplier, unit_price=Decimal("410")
    )


@pytest.fixture
def oil(supplier: Supplier) -> Product:
    return ProductFactory(
        name="Huile végétale 5 L",
        reference="EPI-00015",
        supplier=supplier,
        unit_price=Decimal("405"),
    )


def _errors(response: Any, status: int = 400) -> dict[str, Any]:
    assert response.status_code == status, response.content
    return response.json()["errors"]


def _lines(body: dict[str, Any]) -> dict[str, int]:
    return {line["product"]["name"]: line["id"] for line in body["lines"]}


# ─── Create ───────────────────────────────────────────────────────────


def test_create_returns_the_detail(
    manager_client: APIClient, supplier: Supplier, rice: Product, oil: Product
) -> None:
    response = manager_client.post(
        URL,
        {
            "supplier": supplier.pk,
            "notes": "Livraison au dépôt",
            "lines": [
                {"product": rice.pk, "quantity": 200, "unit_cost": "400.00"},
                {"product": oil.pk, "quantity": 60},
            ],
        },
        format="json",
    )

    assert response.status_code == 201, response.content
    body = response.json()
    assert body["number"].startswith("CMD-")
    assert (body["status"], body["status_display"]) == ("PENDING", "En attente")
    assert (body["lines_count"], body["total_qty"], body["received_qty"]) == (2, 260, 0)
    assert body["total_cost"] == "104300.00"  # 200 at 400 plus 60 at 405
    assert body["expected_at"] == str(timezone.localdate() + timedelta(days=7))
    assert body["is_overdue"] is False
    assert body["created_by"]["full_name"]
    assert [
        (line["quantity"], line["remaining_qty"], line["unit_cost"], line["line_total"])
        for line in body["lines"]
    ] == [(200, 200, "400.00", "80000.00"), (60, 60, "405.00", "24300.00")]
    assert body["lines"][0]["recommendation_id"] is None
    assert body["receptions"] == []


def test_create_validation_errors_point_at_the_line(
    manager_client: APIClient, supplier: Supplier, rice: Product
) -> None:
    other = ProductFactory(name="Thé vert 500 g")

    errors = _errors(
        manager_client.post(
            URL,
            {
                "supplier": supplier.pk,
                "lines": [
                    {"product": rice.pk, "quantity": 2},
                    {"product": other.pk, "quantity": 1},
                ],
            },
            format="json",
        )
    )
    assert errors == {
        "lines": {"1": {"product": ["Ce produit n'est pas fourni par Sahel Distribution."]}}
    }

    errors = _errors(
        manager_client.post(
            URL,
            {"supplier": supplier.pk, "lines": [{"product": rice.pk, "quantity": 0}]},
            format="json",
        )
    )
    assert errors == {"lines": {"0": {"quantity": ["La quantité doit être au moins 1."]}}}

    errors = _errors(
        manager_client.post(URL, {"supplier": supplier.pk, "lines": []}, format="json")
    )
    assert errors == {"lines": ["Ajoutez au moins une ligne."]}

    yesterday = timezone.localdate() - timedelta(days=1)
    errors = _errors(
        manager_client.post(
            URL,
            {
                "supplier": supplier.pk,
                "expected_at": str(yesterday),
                "lines": [{"product": rice.pk, "quantity": 1}],
            },
            format="json",
        )
    )
    assert errors == {"expected_at": ["La livraison prévue ne peut pas être passée."]}

    too_far = timezone.localdate() + timedelta(days=366)
    errors = _errors(
        manager_client.post(
            URL,
            {
                "supplier": supplier.pk,
                "expected_at": str(too_far),
                "lines": [{"product": rice.pk, "quantity": 1}],
            },
            format="json",
        )
    )
    assert errors == {"expected_at": ["La livraison prévue ne peut pas être à plus d'un an."]}


def test_create_with_an_archived_product_is_a_conflict(
    manager_client: APIClient, supplier: Supplier, rice: Product
) -> None:
    Product.objects.filter(pk=rice.pk).update(is_active=False)

    response = manager_client.post(
        URL,
        {"supplier": supplier.pk, "lines": [{"product": rice.pk, "quantity": 2}]},
        format="json",
    )

    assert response.status_code == 409
    assert "archivé" in response.json()["detail"]


# ─── Edit ─────────────────────────────────────────────────────────────


def test_patch_replaces_lines_while_pending_then_refuses(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product, oil: Product
) -> None:
    po = order(supplier, [(rice, 10)], manager_user)

    response = manager_client.patch(
        f"{URL}{po.pk}/",
        {"lines": [{"product": oil.pk, "quantity": 5}], "notes": "Corrigée"},
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert list(_lines(body)) == ["Huile végétale 5 L"]
    assert body["notes"] == "Corrigée"

    receive_purchase_order(order_id=po.pk, lines=[(body["lines"][0]["id"], 1)], user=manager_user)
    response = manager_client.patch(
        f"{URL}{po.pk}/", {"lines": [{"product": oil.pk, "quantity": 9}]}, format="json"
    )
    assert response.status_code == 409
    assert "première réception" in response.json()["errors"]["lines"][0]


def test_put_and_delete_are_not_allowed(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product
) -> None:
    po = order(supplier, [(rice, 10)], manager_user)

    assert manager_client.put(f"{URL}{po.pk}/", {}, format="json").status_code == 405
    assert manager_client.delete(f"{URL}{po.pk}/").status_code == 405
    assert PurchaseOrder.objects.filter(pk=po.pk).exists()


# ─── Receive ──────────────────────────────────────────────────────────


def test_receive_partially_then_completely(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product, oil: Product
) -> None:
    po = order(supplier, [(rice, 200), (oil, 60)], manager_user)
    PurchaseOrder.objects.filter(pk=po.pk).update(ordered_at=timezone.now() - timedelta(days=5))
    ids = _lines(manager_client.get(f"{URL}{po.pk}/").json())

    response = manager_client.post(
        f"{URL}{po.pk}/receive/",
        {
            "lines": [
                {"line": ids["Riz parfumé 5 kg"], "quantity": 120},
                {"line": ids["Huile végétale 5 L"], "quantity": 0},
            ]
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert (body["status"], body["status_display"]) == ("PARTIALLY_RECEIVED", "Partiellement reçue")
    assert body["received_qty"] == 120
    assert len(body["receptions"]) == 1
    reception = body["receptions"][0]
    assert reception["quantity"] == 120
    assert reception["purchase_order_line"] == {
        "id": ids["Riz parfumé 5 kg"],
        "order_id": po.pk,
        "order_number": po.number,
    }

    received_at = timezone.now() - timedelta(days=1)
    response = manager_client.post(
        f"{URL}{po.pk}/receive/",
        {
            "received_at": received_at.isoformat(),
            "comment": "Livré par camion",
            "lines": [
                {"line": ids["Riz parfumé 5 kg"], "quantity": 80},
                {"line": ids["Huile végétale 5 L"], "quantity": 60},
            ],
        },
        format="json",
    )
    body = response.json()
    assert (body["status"], body["received_qty"]) == ("RECEIVED", 260)
    assert body["received_at"] is not None
    comments = {(row["quantity"], row["comment"]) for row in body["receptions"]}
    assert comments == {
        (120, f"Réception de la commande {po.number}"),
        (80, "Livré par camion"),
        (60, "Livré par camion"),
    }
    rice.refresh_from_db()
    assert rice.quantity == 200


def test_receive_errors(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product
) -> None:
    po = order(supplier, [(rice, 10)], manager_user)
    line = po.lines.get().pk  # pyright: ignore[reportAttributeAccessIssue]
    path = f"{URL}{po.pk}/receive/"

    assert _errors(
        manager_client.post(path, {"lines": [{"line": line, "quantity": 11}]}, format="json")
    ) == {"lines": {"0": {"quantity": ["Reste à recevoir : 10 unités."]}}}
    assert _errors(
        manager_client.post(path, {"lines": [{"line": line, "quantity": 0}]}, format="json")
    ) == {"lines": ["Saisissez au moins une quantité à recevoir."]}
    future = (timezone.now() + timedelta(hours=1)).isoformat()
    assert _errors(
        manager_client.post(
            path, {"received_at": future, "lines": [{"line": line, "quantity": 1}]}, format="json"
        )
    ) == {"received_at": ["La date ne peut pas être dans le futur."]}

    cancel_purchase_order(order_id=po.pk, reason="Doublon", user=manager_user)
    response = manager_client.post(path, {"lines": [{"line": line, "quantity": 1}]}, format="json")
    assert response.status_code == 409
    assert response.json()["detail"] == "Cette commande est déjà réceptionnée ou annulée."


# ─── Cancel ───────────────────────────────────────────────────────────


def test_cancel_needs_a_reason_and_an_open_order(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product
) -> None:
    po = order(supplier, [(rice, 10)], manager_user)
    path = f"{URL}{po.pk}/cancel/"

    assert _errors(manager_client.post(path, {"reason": "  "}, format="json")) == {
        "reason": ["Indiquez le motif de l'annulation."]
    }
    response = manager_client.post(path, {"reason": "Fournisseur en rupture"}, format="json")
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["status_display"]) == ("CANCELLED", "Annulée")
    assert body["notes"] == "Annulation : Fournisseur en rupture"

    assert manager_client.post(path, {"reason": "Encore"}, format="json").status_code == 409


# ─── List ─────────────────────────────────────────────────────────────


def test_list_filters_and_search(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product, oil: Product
) -> None:
    late = order(supplier, [(rice, 10), (oil, 4)], manager_user)
    PurchaseOrder.objects.filter(pk=late.pk).update(
        expected_at=timezone.localdate() - timedelta(days=2)
    )
    oil_only = order(supplier, [(oil, 6)], manager_user)
    other_supplier = SupplierFactory()
    elsewhere = order(other_supplier, [(ProductFactory(supplier=other_supplier), 3)], manager_user)
    cancel_purchase_order(order_id=elsewhere.pk, reason="Doublon", user=manager_user)

    def numbers(query: str) -> list[str]:
        response = manager_client.get(f"{URL}?{query}")
        assert response.status_code == 200, response.content
        return [row["number"] for row in response.json()["results"]]

    assert numbers("") == [elsewhere.number, oil_only.number, late.number]
    assert numbers("status=PENDING") == [oil_only.number, late.number]
    assert numbers("status=CANCELLED") == [elsewhere.number]
    assert numbers(f"supplier={supplier.pk}") == [oil_only.number, late.number]
    assert numbers(f"product={rice.pk}") == [late.number]
    assert numbers("overdue=true") == [late.number]
    assert numbers("search=EPI-00015") == [oil_only.number, late.number]
    assert numbers("ordering=total_cost")[-1] == late.number
    today = timezone.localdate()
    assert len(numbers(f"date_from={today}&date_to={today}")) == 3
    row = manager_client.get(f"{URL}?search={late.number}").json()["results"][0]
    assert (row["lines_count"], row["total_qty"], row["is_overdue"]) == (2, 14, True)
    assert row["total_cost"] == "5720.00"


def test_list_query_count_does_not_grow(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product, oil: Product
) -> None:
    order(supplier, [(rice, 1)], manager_user)
    with CaptureQueriesContext(connection) as one:
        manager_client.get(URL)
    for _ in range(5):
        order(supplier, [(rice, 1), (oil, 2)], manager_user)
    with CaptureQueriesContext(connection) as six:
        response = manager_client.get(URL)

    assert response.json()["count"] == 6
    assert len(six) == len(one)


# ─── Supplier, product and movement fields ────────────────────────────


def test_supply_history_lists_the_supplier_entries(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product
) -> None:
    po = order(supplier, [(rice, 50)], manager_user)
    PurchaseOrder.objects.filter(pk=po.pk).update(ordered_at=timezone.now() - timedelta(days=3))
    receive_purchase_order(order_id=po.pk, lines=[(po.lines.get().pk, 50)], user=manager_user)  # pyright: ignore[reportAttributeAccessIssue]
    receive(rice, 7, manager_user)  # a direct entry, without order
    receive(ProductFactory(), 3, manager_user)  # another supplier

    response = manager_client.get(f"/api/v1/suppliers/{supplier.pk}/supply-history/")

    assert response.status_code == 200
    rows = response.json()["results"]
    assert [row["quantity"] for row in rows] == [7, 50]
    direct, received = rows
    assert (direct["purchase_order"], direct["unit_cost"], direct["total_cost"]) == (
        None,
        None,
        None,
    )
    assert received["purchase_order"]["number"] == po.number
    assert received["purchase_order"]["status"] == "RECEIVED"
    assert (received["unit_cost"], received["total_cost"]) == ("410.00", "20500.00")
    assert received["product"]["reference"] == "EPI-00012"
    filtered = manager_client.get(
        f"/api/v1/suppliers/{supplier.pk}/supply-history/?date_from=2000-01-02&date_to=2000-01-01"
    )
    assert filtered.status_code == 400


def test_lead_time_stats_endpoint(manager_client: APIClient, supplier: Supplier) -> None:
    response = manager_client.get(f"/api/v1/suppliers/{supplier.pk}/lead-time-stats/?months=3")

    assert response.status_code == 200
    body = response.json()
    assert (body["declared_days"], body["source"], body["effective_days"]) == (7, "DECLARED", 7.0)
    assert len(body["monthly"]) == 3
    assert (
        manager_client.get(f"/api/v1/suppliers/{supplier.pk}/lead-time-stats/?months=0").status_code
        == 400
    )


def test_order_counts_on_supplier_and_product(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product
) -> None:
    po = order(supplier, [(rice, 40)], manager_user)
    receive_purchase_order(order_id=po.pk, lines=[(po.lines.get().pk, 15)], user=manager_user)  # pyright: ignore[reportAttributeAccessIssue]
    order(supplier, [(rice, 10)], manager_user)

    assert manager_client.get(f"/api/v1/products/{rice.pk}/").json()["quantity_on_order"] == 35
    assert (
        manager_client.get(f"/api/v1/suppliers/{supplier.pk}/").json()["pending_orders_count"] == 2
    )
    listed = manager_client.get("/api/v1/suppliers/").json()["results"]
    assert {row["id"]: row["product_count"] for row in listed}[supplier.pk] == 1


def test_movements_filter_by_order(
    manager_client: APIClient, manager_user: User, supplier: Supplier, rice: Product, oil: Product
) -> None:
    po = order(supplier, [(rice, 5), (oil, 5)], manager_user)
    lines = {line.product_id: line.pk for line in po.lines.all()}  # pyright: ignore[reportAttributeAccessIssue]
    receive_purchase_order(
        order_id=po.pk, lines=[(lines[rice.pk], 5), (lines[oil.pk], 2)], user=manager_user
    )
    receive(rice, 1, manager_user)

    response = manager_client.get(f"/api/v1/movements/?purchase_order={po.pk}")

    rows = response.json()["results"]
    assert len(rows) == 2
    assert {row["purchase_order_line"]["order_number"] for row in rows} == {po.number}


def test_delete_product_on_an_open_order_is_a_conflict(
    admin_client: APIClient, admin_user: User, supplier: Supplier, rice: Product
) -> None:
    po = order(supplier, [(rice, 5)], admin_user)

    response = admin_client.delete(f"/api/v1/products/{rice.pk}/")

    assert response.status_code == 409
    assert po.number in response.json()["detail"]
    assert PurchaseOrder.objects.get(pk=po.pk).status == OrderStatus.PENDING
