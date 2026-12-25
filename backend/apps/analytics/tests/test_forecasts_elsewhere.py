"""Forecasts used elsewhere: the product performance report and the dashboard."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
import time_machine
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.analytics.models import RunModule
from apps.analytics.services import forecasts, runs
from apps.analytics.tests.helpers import LAST_WEEK, at
from apps.inventory.models import MovementType, OutReason, StockMovement

pytestmark = pytest.mark.django_db

RUNS = "/api/v1/analytics/runs/"
FORECASTS = "/api/v1/analytics/forecasts/"
NEXT_WEEK = LAST_WEEK + timedelta(weeks=2)  # the week in progress is skipped


# ─── Forecasts elsewhere ──────────────────────────────────────────────


def test_performance_report_shows_the_realized_forecast_accuracy(
    weekly_catalog: list[Any],
) -> None:
    from apps.reports.selectors import product_performance

    runs.run_now(RunModule.FORECAST)
    rice = weekly_catalog[0]
    StockMovement.objects.create(
        product=rice,
        movement_type=MovementType.OUT,
        reason=OutReason.SALE,
        quantity=16,
        quantity_after=0,
        occurred_at=at(NEXT_WEEK + timedelta(days=1)),
        created_by=UserFactory(role=Role.MANAGER),
    )
    with time_machine.travel(at(NEXT_WEEK + timedelta(weeks=1)), tick=False):
        forecasts.fill_actuals()
        report = product_performance(
            date_from=NEXT_WEEK - timedelta(days=30), date_to=NEXT_WEEK + timedelta(days=6)
        )

    rows = {row["name"]: row for row in report.table.rows}
    assert "forecast_accuracy" in [column.key for column in report.table.columns]
    assert rows["Riz parfumé 5 kg"]["forecast_accuracy"] == 0.75  # 1 − |20 − 16| ÷ 16
    assert rows["Huile 1 L"]["forecast_accuracy"] is None  # no demand that week: no ratio
    assert any("Précision prévision" in note for note in report.notes)


def test_dashboard_lists_products_at_risk_before_their_next_delivery(
    manager_client: APIClient, weekly_catalog: list[Any]
) -> None:
    from apps.catalog.models import Product

    runs.run_now(RunModule.FORECAST)
    rice = weekly_catalog[0]
    # 30 units left, 20 a week forecast, 14 days of lead time: out before a new delivery.
    Product.objects.filter(pk=rice.pk).update(quantity=30, lead_time_days=14)
    Product.objects.filter(pk=weekly_catalog[1].pk).update(quantity=10_000)

    body = manager_client.get("/api/v1/dashboard/summary/").json()

    risks = body["to_process"]["stockout_risks"]
    assert [item["product"]["name"] for item in risks["items"]] == ["Riz parfumé 5 kg"]
    item = risks["items"][0]
    assert item["delivery_source"] == "LEAD_TIME"
    assert item["stockout_date"] < item["next_delivery_date"]
    assert "aucune commande en cours" in item["explanation"]
    summary = body["forecast_summary"]
    assert summary["weeks"] == 4
    assert summary["stockout_risk_count"] == 1
    assert summary["explanation"].startswith("Demande attendue sur les 4\u00a0prochaines")


def test_dashboard_forecast_is_null_before_any_forecast(manager_client: APIClient) -> None:
    body = manager_client.get("/api/v1/dashboard/summary/").json()
    assert body["forecast_summary"] is None
    assert body["to_process"]["stockout_risks"] == {"count": 0, "run_id": None, "items": []}


def test_a_far_off_delivery_is_only_simulated_over_the_forecast_horizon(
    weekly_catalog: list[Any],
) -> None:
    from apps.analytics import selectors
    from apps.analytics.models import Forecast
    from apps.catalog.models import Product

    runs.run_now(RunModule.FORECAST)
    rice = weekly_catalog[0]
    # 10 000 units cover far more than the forecast horizon; a delivery 365 days away
    # must not turn into a risk extrapolated beyond what was forecast.
    Product.objects.filter(pk=rice.pk).update(quantity=10_000, lead_time_days=365)
    horizon_end = max(
        Forecast.objects.filter(product=rice).values_list("period_start", flat=True)
    ) + timedelta(days=7)

    risks = selectors.stockout_risks(LAST_WEEK + timedelta(days=7))

    assert rice.pk not in [item["product"].pk for item in risks["items"]]
    assert all(item["stockout_date"] < horizon_end for item in risks["items"])
