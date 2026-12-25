"""The forecasting step of a run: lifecycle, batches, idempotence, real demand."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
import time_machine
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.analytics.models import AnalyticsRun, Forecast, RunModule, RunStatus
from apps.analytics.services import forecasts, runs
from apps.analytics.tests.helpers import LAST_WEEK, at
from apps.inventory.models import MovementType, OutReason, StockMovement

pytestmark = pytest.mark.django_db

RUNS = "/api/v1/analytics/runs/"
FORECASTS = "/api/v1/analytics/forecasts/"
NEXT_WEEK = LAST_WEEK + timedelta(weeks=2)  # the week in progress is skipped


def forecast_of(run: AnalyticsRun, product: Any) -> list[Forecast]:
    return list(Forecast.objects.filter(run=run, product=product).order_by("horizon"))


# ─── Run lifecycle ────────────────────────────────────────────────────


def test_a_forecast_run_forecasts_every_product_for_the_horizon(
    weekly_catalog: list[Any],
) -> None:
    run = runs.run_now(RunModule.FORECAST)

    assert run.status == RunStatus.SUCCESS
    assert Forecast.objects.filter(run=run).count() == 5 * 4
    rice, oil, tea, milk, dates = weekly_catalog
    rows = forecast_of(run, rice)
    assert [row.period_start for row in rows] == [NEXT_WEEK + timedelta(weeks=k) for k in range(4)]
    assert [row.horizon for row in rows] == [1, 2, 3, 4]
    assert all(row.predicted_qty == 20 for row in rows)
    assert forecast_of(run, oil)[0].model_name == "holt"
    assert forecast_of(run, milk)[0].predicted_qty == 0
    low = forecast_of(run, dates)[0]
    assert low.is_low_confidence
    assert low.model_name == "global_gradient_boosting"
    assert "confiance faible" in low.explanation
    assert forecast_of(run, tea)[0].metrics["demand_profile"] in ("INTERMITTENT", "LUMPY")

    summary = run.summary
    assert summary["products"] == 5
    assert summary["low_confidence"] == 1
    assert summary["evaluated"] == 4
    assert summary["beats_naive"] >= 2
    assert summary["progress"]["done"] == 5
    assert summary["progress"]["peak_memory_mb"] > 0
    assert summary["explanations"][0].startswith("Demande prévue sur 4\u00a0semaines pour 5")
    assert runs.summary_text(run).startswith("5\u00a0produits prévus")


def test_trend_and_seasonality_are_stored_with_the_forecast(weekly_catalog: list[Any]) -> None:
    run = runs.run_now(RunModule.FORECAST)
    oil = forecast_of(run, weekly_catalog[1])[0]

    assert oil.trend["direction"] == "UP"
    assert "hausse" in oil.trend["label"]
    assert oil.seasonality["label"].startswith("Moins d'un an")
    assert oil.metrics["candidates"]
    assert sum(candidate["selected"] for candidate in oil.metrics["candidates"]) == 1


def test_products_are_forecast_in_batches_chained_through_the_run(
    weekly_catalog: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(forecasts, "BATCH_SIZE", 2)
    run = runs.trigger_run(module=RunModule.FORECAST, enqueue=False)

    assert runs.execute(run.pk) == run  # 2 products done: the same step is sent again
    run.refresh_from_db()
    started = run.started_at
    assert run.status == RunStatus.RUNNING
    assert run.summary["progress"] == {
        **run.summary["progress"],
        "done": 2,
        "total": 5,
        "batches": 1,
    }
    assert runs.execute(run.pk) == run
    assert runs.execute(run.pk) is None  # the last batch finishes the step
    run.refresh_from_db()
    assert run.status == RunStatus.SUCCESS
    assert run.started_at == started
    assert run.summary["progress"]["batches"] == 3
    assert Forecast.objects.filter(run=run).count() == 20


def test_a_batch_delivered_again_never_duplicates_forecasts(
    weekly_catalog: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(forecasts, "BATCH_SIZE", 2)
    run = runs.trigger_run(module=RunModule.FORECAST, enqueue=False)
    runs.execute(run.pk)
    run.refresh_from_db()
    # A worker died after writing: its rows are rewritten, not added.
    Forecast.objects.filter(run=run).update(predicted_qty=999, upper=999)
    first_batch = set(Forecast.objects.filter(run=run).values_list("product_id", flat=True))
    assert forecasts.run_forecasts(run) is None
    while runs.execute(run.pk) is not None:
        pass

    assert Forecast.objects.filter(run=run).count() == 20
    assert set(Forecast.objects.filter(run=run).values_list("product_id", flat=True)) >= first_batch
    # Delivered again once finished: skipped.
    assert runs.execute(run.pk) is None
    assert Forecast.objects.filter(run=run).count() == 20


def test_all_runs_the_forecasts_after_the_classification(weekly_catalog: list[Any]) -> None:
    run = runs.run_now(RunModule.ALL)

    steps = list(run.steps.order_by("pk"))  # pyright: ignore[reportAttributeAccessIssue]
    assert [step.module for step in steps] == ["ABC_XYZ", "FORECAST", "REPLENISHMENT", "ANOMALIES"]
    assert all(step.status == RunStatus.SUCCESS for step in steps)
    rice = forecast_of(steps[1], weekly_catalog[0])[0]
    assert rice.metrics["abc_class"] is not None  # the classes of the step before
    assert "FORECAST" in run.summary


def test_a_second_forecast_run_while_one_is_active_is_refused(
    admin_client: APIClient,
) -> None:
    AnalyticsRun.objects.create(module=RunModule.FORECAST, status=RunStatus.RUNNING)

    response = admin_client.post(RUNS, {"module": "FORECAST"}, format="json")

    assert response.status_code == 409


def test_a_failed_forecast_is_recorded(
    weekly_catalog: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(forecasts, "build_panel", broken)
    run = runs.run_now(RunModule.FORECAST)

    assert run.status == RunStatus.FAILED
    assert "boom" not in run.error
    assert not Forecast.objects.filter(run=run).exists()


def test_the_horizon_parameter_is_validated_and_used(
    admin_client: APIClient, weekly_catalog: list[Any], django_capture_on_commit_callbacks: Any
) -> None:
    bad = admin_client.post(
        RUNS, {"module": "FORECAST", "parameters": {"horizon_weeks": 13}}, format="json"
    )
    assert bad.status_code == 400
    with django_capture_on_commit_callbacks(execute=True):
        response = admin_client.post(
            RUNS, {"module": "FORECAST", "parameters": {"horizon_weeks": 2}}, format="json"
        )
    assert response.status_code == 202
    run = AnalyticsRun.objects.get(pk=response.json()["id"])
    assert run.status == RunStatus.SUCCESS
    assert Forecast.objects.filter(run=run).count() == 5 * 2


# ─── Actual demand ────────────────────────────────────────────────────


def test_actual_demand_is_filled_when_the_week_is_over(weekly_catalog: list[Any]) -> None:
    run = runs.run_now(RunModule.FORECAST)
    rice = weekly_catalog[0]
    user = UserFactory(role=Role.MANAGER)
    StockMovement.objects.create(
        product=rice,
        movement_type=MovementType.OUT,
        reason=OutReason.SALE,
        quantity=18,
        quantity_after=0,
        occurred_at=at(NEXT_WEEK + timedelta(days=2)),
        created_by=user,
    )

    # During the week: nothing to fill yet.
    assert forecasts.fill_actuals(NEXT_WEEK + timedelta(days=3)) == 0
    filled = forecasts.fill_actuals(NEXT_WEEK + timedelta(weeks=1))

    assert filled == 5  # one week, five products
    first = forecast_of(run, rice)[0]
    assert first.actual_qty == 18
    assert forecast_of(run, weekly_catalog[3])[0].actual_qty == 0
    assert forecast_of(run, rice)[1].actual_qty is None
    realized = forecasts.realized_accuracy([rice.pk], NEXT_WEEK + timedelta(weeks=1))
    assert realized == {"wape": round(2 / 18, 4), "weeks": 1, "forecasts": 1}


def test_realized_accuracy_uses_the_latest_forecast_of_each_week(
    weekly_catalog: list[Any],
) -> None:
    first = runs.run_now(RunModule.FORECAST)
    second = runs.run_now(RunModule.FORECAST)
    Forecast.objects.filter(run=first).update(predicted_qty=1, lower=0, upper=1)
    with time_machine.travel(at(NEXT_WEEK + timedelta(weeks=1)), tick=False):
        forecasts.fill_actuals()
        realized = forecasts.realized_accuracy([weekly_catalog[0].pk])

    assert realized["forecasts"] == 1
    # The second run predicted 20 for a week without demand: WAPE undefined (no demand).
    assert realized["wape"] is None
    assert Forecast.objects.filter(run=second, actual_qty=0).count() == 5
