"""``products/`` (``endpoints.md`` § 6)."""

from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.catalog.tests.factories import CategoryFactory, ProductFactory, SupplierFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/products/"


def _body(**overrides: object) -> dict[str, object]:
    category = CategoryFactory(name="Alimentation")
    supplier = SupplierFactory(name="Société Mauritanienne de Distribution")
    return {
        "name": "Riz parfumé 5 kg",
        "reference": "prd-00012",
        "description": "Riz long grain",
        "category": category.pk,
        "supplier": supplier.pk,
        "unit_price": "450.00",
        "min_threshold": 50,
        **overrides,
    }


def _with_stock(quantity: int, **kwargs: object) -> Product:
    product = ProductFactory(**kwargs)
    Product.objects.filter(pk=product.pk).update(quantity=quantity)
    return product


def test_create_product(admin_client: APIClient) -> None:
    response = admin_client.post(URL, _body(), format="json")

    assert response.status_code == 201
    body = response.json()
    assert body["reference"] == "PRD-00012"
    assert body["quantity"] == 0
    assert body["stock_status"] == "out"
    assert body["stock_status_display"] == "Rupture"
    assert body["category"]["name"] == "Alimentation"
    assert body["effective_lead_time_days"] == 7


def test_duplicate_reference_400(admin_client: APIClient) -> None:
    ProductFactory(reference="PRD-00012")

    response = admin_client.post(URL, _body(), format="json")

    assert response.status_code == 400
    assert response.json()["errors"] == {"reference": ["Cette référence est déjà utilisée."]}


def test_archived_category_400(admin_client: APIClient) -> None:
    body = _body()
    CategoryFactory._meta.model.objects.filter(pk=body["category"]).update(is_active=False)

    response = admin_client.post(URL, body, format="json")

    assert response.status_code == 400
    assert response.json()["errors"]["category"] == [
        "La catégorie « Alimentation » est archivée : restaurez-la ou choisissez-en une autre."
    ]


def test_validation_messages_are_in_french(admin_client: APIClient) -> None:
    response = admin_client.post(
        URL,
        _body(unit_price="-1", min_threshold=-2, lead_time_days=0, category=999999),
        format="json",
    )

    assert response.json()["errors"] == {
        "unit_price": ["Le prix ne peut pas être négatif."],
        "min_threshold": ["Le seuil ne peut pas être négatif."],
        "lead_time_days": ["Le délai doit être d'au moins 1 jour."],
        "category": ["Cette catégorie n'existe pas."],
    }


def test_update_product(admin_client: APIClient) -> None:
    product = ProductFactory(unit_price=Decimal("450.00"), lead_time_days=None)

    response = admin_client.patch(
        f"{URL}{product.pk}/", {"unit_price": "475.50", "lead_time_days": 3}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["unit_price"] == "475.50"
    assert response.json()["effective_lead_time_days"] == 3


def test_quantity_not_writable_400(admin_client: APIClient) -> None:
    product = ProductFactory()

    response = admin_client.patch(f"{URL}{product.pk}/", {"quantity": 500}, format="json")

    assert response.status_code == 400
    assert response.json()["errors"] == {
        "quantity": ["La quantité se modifie uniquement par un mouvement de stock."]
    }
    assert Product.objects.get(pk=product.pk).quantity == 0


def test_change_supplier(admin_client: APIClient) -> None:
    product = ProductFactory()
    other = SupplierFactory(name="Atlantique Import")

    response = admin_client.patch(f"{URL}{product.pk}/", {"supplier": other.pk}, format="json")

    assert response.json()["supplier"]["name"] == "Atlantique Import"


def test_restore_refused_while_category_archived(admin_client: APIClient) -> None:
    product = ProductFactory(is_active=False)
    product.category.is_active = False
    product.category.save()

    response = admin_client.patch(f"{URL}{product.pk}/", {"is_active": True}, format="json")

    assert response.status_code == 400
    assert "category" in response.json()["errors"]


def test_list_paginated_format(manager_client: APIClient) -> None:
    ProductFactory.create_batch(30)

    body = manager_client.get(URL, {"page_size": 25}).json()

    assert body["count"] == 30
    assert len(body["results"]) == 25
    assert body["next"].endswith("page=2&page_size=25")
    assert set(body["results"][0]) == {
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
    }


def test_list_query_count(manager_client: APIClient) -> None:
    ProductFactory.create_batch(20)

    with CaptureQueriesContext(connection) as queries:
        manager_client.get(URL)

    assert len(queries) == 2


def test_detail_fields(manager_client: APIClient) -> None:
    product = _with_stock(42, unit_price=Decimal("450.00"), min_threshold=50, lead_time_days=None)

    body = manager_client.get(f"{URL}{product.pk}/").json()

    assert body["stock_value"] == "18900.00"
    assert body["description"] == product.description
    assert body["lead_time_days"] is None
    assert body["effective_lead_time_days"] == product.supplier.lead_time_days
    assert {"created_at", "updated_at", "category", "supplier"} <= set(body)


def test_quantity_and_stock_status_exposed(manager_client: APIClient) -> None:
    _with_stock(0, reference="A-OUT", min_threshold=10)
    _with_stock(10, reference="B-LOW", min_threshold=10)
    _with_stock(11, reference="C-OK", min_threshold=10)

    results = manager_client.get(URL, {"ordering": "reference"}).json()["results"]

    assert [(p["quantity"], p["stock_status"]) for p in results] == [
        (0, "out"),
        (10, "low"),
        (11, "ok"),
    ]


@pytest.mark.parametrize(
    ("status", "expected"),
    [("out", ["A-OUT"]), ("low", ["B-LOW"]), ("ok", ["C-OK"]), ("low,out", ["A-OUT", "B-LOW"])],
)
def test_filter_by_stock_status(
    manager_client: APIClient, status: str, expected: list[str]
) -> None:
    _with_stock(0, reference="A-OUT", min_threshold=10)
    _with_stock(10, reference="B-LOW", min_threshold=10)
    _with_stock(11, reference="C-OK", min_threshold=10)

    body = manager_client.get(URL, {"stock_status": status, "ordering": "reference"}).json()

    assert [p["reference"] for p in body["results"]] == expected


def test_invalid_filter_400(manager_client: APIClient) -> None:
    response = manager_client.get(URL, {"stock_status": "vide"})

    assert response.status_code == 400
    assert response.json()["type"] == "validation_error"
    assert "stock_status" in response.json()["errors"]


def test_search_by_name_and_reference_case_insensitive(manager_client: APIClient) -> None:
    ProductFactory(name="Riz parfumé 5 kg", reference="ALI-00012")
    ProductFactory(name="Huile végétale 1 L", reference="ALI-00020")

    def found(term: str) -> list[str]:
        return [p["reference"] for p in manager_client.get(URL, {"search": term}).json()["results"]]

    assert found("RIZ PARF") == ["ALI-00012"]
    assert found("ali-0002") == ["ALI-00020"]


def test_filter_by_category(manager_client: APIClient) -> None:
    drinks, food, hygiene = CategoryFactory(), CategoryFactory(), CategoryFactory()
    ProductFactory(category=drinks, reference="B-1")
    ProductFactory(category=food, reference="F-1")
    ProductFactory(category=hygiene, reference="H-1")

    body = manager_client.get(URL, {"category": f"{drinks.pk},{food.pk}", "ordering": "reference"})

    assert [p["reference"] for p in body.json()["results"]] == ["B-1", "F-1"]


def test_filter_by_supplier(manager_client: APIClient) -> None:
    supplier = SupplierFactory()
    ProductFactory(supplier=supplier, reference="S-1")
    ProductFactory(reference="X-1")

    body = manager_client.get(URL, {"supplier": supplier.pk}).json()

    assert [p["reference"] for p in body["results"]] == ["S-1"]


def test_archived_products_on_request(manager_client: APIClient) -> None:
    ProductFactory(reference="ACTIF")
    ProductFactory(reference="ARCHIVE", is_active=False)

    body = manager_client.get(URL, {"is_active": "false"}).json()

    assert [p["reference"] for p in body["results"]] == ["ARCHIVE"]


def test_ordering_by_stock_value(manager_client: APIClient) -> None:
    _with_stock(10, reference="CHEAP", unit_price=Decimal("100"))
    _with_stock(10, reference="DEAR", unit_price=Decimal("900"))

    body = manager_client.get(URL, {"ordering": "-stock_value"}).json()

    assert [p["reference"] for p in body["results"]] == ["DEAR", "CHEAP"]


def test_delete_product(admin_client: APIClient) -> None:
    product = ProductFactory()
    stocked = _with_stock(5)

    assert admin_client.delete(f"{URL}{product.pk}/").status_code == 204
    conflict = admin_client.delete(f"{URL}{stocked.pk}/")
    assert conflict.status_code == 409
    assert conflict.json()["detail"].startswith(
        "Impossible de supprimer ce produit : il reste 5 unités en stock."
    )


def test_create_product_with_initial_quantity(admin_client: APIClient) -> None:
    response = admin_client.post(URL, _body(initial_quantity=80), format="json")

    assert response.status_code == 201, response.content
    body = response.json()
    assert body["quantity"] == 80
    assert body["stock_status"] == "ok"
    assert body["open_alerts"] == []
    assert "initial_quantity" not in body


@pytest.mark.parametrize("value", [0, -5])
def test_initial_quantity_must_be_positive_400(admin_client: APIClient, value: int) -> None:
    response = admin_client.post(URL, _body(initial_quantity=value), format="json")

    assert response.status_code == 400
    assert response.json()["errors"] == {
        "initial_quantity": ["Le stock initial doit être d'au moins 1 unité (laissez vide sinon)."]
    }


def test_patch_ignores_initial_quantity(admin_client: APIClient) -> None:
    product = ProductFactory()

    response = admin_client.patch(
        f"{URL}{product.pk}/", {"initial_quantity": 50, "min_threshold": 8}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["quantity"] == 0
    assert response.json()["min_threshold"] == 8


def test_detail_lists_open_alerts(admin_client: APIClient) -> None:
    response = admin_client.post(URL, _body(), format="json")  # no stock: out of stock

    alerts = response.json()["open_alerts"]
    assert len(alerts) == 1
    assert alerts[0]["type"] == "OUT_OF_STOCK"
    assert alerts[0]["type_display"] == "Rupture de stock"
    assert set(alerts[0]) == {"id", "type", "type_display", "message", "created_at"}
