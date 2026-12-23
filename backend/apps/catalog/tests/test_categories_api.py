"""``categories/`` (``endpoints.md`` § 4)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.catalog.models import Category
from apps.catalog.tests.factories import CategoryFactory, ProductFactory
from apps.core.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db

URL = "/api/v1/categories/"


def test_create(admin_client: APIClient) -> None:
    response = admin_client.post(URL, {"name": "  Boissons ", "description": "Eaux et jus"})

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Boissons"
    assert body["product_count"] == 0
    assert body["is_active"] is True
    assert AuditLog.objects.get(action=AuditAction.CREATE).target_id == body["id"]


def test_duplicate_name_case_insensitive_400(admin_client: APIClient) -> None:
    CategoryFactory(name="Boissons")

    response = admin_client.post(URL, {"name": "BOISSONS"})

    assert response.status_code == 400
    assert response.json()["errors"] == {"name": ["Une catégorie porte déjà ce nom."]}


def test_missing_name_is_reported_in_french(admin_client: APIClient) -> None:
    response = admin_client.post(URL, {})

    assert response.status_code == 400
    assert response.json()["errors"]["name"] == ["Ce champ est obligatoire."]


def test_update(admin_client: APIClient) -> None:
    category = CategoryFactory(name="Hygiène")

    response = admin_client.patch(f"{URL}{category.pk}/", {"description": "Savons, dentifrices"})

    assert response.status_code == 200
    assert response.json()["description"] == "Savons, dentifrices"


def test_rename_to_its_own_name_in_another_case(admin_client: APIClient) -> None:
    category = CategoryFactory(name="hygiène")

    response = admin_client.patch(f"{URL}{category.pk}/", {"name": "Hygiène"})

    assert response.status_code == 200


def test_product_count_annotation(admin_client: APIClient) -> None:
    category = CategoryFactory(name="Alimentation")
    ProductFactory.create_batch(3, category=category)
    ProductFactory(category=category, is_active=False)

    body = admin_client.get(f"{URL}{category.pk}/").json()

    assert body["product_count"] == 3


def test_list_shows_active_by_default_and_archived_on_request(manager_client: APIClient) -> None:
    CategoryFactory(name="Alimentation")
    CategoryFactory(name="Ancienne gamme", is_active=False)

    active = manager_client.get(URL).json()
    archived = manager_client.get(URL, {"is_active": "false"}).json()

    assert [c["name"] for c in active["results"]] == ["Alimentation"]
    assert [c["name"] for c in archived["results"]] == ["Ancienne gamme"]


def test_archived_category_detail_still_answers(manager_client: APIClient) -> None:
    category = CategoryFactory(is_active=False)

    assert manager_client.get(f"{URL}{category.pk}/").status_code == 200


def test_search_and_ordering_by_product_count(manager_client: APIClient) -> None:
    small = CategoryFactory(name="Boissons")
    big = CategoryFactory(name="Boulangerie")
    ProductFactory.create_batch(2, category=big)
    ProductFactory(category=small)
    CategoryFactory(name="Hygiène")

    body = manager_client.get(URL, {"search": "bo", "ordering": "-product_count"}).json()

    assert [c["name"] for c in body["results"]] == ["Boulangerie", "Boissons"]


def test_list_query_count(manager_client: APIClient) -> None:
    for _ in range(5):
        ProductFactory.create_batch(2, category=CategoryFactory())

    with CaptureQueriesContext(connection) as queries:
        response = manager_client.get(URL)

    assert response.status_code == 200
    assert len(queries) == 2  # count + page, product counts annotated in SQL


def test_delete_empty_204(admin_client: APIClient) -> None:
    category = CategoryFactory()

    response = admin_client.delete(f"{URL}{category.pk}/")

    assert response.status_code == 204
    assert not Category.objects.filter(pk=category.pk).exists()


def test_delete_with_archived_products_archives_200(admin_client: APIClient) -> None:
    product = ProductFactory(is_active=False)

    response = admin_client.delete(f"{URL}{product.category_id}/")

    assert response.status_code == 200
    body = response.json()
    assert body["result"] == "archived"
    assert body["object"]["is_active"] is False
    assert body["object"]["id"] == product.category_id


def test_delete_with_active_products_409_message_gives_count(admin_client: APIClient) -> None:
    category = CategoryFactory()
    ProductFactory.create_batch(3, category=category)

    response = admin_client.delete(f"{URL}{category.pk}/")

    assert response.status_code == 409
    assert response.json() == {
        "type": "conflict",
        "detail": "Impossible de supprimer cette catégorie : 3 produits actifs y sont "
        "rattachés. Archivez-les ou changez-les de catégorie.",
        "errors": {},
    }


def test_restore_archived_category(admin_client: APIClient) -> None:
    category = CategoryFactory(is_active=False)

    response = admin_client.patch(f"{URL}{category.pk}/", {"is_active": True}, format="json")

    assert response.status_code == 200
    assert response.json()["is_active"] is True


def test_products_of_category(manager_client: APIClient) -> None:
    category = CategoryFactory()
    ProductFactory(category=category, name="Eau minérale 1,5 L", reference="BOI-001")
    ProductFactory(category=category, name="Jus d'orange 1 L", reference="BOI-002")
    ProductFactory(category=category, name="Ancien soda", reference="BOI-003", is_active=False)
    ProductFactory(name="Riz 5 kg")

    body = manager_client.get(f"{URL}{category.pk}/products/", {"search": "boi"}).json()

    assert body["count"] == 2
    assert [p["reference"] for p in body["results"]] == ["BOI-001", "BOI-002"]
    assert manager_client.get(f"{URL}999999/products/").status_code == 404


def test_manager_cannot_write(manager_client: APIClient) -> None:
    category = CategoryFactory()

    responses = [
        manager_client.post(URL, {"name": "Boissons"}),
        manager_client.patch(f"{URL}{category.pk}/", {"name": "Autre"}),
        manager_client.delete(f"{URL}{category.pk}/"),
    ]

    assert [r.status_code for r in responses] == [403, 403, 403]
    assert Category.objects.get(pk=category.pk).name == category.name
