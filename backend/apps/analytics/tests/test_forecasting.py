"""Forecasting math on synthetic series with known answers (no database)."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from apps.analytics.services.forecasting import analysis, features, selection
from apps.analytics.services.forecasting.base import SeriesContext
from apps.analytics.services.forecasting.baselines import MovingAverage, Naive, SeasonalNaive
from apps.analytics.services.forecasting.global_model import GlobalModel, ProductSeries
from apps.analytics.services.forecasting.metrics import evaluate, interval, wape
from apps.analytics.services.forecasting.ml import RidgeForecaster
from apps.analytics.services.forecasting.statistical import (
    SBA,
    Croston,
    Holt,
    SimpleExponentialSmoothing,
)

HORIZON = 4


def weeks(count: int, first: date = date(2024, 1, 1)) -> tuple[date, ...]:
    return tuple(first + timedelta(weeks=index) for index in range(count))


def series(
    values: list[float] | np.ndarray, product_id: int = 1, **fields: object
) -> ProductSeries:
    y = np.asarray(values, dtype=float)
    return ProductSeries(product_id, y, weeks(y.size), 10.0, **fields)  # pyright: ignore[reportArgumentType]


def choose_for(item: ProductSeries) -> selection.ProductResult:
    """Model selection without the global model (it needs a whole panel)."""
    return selection.forecast_product(item, HORIZON, {}, {}, np.zeros(0))


# ─── Models ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "model",
    [Naive(), MovingAverage(window=4), SimpleExponentialSmoothing(alpha=0.3), Holt(), Croston()],
)
def test_a_constant_series_is_predicted_exactly(model: object) -> None:
    y = np.full(30, 17.0)
    fitted = model.fit(y, SeriesContext(weeks(30)))  # pyright: ignore[reportAttributeAccessIssue]
    np.testing.assert_allclose(fitted.predict(HORIZON), [17.0] * HORIZON)


def test_the_selected_forecast_of_a_constant_series_is_exact_with_no_range() -> None:
    result = choose_for(series([17.0] * 30, demand_profile="SMOOTH"))

    np.testing.assert_allclose(result.predictions, [17.0] * HORIZON)
    np.testing.assert_allclose(result.lower, result.predictions)
    np.testing.assert_allclose(result.upper, result.predictions)
    assert result.metrics is not None
    assert result.metrics.wape == 0


def test_holt_follows_a_linear_trend() -> None:
    y = 5 + 2 * np.arange(20, dtype=float)
    fitted = Holt(alpha=0.5, beta=0.3).fit(y, SeriesContext(weeks(20)))

    np.testing.assert_allclose(fitted.predict(3), [45.0, 47.0, 49.0])


def test_croston_and_sba_handle_an_intermittent_series() -> None:
    # 12 units every 4 weeks: 3 units a week on average.
    y = np.array([12.0 if week % 4 == 3 else 0.0 for week in range(40)])

    croston = Croston(alpha=0.2).fit(y, SeriesContext(weeks(40)))
    sba = SBA(alpha=0.2).fit(y, SeriesContext(weeks(40)))

    np.testing.assert_allclose(croston.predict(2), [3.0, 3.0])
    np.testing.assert_allclose(sba.predict(2), [2.7, 2.7])  # × (1 − 0.2 / 2)


def test_croston_without_any_demand_predicts_zero() -> None:
    fitted = Croston().fit(np.zeros(10), SeriesContext(weeks(10)))
    np.testing.assert_allclose(fitted.predict(2), [0.0, 0.0])


def test_seasonal_naive_repeats_the_same_weeks_a_year_earlier() -> None:
    y = np.arange(60, dtype=float)
    fitted = SeasonalNaive().fit(y, SeriesContext(weeks(60)))
    np.testing.assert_allclose(fitted.predict(3), [8.0, 9.0, 10.0])
    with pytest.raises(ValueError, match="52 weeks"):
        SeasonalNaive().fit(np.ones(30), SeriesContext(weeks(30)))


def test_an_ml_model_learns_a_trend_and_explains_its_features() -> None:
    y = 10 + np.arange(40, dtype=float)
    fitted = RidgeForecaster(alpha=0.3).fit(y, SeriesContext(weeks(40), 5.0))

    predictions = fitted.predict(2)
    assert 47 < predictions[0] < 53
    importances = fitted.feature_importances()
    assert importances is not None
    assert sum(importances.values()) == pytest.approx(1.0, abs=0.02)


# ─── Chronological split ──────────────────────────────────────────────


def test_backtest_folds_never_train_on_future_weeks() -> None:
    folds = selection.outer_folds(60, HORIZON)

    assert len(folds) == selection.OUTER_SPLITS
    for fold in folds:
        # The week in progress (gap) separates the training weeks from the scored ones.
        assert fold.train_end + selection.GAP == fold.test[0]
        assert list(fold.test) == list(range(fold.test[0], fold.test[0] + HORIZON))
    # Rolling origin: each fold starts later, the last one ends with the series.
    assert [fold.train_end for fold in folds] == [47, 51, 55]
    assert folds[-1].test[-1] == 59


def test_a_short_series_gets_one_shorter_fold() -> None:
    folds = selection.outer_folds(10, HORIZON)
    assert len(folds) == 1
    assert folds[0].train_end == selection.MIN_TRAIN_WEEKS
    assert list(folds[0].test) == [7, 8, 9]


def test_feature_rows_only_read_the_weeks_before() -> None:
    y = np.arange(30, dtype=float)
    changed = y.copy()
    changed[20:] = 999.0  # the « future » of week 20

    row = features.row(y[:20], weeks(30)[20], 20, 1.0, False)
    same = features.row(changed[:20], weeks(30)[20], 20, 1.0, False)
    x, target = features.training_matrix(y, weeks(30), 1.0, False)

    assert row == same
    assert row[0] == 19.0  # lag 1 = the week just before
    assert x.shape[0] == target.size == 30 - features.first_complete_row(False)
    assert target[0] == y[features.first_complete_row(False)]


def test_backtest_scores_do_not_depend_on_weeks_after_the_series() -> None:
    y = np.random.default_rng(3).poisson(20, 40).astype(float)
    folds = selection.outer_folds(40, HORIZON)
    first = selection.backtest(SimpleExponentialSmoothing, y, SeriesContext(weeks(40)), folds)
    longer = np.concatenate([y, np.full(8, 500.0)])
    # The same folds on a longer series: the extra weeks are never read.
    shifted = selection.backtest(
        SimpleExponentialSmoothing, longer, SeriesContext(weeks(48)), folds
    )
    assert first.metrics == shifted.metrics


# ─── Metrics ──────────────────────────────────────────────────────────


def test_wape_handles_weeks_without_demand() -> None:
    assert wape(np.array([0, 5, 0, 5]), np.array([1, 4, 0, 5])) == pytest.approx(0.2)
    assert wape(np.zeros(3), np.zeros(3)) == 0.0
    assert wape(np.zeros(3), np.ones(3)) is None


def test_selection_uses_mae_when_every_actual_week_is_zero() -> None:
    metrics = evaluate(np.zeros(4), np.array([1.0, 1.0, 1.0, 1.0]))
    assert metrics.wape is None
    assert metrics.score == metrics.mae == 1.0
    assert metrics.bias == 1.0  # over-forecast


def test_metrics_mae_rmse_and_bias() -> None:
    metrics = evaluate(np.array([10.0, 10.0]), np.array([12.0, 6.0]))
    assert metrics.mae == 3.0
    assert metrics.rmse == pytest.approx(np.sqrt(10))
    assert metrics.bias == -1.0
    assert metrics.wape == pytest.approx(0.3)


def test_the_80_percent_interval_comes_from_the_residual_percentiles() -> None:
    residuals = np.arange(-10, 11, dtype=float)  # 10th = −8, 90th = +8
    lower, upper = interval(np.array([20.0, 5.0]), residuals)
    np.testing.assert_allclose(lower, [12.0, 0.0])  # never below 0
    np.testing.assert_allclose(upper, [28.0, 13.0])


# ─── Selection ────────────────────────────────────────────────────────


def _score(name: str, value: float) -> selection.CandidateScore:
    metrics = evaluate(np.array([10.0]), np.array([10.0 + value * 10]))
    return selection.CandidateScore(name, {}, metrics, np.zeros(1))


def test_the_naive_baseline_is_used_when_no_model_beats_it() -> None:
    assert selection.choose([_score("naive", 0.2), _score("holt", 0.3)]).name == "naive"
    # A tie is not « better »: the baseline stays.
    assert selection.choose([_score("naive", 0.2), _score("ses", 0.2)]).name == "naive"
    assert selection.choose([_score("naive", 0.2), _score("ses", 0.1)]).name == "ses"


def test_selection_picks_holt_on_a_clear_trend() -> None:
    result = choose_for(series(5 + 3 * np.arange(30, dtype=float), demand_profile="SMOOTH"))

    assert result.model_name == "holt"
    assert result.beats_naive
    # Last week 92, the week in progress 95: next week 98.
    np.testing.assert_allclose(result.predictions, [98.0, 101.0, 104.0, 107.0])
    assert result.reason.startswith(
        "Lissage de Holt\u00a0: demande régulière\u00a0; erreur inférieure"
    )
    selected = [candidate.name for candidate in result.candidates]
    assert "croston" not in selected  # not a candidate for regular demand


def test_selection_picks_the_seasonal_naive_on_a_yearly_pattern() -> None:
    year = 20 + 15 * np.sin(np.arange(52) * 2 * np.pi / 52)
    result = choose_for(series(np.round(np.tile(year, 2)), demand_profile="SMOOTH"))

    assert result.model_name == "seasonal_naive"
    assert result.metrics is not None
    assert result.metrics.wape == 0


def test_intermittent_demand_limits_the_candidates_to_croston_and_baselines() -> None:
    y = [6.0 if week % 3 == 0 else 0.0 for week in range(40)]
    result = choose_for(series(y, demand_profile="INTERMITTENT"))

    names = {candidate.name for candidate in result.candidates}
    assert {"croston", "croston_sba"} <= names
    assert not names & {"holt", "ridge", "random_forest", "hist_gradient_boosting"}


def test_a_product_without_demand_is_forecast_at_zero() -> None:
    result = choose_for(series([0.0] * 20))

    assert result.demand_profile == "NO_DEMAND"
    assert result.model_name == "naive"
    np.testing.assert_allclose(result.predictions, [0.0] * HORIZON)
    assert result.reason == (
        "Aucune demande sur l'historique\u00a0: prévision nulle (référence naïve)."
    )


def test_under_8_weeks_the_global_model_is_used_with_low_confidence() -> None:
    panel = [
        series(np.full(40, 30.0), 1, category_id=1, abc_class="A", xyz_class="X",
               demand_profile="SMOOTH"),
        series(np.full(40, 10.0), 2, category_id=2, abc_class="C", xyz_class="X",
               demand_profile="SMOOTH"),
        series([12.0, 9.0, 11.0], 3, category_id=1),
    ]  # fmt: skip
    model = GlobalModel(panel).fit(0)
    forecasts = model.predict(0, HORIZON + selection.GAP)

    result = selection.forecast_product(
        panel[2], HORIZON, forecasts, {}, np.array([-0.5, 0.0, 0.5])
    )

    assert result.model_name == "global_gradient_boosting"
    assert result.is_low_confidence
    assert result.metrics is None
    assert result.history_weeks == 3
    assert (result.lower <= result.predictions).all()
    assert (result.predictions <= result.upper).all()
    assert "confiance faible" in result.reason


def test_the_global_model_is_scored_on_the_same_origins() -> None:
    panel = [series(np.full(40, 20.0) + index, index, category_id=1) for index in range(3)]
    model = GlobalModel(panel)
    backtests = {
        drop: model.fit(drop).predict(drop, HORIZON + selection.GAP)
        for drop in selection.global_origins(HORIZON)
    }
    folds = selection.outer_folds(40, HORIZON)

    scored = selection.global_score(panel[0], folds, backtests)

    assert scored is not None
    assert scored.metrics.weeks == HORIZON * selection.OUTER_SPLITS
    assert [fold.drop_last for fold in folds] == sorted(backtests, reverse=True)


# ─── Trend and seasonality ────────────────────────────────────────────


def test_trend_compares_the_last_12_weeks_with_the_12_before() -> None:
    up = analysis.trend(np.array([10.0] * 12 + [12.0] * 12))
    assert up["direction"] == "UP"
    assert up["change_pct"] == pytest.approx(0.2)
    assert up["label"].startswith("Demande en hausse de 20\u00a0%")
    assert analysis.trend(np.array([10.0] * 12 + [10.4] * 12))["direction"] == "STABLE"
    assert analysis.trend(np.array([10.0] * 12 + [5.0] * 12))["direction"] == "DOWN"
    assert analysis.trend(np.ones(10))["direction"] is None


def test_seasonality_finds_the_peak_months() -> None:
    days = weeks(104, date(2024, 1, 1))
    y = np.array([30.0 if (day + timedelta(days=3)).month in (7, 8) else 10.0 for day in days])

    result = analysis.seasonality(y, days)

    assert result["peak_months"] == [7, 8]
    assert result["label"] == "Demande plus forte en juillet et août."
    july = next(row for row in result["by_month"] if row["month"] == 7)
    assert july["avg_weekly_qty"] == 30.0


def test_seasonality_needs_a_year_of_history() -> None:
    result = analysis.seasonality(np.ones(20), weeks(20))
    assert result["peak_months"] == []
    assert "Moins d'un an" in result["label"]
