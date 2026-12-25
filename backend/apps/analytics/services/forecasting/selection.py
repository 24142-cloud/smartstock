"""Model selection per product by rolling-origin backtest.

The last complete week is followed by the week in progress, which is never forecast:
horizon 1 is **next** week. Backtests reproduce that: ``TimeSeriesSplit`` with a gap of
one week, so a fold trains on the weeks before its origin, skips one week and is scored
on the ``horizon`` weeks after it. Hyperparameters are tuned on an inner time-series
split of each fold's training weeks only (no future data), then the best model on WAPE
over every fold wins. The naive baseline wins ties: a model must beat it to be used.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.model_selection import TimeSeriesSplit

from apps.analytics.services.abc_xyz import demand_profile
from apps.analytics.services.forecasting import global_model
from apps.analytics.services.forecasting.base import Forecaster, SeriesContext
from apps.analytics.services.forecasting.baselines import MovingAverage, Naive, SeasonalNaive
from apps.analytics.services.forecasting.global_model import ProductSeries
from apps.analytics.services.forecasting.metrics import Metrics, evaluate, interval
from apps.analytics.services.forecasting.ml import (
    GradientBoostingForecaster,
    RandomForestForecaster,
    RidgeForecaster,
)
from apps.analytics.services.forecasting.statistical import (
    SBA,
    Croston,
    Holt,
    SimpleExponentialSmoothing,
)
from apps.core import formatting as fr

#: Under this many weeks of history: global model only, « confiance faible ».
MIN_HISTORY_WEEKS = 8
#: Weeks a backtest fold trains on at least.
MIN_TRAIN_WEEKS = 6
OUTER_SPLITS = 3
INNER_SPLITS = 2
#: The week in progress, between the history and the first forecast week.
GAP = 1

GLOBAL = global_model.NAME

LABELS = {
    Naive.name: "Référence naïve",
    SeasonalNaive.name: "Naïve saisonnière",
    MovingAverage.name: "Moyenne mobile",
    SimpleExponentialSmoothing.name: "Lissage exponentiel simple",
    Holt.name: "Lissage de Holt",
    Croston.name: "Croston",
    SBA.name: "Croston/SBA",
    RidgeForecaster.name: "Régression Ridge",
    RandomForestForecaster.name: "Forêt aléatoire",
    GradientBoostingForecaster.name: "Gradient boosting",
    GLOBAL: "Modèle global",
}

BASELINES: tuple[type[Forecaster], ...] = (Naive, SeasonalNaive, MovingAverage)
REGULAR: tuple[type[Forecaster], ...] = (
    *BASELINES,
    SimpleExponentialSmoothing,
    Holt,
    RidgeForecaster,
    RandomForestForecaster,
    GradientBoostingForecaster,
)
SPARSE: tuple[type[Forecaster], ...] = (*BASELINES, SimpleExponentialSmoothing, Croston, SBA)
#: The demand profile limits the candidates (Croston / SBA for intermittent and lumpy).
CANDIDATES: dict[str, tuple[type[Forecaster], ...]] = {
    "SMOOTH": REGULAR,
    "ERRATIC": REGULAR,
    "INTERMITTENT": SPARSE,
    "LUMPY": SPARSE,
    "NO_DEMAND": (Naive,),
}
#: Uses the global model as a candidate too.
WITH_GLOBAL = ("SMOOTH", "ERRATIC", "INTERMITTENT", "LUMPY")

PROFILE_PHRASES = {
    "SMOOTH": "demande régulière",
    "ERRATIC": "demande régulière mais variable en quantité",
    "INTERMITTENT": "demande intermittente",
    "LUMPY": "demande sporadique",
    "NO_DEMAND": "aucune demande",
}


@dataclass(frozen=True)
class Fold:
    train_end: int
    test: np.ndarray
    size: int

    @property
    def drop_last(self) -> int:
        """Weeks removed from the end of the series to reach this origin."""
        return self.size - self.train_end


def _folds(size: int, splits: int, test_size: int) -> list[Fold]:
    """Rolling origins from the end of the series: ``TimeSeriesSplit`` (which needs two
    splits at least), or the single last block for one."""
    if splits == 1:
        start = size - test_size
        return [Fold(start - GAP, np.arange(start, size), size)]
    splitter = TimeSeriesSplit(n_splits=splits, test_size=test_size, gap=GAP)
    return [
        Fold(int(train[-1]) + 1, test, size) for train, test in splitter.split(np.zeros((size, 1)))
    ]


def global_origins(horizon: int) -> list[int]:
    """Weeks dropped at each backtest origin of a full-length series: the global model
    is fitted once per origin for every product."""
    return [(OUTER_SPLITS - index) * horizon + GAP for index in range(OUTER_SPLITS)]


@dataclass
class CandidateScore:
    name: str
    params: dict[str, Any]
    metrics: Metrics
    residuals: np.ndarray

    def as_dict(self, selected: bool) -> dict[str, Any]:
        return {
            "model_name": self.name,
            "label": LABELS[self.name],
            **self.metrics.as_dict(),
            "params": self.params,
            "selected": selected,
        }


@dataclass
class ProductResult:
    model_name: str
    params: dict[str, Any]
    predictions: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    metrics: Metrics | None
    naive: Metrics | None
    candidates: list[CandidateScore] = field(default_factory=list)
    feature_importances: dict[str, float] | None = None
    is_low_confidence: bool = False
    history_weeks: int = 0
    demand_profile: str = "NO_DEMAND"
    reason: str = ""

    @property
    def beats_naive(self) -> bool:
        return self.model_name != Naive.name and self.metrics is not None


def outer_folds(size: int, horizon: int) -> list[Fold]:
    """Rolling origins over the last weeks (``TimeSeriesSplit``, test blocks of
    ``horizon`` weeks after a one-week gap); fewer, shorter folds for short series."""
    splits = min(OUTER_SPLITS, (size - MIN_TRAIN_WEEKS - GAP) // horizon)
    test_size = horizon
    if splits < 1:
        splits, test_size = 1, size - MIN_TRAIN_WEEKS - GAP
    if test_size < 1:
        return []
    return _folds(size, splits, test_size)


def forecast(
    model: type[Forecaster],
    params: dict[str, Any],
    y: np.ndarray,
    context: SeriesContext,
    steps: int,
) -> np.ndarray:
    """``steps`` weeks after the week following ``y`` (the week in progress is skipped)."""
    fitted = model(**params).fit(y, context)
    return fitted.predict(steps + GAP)[GAP:]


def _score(
    model: type[Forecaster],
    params: dict[str, Any],
    y: np.ndarray,
    context: SeriesContext,
    folds: Sequence[Fold],
) -> tuple[Metrics, np.ndarray, np.ndarray]:
    actual, predicted = [], []
    for fold in folds:
        train = y[: fold.train_end]
        values = forecast(model, params, train, context.head(fold.train_end), fold.test.size)
        actual.append(y[fold.test])
        predicted.append(values)
    actuals, predictions = np.concatenate(actual), np.concatenate(predicted)
    return evaluate(actuals, predictions), actuals, predictions


def tune(
    model: type[Forecaster], y: np.ndarray, context: SeriesContext, horizon: int
) -> dict[str, Any]:
    """The grid point with the best WAPE on an inner time-series split of ``y`` (the
    training weeks only); the first point when ``y`` is too short to split."""
    grid = model.grid()
    if len(grid) == 1:
        return grid[0]
    size = y.size
    splits = min(INNER_SPLITS, (size - model.min_history - GAP) // horizon)
    if splits < 1:
        return grid[0]
    folds = _folds(size, splits, horizon)
    scored = [
        (_score(model, params, y, context, folds)[0].score, index)
        for index, params in enumerate(grid)
    ]
    return grid[min(scored)[1]]


def backtest(
    model: type[Forecaster], y: np.ndarray, context: SeriesContext, folds: Sequence[Fold]
) -> CandidateScore:
    """Score ``model`` on every fold, its hyperparameters tuned inside each fold
    (``params`` = those of the latest fold)."""
    actual, predicted = [], []
    params: dict[str, Any] = {}
    for fold in folds:
        train, train_context = y[: fold.train_end], context.head(fold.train_end)
        params = tune(model, train, train_context, fold.test.size)
        actual.append(y[fold.test])
        predicted.append(forecast(model, params, train, train_context, fold.test.size))
    actuals, predictions = np.concatenate(actual), np.concatenate(predicted)
    return CandidateScore(model.name, params, evaluate(actuals, predictions), actuals - predictions)


def global_score(
    series: ProductSeries, folds: Sequence[Fold], backtests: dict[int, dict[int, np.ndarray]]
) -> CandidateScore | None:
    """The global model's score from its predictions at each origin (``backtests``:
    weeks dropped → product id → forecast with the week in progress first)."""
    actual, predicted = [], []
    for fold in folds:
        by_product = backtests.get(fold.drop_last)
        if by_product is None or series.product_id not in by_product:
            return None
        actual.append(series.y[fold.test])
        predicted.append(by_product[series.product_id][GAP : GAP + fold.test.size])
    actuals, predictions = np.concatenate(actual), np.concatenate(predicted)
    return CandidateScore(
        GLOBAL, dict(global_model.PARAMS), evaluate(actuals, predictions), actuals - predictions
    )


def choose(candidates: Sequence[CandidateScore]) -> CandidateScore:
    """The lowest WAPE (MAE when every actual week is zero); the naive baseline wins ties,
    then the earlier (simpler) candidate."""
    naive = next((c for c in candidates if c.name == Naive.name), None)
    best = min(enumerate(candidates), key=lambda pair: (pair[1].metrics.score, pair[0]))[1]
    if naive is not None and best.metrics.score >= naive.metrics.score - 1e-9:
        return naive
    return best


def _weeks(count: int) -> str:
    return f"{count}{fr.NBSP}semaine{'' if count == 1 else 's'}"


def reason(result: ProductResult) -> str:
    """Why this model, in plain French (shown as is in « Modèle retenu »)."""
    if result.is_low_confidence:
        return (
            f"Historique de {_weeks(result.history_weeks)} seulement{fr.NBSP}: modèle global, "
            "appris sur tous les produits (catégorie, classe, profil de demande)"
            f"{fr.NBSP}; confiance faible."
        )
    if result.demand_profile == "NO_DEMAND":
        return f"Aucune demande sur l'historique{fr.NBSP}: prévision nulle (référence naïve)."
    if result.model_name == Naive.name:
        return (
            "Aucun modèle ne fait mieux que la référence naïve (la dernière semaine "
            f"reconduite){fr.NBSP}: elle est retenue."
        )
    text = f"{LABELS[result.model_name]}{fr.NBSP}: {PROFILE_PHRASES[result.demand_profile]}"
    if result.metrics is not None and result.naive is not None and result.naive.score > 0:
        gain = 1 - result.metrics.score / result.naive.score
        text += f"{fr.NBSP}; erreur inférieure de {fr.percent(gain, 0)} à la référence naïve"
    return f"{text}."


def _rounded(values: np.ndarray) -> np.ndarray:
    return np.round(np.asarray(values, dtype=float), 2)


def forecast_product(
    series: ProductSeries,
    horizon: int,
    global_forecasts: dict[int, np.ndarray],
    global_backtests: dict[int, dict[int, np.ndarray]],
    global_relative_residuals: np.ndarray,
    global_importances: dict[str, float] | None = None,
) -> ProductResult:
    """Choose a model for one product and forecast its next ``horizon`` weeks.

    ``global_forecasts``: the global model's forecast per product from the full history
    (week in progress first); ``global_backtests``: the same at each backtest origin;
    ``global_relative_residuals``: its residuals over every product, divided by each
    product's mean weekly demand — the interval of a product too new for its own.
    """
    y = series.y.astype(float)
    size = y.size
    profile = series.demand_profile or demand_profile(y)[2]
    context = series.context

    if size < MIN_HISTORY_WEEKS:
        predictions = global_forecasts[series.product_id][GAP : GAP + horizon]
        level = max(float(np.mean(y)) if size else 0.0, 1.0)
        lower, upper = interval(predictions, global_relative_residuals * level)
        result = ProductResult(
            GLOBAL,
            dict(global_model.PARAMS),
            _rounded(predictions),
            _rounded(lower),
            _rounded(upper),
            None,
            None,
            feature_importances=global_importances,
            is_low_confidence=True,
            history_weeks=size,
            demand_profile=profile,
        )
        result.reason = reason(result)
        return _consistent(result)

    folds = outer_folds(size, horizon)
    models = [
        model
        for model in CANDIDATES[profile]
        if all(fold.train_end >= model.min_history for fold in folds) and size >= model.min_history
    ]
    scores = [backtest(model, y, context, folds) for model in models]
    if profile in WITH_GLOBAL:
        scored = global_score(series, folds, global_backtests)
        if scored is not None:
            scores.append(scored)
    chosen = choose(scores)
    naive = next(score for score in scores if score.name == Naive.name)

    importances: dict[str, float] | None = None
    if chosen.name == GLOBAL:
        predictions = global_forecasts[series.product_id][GAP : GAP + horizon]
        importances = global_importances
    else:
        model = next(model for model in models if model.name == chosen.name)
        chosen.params = tune(model, y, context, horizon)
        fitted = model(**chosen.params).fit(y, context)
        predictions = fitted.predict(horizon + GAP)[GAP:]
        importances = fitted.feature_importances()
    lower, upper = interval(predictions, chosen.residuals)
    result = ProductResult(
        chosen.name,
        chosen.params,
        _rounded(predictions),
        _rounded(lower),
        _rounded(upper),
        chosen.metrics,
        naive.metrics,
        scores,
        importances,
        False,
        size,
        profile,
    )
    result.reason = reason(result)
    return _consistent(result)


def _consistent(result: ProductResult) -> ProductResult:
    """0 ≤ lower ≤ forecast ≤ upper after rounding (a database constraint)."""
    result.predictions = np.maximum(result.predictions, 0.0)
    result.lower = np.minimum(np.maximum(result.lower, 0.0), result.predictions)
    result.upper = np.maximum(result.upper, result.predictions)
    return result
