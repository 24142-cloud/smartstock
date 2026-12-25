"""``analytics/recommendations/`` (``endpoints.md`` § 11.3): every endpoint × every role,
validation, conflicts, and the links from alerts, order lines and the dashboard."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.analytics.models import (
    AnalyticsRun,
    ProductClassification,
    Recommendation,
    RecommendationStatus,
)
from apps.catalog.models import Product
from apps.inventory.models import Alert, AlertType, PurchaseOrder

pytestmark = pytest.mark.django_db

URL = "/api/v1/analytics/recommendations/"
ROLES = [("admin_client", 200), ("manager_client", 200), ("api_client", 401)]


def rec_of(run: AnalyticsRun, product: Product) -> Recommendation:
    return Recommendation.objects.get(run=run, product=product)


@pytest.mark.parametrize("path", ["", "summary/"], ids=["list", "summary"])
@pytest.mark.parametrize(("client_name", "status"), ROLES)
def test_every_role_reads_the_recommendations(
    request: pytest.FixtureRequest,
    replenished: AnalyticsRun,
    path: str,
    client_name: str,
    status: int,
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    assert client.get(f"{URL}{path}").status_code == status


@pytest.mark.parametrize(("client_name", "status"), ROLES)
def test_every_role_reads_one_recommendation(
    request: pytest.FixtureRequest,
    replenished: AnalyticsRun,
    stocked_catalog: list[Product],
    client_name: str,
    status: int,
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    rec = rec_of(replenished, stocked_catalog[0])
    assert client.get(f"{URL}{rec.pk}/").status_code == status


@pytest.mark.parametrize(
    ("client_name", "status"), [("admin_client", 201), ("manager_client", 201), ("api_client", 401)]
)
def test_both_roles_create_orders(
    request: pytest.FixtureRequest,
    replenished: AnalyticsRun,
    stocked_catalog: list[Product],
    client_name: str,
    status: int,
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    items = [{"recommendation": rec_of(replenished, product).pk} for product in stocked_catalog[:3]]
    response = client.post(f"{URL}create-orders/", {"items": items}, format="json")
    assert response.status_code == status
    if status == 201:
        orders = response.json()["orders"]
        assert len(orders) == 2  # 3 recommendations, 2 suppliers
        assert sum(len(order["lines"]) for order in orders) == 3
        assert all(order["status"] == "PENDING" for order in orders)
        line = orders[0]["lines"][0]
        assert line["recommendation_id"] in {item["recommendation"] for item in items}


@pytest.mark.parametrize(("client_name", "status"), ROLES)
def test_both_roles_dismiss(
    request: pytest.FixtureRequest,
    replenished: AnalyticsRun,
    stocked_catalog: list[Product],
    client_name: str,
    status: int,
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    rec = rec_of(replenished, stocked_catalog[0])
    response = client.post(f"{URL}{rec.pk}/dismiss/", {"reason": "Fin de série"}, format="json")
    assert response.status_code == status
    if status == 200:
        body = response.json()
        assert body["status"] == "DISMISSED"
        assert body["status_display"] == "Ignorée"
        assert body["dismiss_reason"] == "Fin de série"
        assert body["decided_by"] is not None


# ─── Reading ──────────────────────────────────────────────────────────


def test_each_recommendation_carries_its_own_products_class(
    manager_client: APIClient, replenished: AnalyticsRun
) -> None:
    classes = dict(ProductClassification.objects.values_list("product_id", "abc_class"))
    rows = manager_client.get("/api/v1/analytics/recommendations/").json()["results"]
    assert rows
    for row in rows:
        assert row["product"]["abc_class"] == classes[row["product"]["id"]]
        detail = manager_client.get(f"/api/v1/analytics/recommendations/{row['id']}/").json()
        assert detail["product"]["abc_class"] == classes[row["product"]["id"]]


def test_the_list_shows_open_recommendations_by_priority(
    manager_client: APIClient,
    replenished: AnalyticsRun,
    stocked_catalog: list[Product],
    django_assert_max_num_queries: Any,
) -> None:
    rice, oil, tea, _ = stocked_catalog
    Recommendation.objects.filter(run=replenished, product=oil).update(priority="LOW")
    Recommendation.objects.filter(run=replenished, product=tea).update(
        status=RecommendationStatus.DISMISSED, decided_at=replenished.finished_at
    )
    with django_assert_max_num_queries(6):
        body = manager_client.get(URL).json()
    assert body["count"] == 2
    assert [row["product"]["id"] for row in body["results"]] == [rice.pk, oil.pk]
    first = body["results"][0]
    assert first["priority_display"] == "Haute"
    assert first["product"]["supplier"]["name"] == "Comptoir Atlantique Import"
    assert first["simulation"]["recommended"]["stockout_days"] >= 0
    assert len(first["simulation"]["daily"]) > 0
    assert first["purchase_order_line"] is None
    every = manager_client.get(URL, {"status": "OPEN,DISMISSED,ORDERED"}).json()
    assert every["count"] == 3
    low = manager_client.get(URL, {"priority": "LOW"}).json()
    assert [row["product"]["id"] for row in low["results"]] == [oil.pk]
    reverse = manager_client.get(URL, {"ordering": "-priority"}).json()
    assert reverse["results"][0]["product"]["id"] == oil.pk
    supplier = manager_client.get(URL, {"supplier": tea.supplier_id, "status": "DISMISSED"}).json()  # pyright: ignore[reportAttributeAccessIssue]
    assert supplier["count"] == 1


def test_due_before_keeps_the_orders_to_place_by_then(
    manager_client: APIClient, replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    rice, oil, *_ = stocked_catalog
    today = timezone.localdate()
    Recommendation.objects.filter(run=replenished, product=oil).update(
        suggested_date=today + timedelta(days=12)
    )
    due = manager_client.get(URL, {"due_before": today.isoformat()}).json()
    assert oil.pk not in [row["product"]["id"] for row in due["results"]]
    assert rice.pk in [row["product"]["id"] for row in due["results"]]
    later = manager_client.get(URL, {"due_before": (today + timedelta(days=12)).isoformat()})
    assert later.json()["count"] == due["count"] + 1


def test_the_summary_counts_what_to_order(
    manager_client: APIClient, replenished: AnalyticsRun
) -> None:
    body = manager_client.get(f"{URL}summary/").json()
    assert body["run_id"] == replenished.pk
    assert body["to_order_count"] == 3
    assert body["open_count"] == 3
    assert body["priorities"] == {"HIGH": 3, "MEDIUM": 0, "LOW": 0}
    total = sum(row.estimated_cost for row in Recommendation.objects.filter(run=replenished))
    assert body["total_estimated_cost"] == f"{total:.2f}"
    assert body["budget"] is None
    assert body["simulation"]["products"] == 3
    assert body["explanations"]


def test_before_any_run_the_summary_is_empty(manager_client: APIClient) -> None:
    body = manager_client.get(f"{URL}summary/").json()
    assert body["run_id"] is None
    assert body["to_order_count"] == 0
    assert manager_client.get(URL).json()["count"] == 0


def test_an_unknown_run_is_400(manager_client: APIClient) -> None:
    assert manager_client.get(URL, {"run": 999}).status_code == 400


# ─── Writing ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"items": []}, "items"),
        ({}, "items"),
        ({"items": [{"recommendation": "R"}, {"recommendation": "R"}]}, "items"),
        ({"items": [{"recommendation": "R", "quantity": 0}]}, "items"),
        ({"items": [{"recommendation": "R"}], "expected_at": "2020-01-01"}, "expected_at"),
        ({"items": [{"recommendation": 999_999}]}, "items"),
    ],
    ids=["empty", "missing", "twice", "zero", "past", "unknown"],
)
def test_invalid_create_orders_is_400(
    manager_client: APIClient,
    replenished: AnalyticsRun,
    stocked_catalog: list[Product],
    body: dict[str, Any],
    field: str,
) -> None:
    pk = rec_of(replenished, stocked_catalog[0]).pk
    for item in body.get("items", []):
        if item["recommendation"] == "R":
            item["recommendation"] = pk
    response = manager_client.post(f"{URL}create-orders/", body, format="json")
    assert response.status_code == 400
    assert response.json()["type"] == "validation_error"
    assert field in response.json()["errors"]


def test_a_handled_recommendation_is_409_and_creates_nothing(
    manager_client: APIClient, replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    rice, oil, *_ = stocked_catalog
    ordered = rec_of(replenished, oil)
    manager_client.post(
        f"{URL}create-orders/", {"items": [{"recommendation": ordered.pk}]}, format="json"
    )
    response = manager_client.post(
        f"{URL}create-orders/",
        {
            "items": [
                {"recommendation": rec_of(replenished, rice).pk},
                {"recommendation": ordered.pk},
            ]
        },
        format="json",
    )
    assert response.status_code == 409
    assert response.json()["detail"].endswith("Aucune commande créée.")
    assert PurchaseOrder.objects.count() == 1
    detail = manager_client.get(f"{URL}{ordered.pk}/").json()
    assert detail["status"] == "ORDERED"
    assert detail["purchase_order_line"]["order_number"] == PurchaseOrder.objects.get().number


def test_dismiss_needs_a_reason_and_an_open_recommendation(
    manager_client: APIClient, replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    rec = rec_of(replenished, stocked_catalog[0])
    blank = manager_client.post(f"{URL}{rec.pk}/dismiss/", {"reason": "  "}, format="json")
    assert blank.status_code == 400
    assert blank.json()["errors"]["reason"] == [
        "Indiquez pourquoi cette recommandation est ignorée."
    ]
    assert (
        manager_client.post(f"{URL}999999/dismiss/", {"reason": "x"}, format="json").status_code
        == 404
    )
    manager_client.post(f"{URL}{rec.pk}/dismiss/", {"reason": "Fin de série"}, format="json")
    again = manager_client.post(f"{URL}{rec.pk}/dismiss/", {"reason": "Encore"}, format="json")
    assert again.status_code == 409


# ─── Elsewhere ────────────────────────────────────────────────────────


def test_alerts_carry_the_open_recommendation(
    manager_client: APIClient, replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    rice, oil, *_ = stocked_catalog
    Alert.objects.create(product=rice, type=AlertType.OUT_OF_STOCK, message="Rupture")
    Alert.objects.create(product=oil, type=AlertType.OUT_OF_STOCK, message="Rupture")
    Recommendation.objects.filter(run=replenished, product=oil).update(
        status=RecommendationStatus.DISMISSED, decided_at=replenished.finished_at
    )
    alerts = {
        row["product"]["id"]: row["open_recommendation_id"]
        for row in manager_client.get("/api/v1/alerts/").json()["results"]
    }
    assert alerts == {rice.pk: rec_of(replenished, rice).pk, oil.pk: None}


def test_the_dashboard_lists_the_orders_due_today_or_late_by_priority(
    manager_client: APIClient, replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    rice, oil, sugar, *_ = stocked_catalog
    today = timezone.localdate()
    Recommendation.objects.filter(run=replenished, product=rice).update(
        priority="MEDIUM", suggested_date=today - timedelta(days=2)
    )
    Recommendation.objects.filter(run=replenished, product=oil).update(
        priority="LOW", suggested_date=today + timedelta(days=3)
    )
    group = manager_client.get("/api/v1/dashboard/summary/").json()["to_process"]["recommendations"]
    assert group["count"] == 2  # oil is due in 3 days
    assert group["run_id"] == replenished.pk
    assert [item["product"]["id"] for item in group["items"]] == [sugar.pk, rice.pk]
    assert [item["priority"] for item in group["items"]] == ["HIGH", "MEDIUM"]
    assert group["items"][0]["rationale"].startswith("Commander")
    # An order already decided leaves the list.
    Recommendation.objects.filter(run=replenished, product=sugar).update(
        status=RecommendationStatus.DISMISSED, decided_at=replenished.finished_at
    )
    group = manager_client.get("/api/v1/dashboard/summary/").json()["to_process"]["recommendations"]
    assert [item["product"]["id"] for item in group["items"]] == [rice.pk]


def test_the_stock_chart_shows_the_latest_reorder_point(
    manager_client: APIClient, replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    rice, *_, milk = stocked_catalog
    url = "/api/v1/products/{}/stock-history/"
    body = manager_client.get(url.format(rice.pk)).json()
    assert body["reorder_point"] == rec_of(replenished, rice).reorder_point
    # A product without demand gets no recommendation, so no line.
    assert manager_client.get(url.format(milk.pk)).json()["reorder_point"] is None


def test_the_run_history_says_what_the_step_found(
    manager_client: APIClient, replenished: AnalyticsRun
) -> None:
    body = manager_client.get(f"/api/v1/analytics/runs/{replenished.pk}/").json()
    assert body["summary_text"].startswith("3\u00a0recommandations (3 en priorité haute)")
