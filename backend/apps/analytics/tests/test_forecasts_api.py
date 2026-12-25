"""``analytics/forecasts/`` (``endpoints.md`` § 11.2): every endpoint × every role."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
import time_machine
from rest_framework.test import APIClient

from apps.analytics.models import AnalyticsRun, RunModule
from apps.analytics.services import forecasts, runs
from apps.analytics.tests.helpers import LAST_WEEK, at

pytestmark = pytest.mark.django_db

RUNS = "/api/v1/analytics/runs/"
FORECASTS = "/api/v1/analytics/forecasts/"
NEXT_WEEK = LAST_WEEK + timedelta(weeks=2)  # the week in progress is skipped


# ─── Endpoints ────────────────────────────────────────────────────────


@pytest.fixture
def forecast_run(weekly_catalog: list[Any]) -> AnalyticsRun:
    runs.run_now(RunModule.ABC_XYZ)
    return runs.run_now(RunModule.FORECAST)


@pytest.mark.parametrize("path", ["", "overview/", "summary/"], ids=["list", "overview", "summary"])
@pytest.mark.parametrize(
    ("client_name", "status"),
    [("admin_client", 200), ("manager_client", 200), ("api_client", 401)],
)
def test_every_role_reads_forecasts(
    request: pytest.FixtureRequest,
    forecast_run: AnalyticsRun,
    path: str,
    client_name: str,
    status: int,
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    assert client.get(f"{FORECASTS}{path}").status_code == status


@pytest.mark.parametrize(
    ("client_name", "status"),
    [("admin_client", 200), ("manager_client", 200), ("api_client", 401)],
)
def test_every_role_reads_a_product_forecast(
    request: pytest.FixtureRequest,
    forecast_run: AnalyticsRun,
    weekly_catalog: list[Any],
    client_name: str,
    status: int,
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    response = client.get(f"{FORECASTS}by-product/{weekly_catalog[0].pk}/")
    assert response.status_code == status


@pytest.mark.parametrize(
    ("client_name", "status"),
    [("admin_client", 202), ("manager_client", 403), ("api_client", 401)],
)
def test_only_an_admin_launches_forecasts(
    request: pytest.FixtureRequest, client_name: str, status: int
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    response = client.post(RUNS, {"module": "FORECAST"}, format="json")
    assert response.status_code == status


def test_forecast_list_filters(
    manager_client: APIClient, forecast_run: AnalyticsRun, weekly_catalog: list[Any]
) -> None:
    rice = weekly_catalog[0]
    body = manager_client.get(FORECASTS, {"product": rice.pk}).json()
    assert body["count"] == 4
    assert body["results"][0]["run_id"] == forecast_run.pk
    low = manager_client.get(FORECASTS, {"is_low_confidence": "true"}).json()
    assert low["count"] == 4
    week = manager_client.get(
        FORECASTS, {"date_from": NEXT_WEEK.isoformat(), "date_to": NEXT_WEEK.isoformat()}
    ).json()
    assert week["count"] == 5
    assert manager_client.get(FORECASTS, {"run": 99999}).status_code == 400


def test_overview_has_one_row_per_product(
    manager_client: APIClient, forecast_run: AnalyticsRun, weekly_catalog: list[Any]
) -> None:
    body = manager_client.get(f"{FORECASTS}overview/", {"ordering": "-expected_qty"}).json()

    assert body["count"] == 5
    first = body["results"][0]
    assert first["product"]["name"] == "Huile 1 L"  # the growing demand
    assert first["trend_direction"] == "UP"
    assert first["model_label"] == "Lissage de Holt"
    assert float(first["expected_lower"]) <= float(first["expected_qty"])
    assert float(first["expected_qty"]) <= float(first["expected_upper"])
    assert first["abc_class"] == "A"
    assert first["accuracy"] == "1.0000"
    assert first["realized_weeks"] == 0

    low = manager_client.get(f"{FORECASTS}overview/", {"is_low_confidence": "true"}).json()
    assert [row["product"]["name"] for row in low["results"]] == ["Dattes Deglet Nour 5 kg"]
    found = manager_client.get(f"{FORECASTS}overview/", {"search": "riz"}).json()
    assert found["count"] == 1
    by_class = manager_client.get(f"{FORECASTS}overview/", {"abc_class": "A"}).json()
    assert all(row["abc_class"] == "A" for row in by_class["results"])
    profile = manager_client.get(f"{FORECASTS}overview/", {"demand_profile": "NO_DEMAND"}).json()
    assert [row["product"]["name"] for row in profile["results"]] == ["Lait en poudre 400 g"]
    by_wape = manager_client.get(f"{FORECASTS}overview/", {"ordering": "wape"}).json()
    assert by_wape["results"][-1]["wape"] is None  # low confidence: no backtest, last


def test_summary_compares_with_the_naive_baseline(
    manager_client: APIClient, forecast_run: AnalyticsRun
) -> None:
    body = manager_client.get(f"{FORECASTS}summary/").json()

    assert body["run_id"] == forecast_run.pk
    assert body["products"] == 5
    assert body["low_confidence"] == 1
    assert body["wins"][0]["label"]
    assert body["realized"] == {"wape": None, "accuracy": None, "weeks": 0}
    assert float(body["accuracy"]) >= float(body["naive_accuracy"])
    assert body["explanations"]


def test_summary_before_any_forecast(manager_client: APIClient) -> None:
    body = manager_client.get(f"{FORECASTS}summary/").json()
    assert body["run_id"] is None
    assert body["products"] == 0
    assert manager_client.get(f"{FORECASTS}overview/").json()["count"] == 0


def test_product_forecast_has_the_chart_and_the_explanations(
    manager_client: APIClient, forecast_run: AnalyticsRun, weekly_catalog: list[Any]
) -> None:
    oil = weekly_catalog[1]
    body = manager_client.get(f"{FORECASTS}by-product/{oil.pk}/", {"history_weeks": 8}).json()

    assert body["run_id"] == forecast_run.pk
    assert len(body["history"]) == 8
    assert body["history"][-1] == {"period_start": LAST_WEEK.isoformat(), "actual_qty": 63}
    assert [week["horizon"] for week in body["forecast"]] == [1, 2, 3, 4]
    assert body["model"]["label"] == "Lissage de Holt"
    assert body["model"]["reason"].startswith("Lissage de Holt\u00a0: demande régulière")
    assert body["metrics"]["wape"] == "0.0000"
    assert body["naive_metrics"]["wape"] is not None
    assert any(candidate["selected"] for candidate in body["candidates"])
    assert body["trend"]["direction"] == "UP"
    assert body["seasonality"]["label"]
    assert body["disclaimer"].startswith("Estimation statistique")
    assert body["past_forecasts"] == []


def test_product_forecast_shows_past_forecasts_against_the_real_demand(
    manager_client: APIClient, forecast_run: AnalyticsRun, weekly_catalog: list[Any]
) -> None:
    rice = weekly_catalog[0]
    with time_machine.travel(at(NEXT_WEEK + timedelta(weeks=1)), tick=False):
        forecasts.fill_actuals()
        runs.run_now(RunModule.FORECAST)
        body = manager_client.get(f"{FORECASTS}by-product/{rice.pk}/").json()

    assert body["past_forecasts"] == [
        {
            "period_start": NEXT_WEEK.isoformat(),
            "run_id": forecast_run.pk,
            "predicted_qty": "20.00",
            "lower": "20.00",
            "upper": "20.00",
            "actual_qty": 0,
        }
    ]
    assert body["realized_accuracy"]["weeks"] == 1


def test_product_forecast_errors(
    manager_client: APIClient, forecast_run: AnalyticsRun, weekly_catalog: list[Any]
) -> None:
    assert manager_client.get(f"{FORECASTS}by-product/99999/").status_code == 404
    response = manager_client.get(
        f"{FORECASTS}by-product/{weekly_catalog[0].pk}/", {"history_weeks": 500}
    )
    assert response.status_code == 400


def test_overview_query_count_does_not_grow_with_products(
    manager_client: APIClient,
    forecast_run: AnalyticsRun,
    django_assert_max_num_queries: Any,
) -> None:
    with django_assert_max_num_queries(8):
        manager_client.get(f"{FORECASTS}overview/")


def test_run_forecasts_command(weekly_catalog: list[Any]) -> None:
    from io import StringIO

    from django.core.management import call_command

    out = StringIO()
    call_command("run_forecasts", as_of=date(2026, 12, 15), stdout=out)
    assert "Demande prévue sur 4" in out.getvalue()
