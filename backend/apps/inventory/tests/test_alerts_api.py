"""``alerts/`` and ``alerts/{id}/resolve/`` (``endpoints.md`` § 9)."""

from __future__ import annotations

from datetime import datetime

import pytest
import time_machine
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.tests.factories import ProductFactory
from apps.inventory.models import Alert, AlertType
from apps.inventory.tests.helpers import receive, sell, stocked

pytestmark = pytest.mark.django_db

URL = "/api/v1/alerts/"


def test_alert_body(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(50, manager_user, name="Riz parfumé 5 kg", min_threshold=50)

    body = manager_client.get(URL).json()["results"][0]

    assert body["product"] == {
        "id": product.pk,
        "reference": product.reference,
        "name": "Riz parfumé 5 kg",
        "quantity": 50,
        "min_threshold": 50,
        "stock_status": "low",
    }
    assert body["type"] == "LOW_STOCK"
    assert body["type_display"] == "Stock faible"
    assert body["message"] == "Stock faible : 50 unités pour un seuil de 50."
    assert body["context"] == {"quantity": 50, "min_threshold": 50}
    assert body["resolved_at"] is None
    assert body["resolved_by"] is None


def test_filter_open_resolved_and_dates(manager_client: APIClient, manager_user: User) -> None:
    tz = timezone.get_current_timezone()
    with time_machine.travel(datetime(2026, 12, 1, 10, 0, tzinfo=tz)):
        rice = stocked(10, manager_user, min_threshold=20)  # LOW_STOCK on the 1st
    with time_machine.travel(datetime(2026, 12, 5, 10, 0, tzinfo=tz)):
        receive(rice, 20, manager_user)  # resolved on the 5th
        oil = stocked(5, manager_user, min_threshold=10)  # LOW_STOCK on the 5th
        sell(oil, 5, manager_user)  # → OUT_OF_STOCK, LOW resolved

    open_ = manager_client.get(URL, {"status": "open"}).json()["results"]
    resolved = manager_client.get(URL, {"status": "resolved"}).json()["results"]
    out = manager_client.get(URL, {"type": "OUT_OF_STOCK"}).json()["results"]
    for_rice = manager_client.get(URL, {"product": rice.pk}).json()["results"]
    first_days = manager_client.get(URL, {"date_from": "2026-12-01", "date_to": "2026-12-04"})

    assert [a["type"] for a in open_] == ["OUT_OF_STOCK"]
    assert len(resolved) == 2
    assert all(a["resolved_by"] is None for a in resolved)  # automatic resolution
    assert [a["product"]["id"] for a in out] == [oil.pk]
    assert len(for_rice) == 1
    assert [a["product"]["id"] for a in first_days.json()["results"]] == [rice.pk]


def test_resolve_class_change_only(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(5, manager_user, min_threshold=10)
    stock_alert = Alert.objects.get(product=product)
    class_change = Alert.objects.create(
        product=product, type=AlertType.CLASS_CHANGE, message="Passé de la classe A à B."
    )

    refused = manager_client.post(f"{URL}{stock_alert.pk}/resolve/")
    resolved = manager_client.post(f"{URL}{class_change.pk}/resolve/")
    again = manager_client.post(f"{URL}{class_change.pk}/resolve/")

    assert refused.status_code == 409
    assert "enregistrez une entrée" in refused.json()["detail"]
    assert resolved.status_code == 200
    assert resolved.json()["resolved_by"]["id"] == manager_user.pk
    assert again.status_code == 409
    assert again.json()["detail"] == "Cette alerte est déjà résolue."
    assert manager_client.post(f"{URL}999999/resolve/").status_code == 404


def test_list_query_count(manager_client: APIClient, manager_user: User) -> None:
    stocked(1, manager_user, min_threshold=5)
    manager_client.get(URL)
    with CaptureQueriesContext(connection) as few:
        manager_client.get(URL)
    for _ in range(8):
        ProductFactory()  # created without movements: no alert yet
        stocked(2, manager_user, min_threshold=5)
    with CaptureQueriesContext(connection) as many:
        response = manager_client.get(URL)

    assert response.json()["count"] == 9
    assert len(many) == len(few) <= 3
