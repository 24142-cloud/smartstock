"""``suppliers/`` (``endpoints.md`` § 5)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.catalog.models import Supplier
from apps.catalog.tests.factories import ProductFactory, SupplierFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/suppliers/"
VALID = {
    "name": "Sahel Distribution",
    "contact_person": "Mariem Mint Ahmed",
    "phone": "+22245251010",
    "email": "Commandes@Sahel.mr",
    "address": "Zone industrielle, Nouakchott",
    "lead_time_days": 5,
}


def test_create(admin_client: APIClient) -> None:
    response = admin_client.post(URL, VALID)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "commandes@sahel.mr"
    assert body["lead_time_days"] == 5
    assert body["product_count"] == 0


def test_phone_format_validation(admin_client: APIClient) -> None:
    response = admin_client.post(URL, {**VALID, "phone": "45 25 10 10"})

    assert response.status_code == 400
    assert response.json()["errors"] == {
        "phone": ["Saisissez un numéro au format +222 suivi de 8 chiffres."]
    }


@pytest.mark.parametrize(
    ("days", "message"),
    [
        (0, "Le délai doit être d'au moins 1 jour."),
        (400, "Le délai ne peut pas dépasser 365 jours."),
    ],
)
def test_lead_time_range(admin_client: APIClient, days: int, message: str) -> None:
    response = admin_client.post(URL, {**VALID, "lead_time_days": days})

    assert response.json()["errors"] == {"lead_time_days": [message]}


def test_duplicate_name_400(admin_client: APIClient) -> None:
    SupplierFactory(name="Sahel Distribution")

    response = admin_client.post(URL, {**VALID, "name": "sahel distribution"})

    assert response.json()["errors"] == {"name": ["Un fournisseur porte déjà ce nom."]}


def test_update(admin_client: APIClient) -> None:
    supplier = SupplierFactory()

    response = admin_client.patch(f"{URL}{supplier.pk}/", {"lead_time_days": 12})

    assert response.status_code == 200
    assert response.json()["lead_time_days"] == 12


def test_delete_rules(admin_client: APIClient) -> None:
    empty = SupplierFactory()
    with_archived = ProductFactory(is_active=False).supplier
    with_active = ProductFactory().supplier

    assert admin_client.delete(f"{URL}{empty.pk}/").status_code == 204
    archived = admin_client.delete(f"{URL}{with_archived.pk}/")
    assert archived.status_code == 200
    assert archived.json()["result"] == "archived"
    conflict = admin_client.delete(f"{URL}{with_active.pk}/")
    assert conflict.status_code == 409
    assert "1 produit actif lui est associé" in conflict.json()["detail"]
    assert not Supplier.objects.filter(pk=empty.pk).exists()


def test_list_with_counts_query_count(manager_client: APIClient) -> None:
    for _ in range(4):
        ProductFactory.create_batch(3, supplier=SupplierFactory())

    with CaptureQueriesContext(connection) as queries:
        body = manager_client.get(URL).json()

    assert len(queries) == 2
    assert {s["product_count"] for s in body["results"]} == {3}


def test_search_by_contact_phone_and_email(manager_client: APIClient) -> None:
    SupplierFactory(name="Sahel Distribution", contact_person="Mariem", phone="+22245251010")
    SupplierFactory(name="Atlantique Import", email="ventes@atlantique.mr")

    def names(term: str) -> list[str]:
        return [s["name"] for s in manager_client.get(URL, {"search": term}).json()["results"]]

    assert names("mariem") == ["Sahel Distribution"]
    assert names("4525") == ["Sahel Distribution"]
    assert names("atlantique.mr") == ["Atlantique Import"]
