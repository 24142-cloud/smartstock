"""``notifications/summary/`` (``endpoints.md`` § 13): the header bell."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.inventory.models import Alert
from apps.inventory.selectors import NOTIFICATION_ITEMS
from apps.inventory.tests.helpers import receive, sell, stocked

pytestmark = pytest.mark.django_db

URL = "/api/v1/notifications/summary/"


def test_summary_counts_open_alerts_and_high_risk_anomalies(
    manager_client: APIClient, manager_user: User
) -> None:
    rice = stocked(42, manager_user, name="Riz parfumé 5 kg", min_threshold=50)
    oil = stocked(3, manager_user, name="Huile végétale 1 L", min_threshold=10)
    sell(oil, 3, manager_user)
    sugar = stocked(5, manager_user, min_threshold=10)
    receive(sugar, 50, manager_user)  # resolved: not counted

    body = manager_client.get(URL).json()

    assert body["open_alerts_count"] == 2
    assert body["out_of_stock_count"] == 1
    assert body["low_stock_count"] == 1
    assert body["new_high_risk_anomalies_count"] == 0  # anomaly detection: Phase 7
    assert body["items"][0] == {
        "kind": "ALERT",
        "id": Alert.objects.get(product=oil, resolved_at__isnull=True).pk,
        "severity": "danger",
        "title": "Rupture de stock",
        "message": "Huile végétale 1 L : plus aucune unité en stock.",
        "created_at": body["items"][0]["created_at"],
        "link": f"/produits/{oil.pk}",
    }
    assert body["items"][1]["severity"] == "warning"
    assert body["items"][1]["title"] == "Stock faible"
    assert body["items"][1]["message"] == "Riz parfumé 5 kg : 42 unités (seuil 50)."
    assert body["items"][1]["link"] == f"/produits/{rice.pk}"


def test_summary_lists_the_most_recent_items_only(
    manager_client: APIClient, manager_user: User
) -> None:
    for _ in range(NOTIFICATION_ITEMS + 3):
        stocked(1, manager_user, min_threshold=5)

    body = manager_client.get(URL).json()

    assert body["open_alerts_count"] == NOTIFICATION_ITEMS + 3
    assert len(body["items"]) == NOTIFICATION_ITEMS


def test_summary_needs_authentication(api_client: APIClient) -> None:
    assert api_client.get(URL).status_code == 401
