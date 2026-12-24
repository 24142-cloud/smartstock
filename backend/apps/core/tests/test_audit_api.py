"""``audit-logs/`` (``endpoints.md`` § 13): admin only, filters, French change details."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest
import time_machine
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.catalog.services import update_product
from apps.catalog.tests.factories import CategoryFactory, ProductFactory, SupplierFactory
from apps.core.models import AuditAction
from apps.core.services import record_audit
from apps.inventory.tests.helpers import receive, sell

pytestmark = pytest.mark.django_db

URL = "/api/v1/audit-logs/"


def at(day: date, hour: int = 10) -> Any:
    tz = timezone.get_current_timezone()
    return time_machine.travel(datetime(day.year, day.month, day.day, hour, tzinfo=tz), tick=False)


@pytest.fixture
def journal(admin_user: User, manager_user: User) -> dict[str, Any]:
    with at(date(2026, 12, 1)):
        supplier = SupplierFactory(name="Sahel Distribution")
        category = CategoryFactory(name="Épicerie")
        rice = ProductFactory(name="Riz", category=category, supplier=supplier)
        record_audit(actor=admin_user, action=AuditAction.CREATE, target=rice, changes={})
    with at(date(2026, 12, 10)):
        receive(rice, 40, manager_user)
    with at(date(2026, 12, 14)):
        sell(rice, 5, manager_user)
        other = CategoryFactory(name="Ménage")
        update_product(
            product=rice,
            data={"unit_price": Decimal("125.50"), "category": other},
            actor=admin_user,
            request=None,  # pyright: ignore[reportArgumentType] (no HTTP request in a test)
        )
    return {"rice": rice, "admin": admin_user, "manager": manager_user}


def test_only_admins_read_the_journal(
    admin_client: APIClient, manager_client: APIClient, journal: dict[str, Any]
) -> None:
    entry = admin_client.get(URL).json()["results"][0]["id"]

    assert admin_client.get(URL).status_code == 200
    assert manager_client.get(URL).status_code == 403
    assert manager_client.get(f"{URL}{entry}/").status_code == 403
    assert APIClient().get(URL).status_code == 401
    inactive = APIClient()
    inactive.force_authenticate(UserFactory(is_active=False, role="ADMIN"))
    assert inactive.get(URL).status_code == 403


def test_entries_newest_first_with_readable_labels(
    admin_client: APIClient, journal: dict[str, Any]
) -> None:
    results = admin_client.get(URL).json()["results"]

    assert [entry["action"] for entry in results] == [
        "UPDATE",
        "STOCK_MOVEMENT",
        "STOCK_MOVEMENT",
        "CREATE",
    ]
    update = results[0]
    assert update["actor"] == {
        "id": journal["admin"].pk,
        "full_name": journal["admin"].get_full_name(),
    }
    assert update["action_display"] == "Modification"
    assert update["target_type"] == "catalog.product"
    assert update["target_type_display"] == "Produit"
    assert update["target_id"] == journal["rice"].pk
    assert results[1]["target_type_display"] == "Mouvement de stock"


@pytest.mark.parametrize(
    ("query", "actions"),
    [
        ({"action": "STOCK_MOVEMENT"}, ["STOCK_MOVEMENT", "STOCK_MOVEMENT"]),
        ({"action": "CREATE,UPDATE"}, ["UPDATE", "CREATE"]),
        ({"target_type": "catalog.product"}, ["UPDATE", "CREATE"]),
        ({"date_from": "2026-12-10", "date_to": "2026-12-10"}, ["STOCK_MOVEMENT"]),
        ({"search": "riz"}, ["UPDATE", "STOCK_MOVEMENT", "STOCK_MOVEMENT", "CREATE"]),
        ({"search": "farine"}, []),
    ],
)
def test_filters(
    query: dict[str, str], actions: list[str], admin_client: APIClient, journal: dict[str, Any]
) -> None:
    results = admin_client.get(URL, query).json()["results"]

    assert [entry["action"] for entry in results] == actions


def test_filter_by_author_and_object(admin_client: APIClient, journal: dict[str, Any]) -> None:
    by_manager = admin_client.get(URL, {"actor": journal["manager"].pk}).json()
    by_object = admin_client.get(
        URL, {"target_type": "catalog.product", "target_id": journal["rice"].pk}
    ).json()

    assert by_manager["count"] == 2
    assert by_object["count"] == 2


def test_detail_shows_the_changes_in_french(
    admin_client: APIClient, journal: dict[str, Any]
) -> None:
    update, sale = admin_client.get(URL).json()["results"][:2]

    rows = admin_client.get(f"{URL}{update['id']}/").json()["change_rows"]
    movement = {
        row["label"]: row["after"]
        for row in admin_client.get(f"{URL}{sale['id']}/").json()["change_rows"]
    }

    assert sorted(rows, key=lambda row: row["field"]) == [
        {"field": "category", "label": "Catégorie", "before": "Épicerie", "after": "Ménage"},
        {
            "field": "unit_price",
            "label": "Prix unitaire",
            "before": f"{journal['rice'].unit_price:.2f}".replace(".", ","),
            "after": "125,50",
        },
    ]
    assert movement["Type de mouvement"] == "Sortie"
    assert movement["Motif"] == "Vente"
    assert movement["Quantité"] == "5"
    assert movement["Stock avant"] == "40"
    assert movement["Date du mouvement"] == "14/12/2026 10:00"
    assert movement["Produit"] == str(journal["rice"])


def test_list_query_count_does_not_grow(admin_client: APIClient, journal: dict[str, Any]) -> None:
    def count() -> int:
        with CaptureQueriesContext(connection) as queries:
            assert admin_client.get(URL).status_code == 200
        return len(queries)

    before = count()
    for _ in range(3):
        record_audit(actor=UserFactory(), action=AuditAction.LOGIN, target=journal["rice"])

    assert count() == before
