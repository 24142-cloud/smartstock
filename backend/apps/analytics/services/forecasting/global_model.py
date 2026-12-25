"""The global model: one ``HistGradientBoostingRegressor`` trained on every product.

Each row is one week of one product: the lag features of that product plus what
describes it (category, ABC / XYZ class, demand profile, unit price). Lags a short
history cannot fill are left missing (the model handles NaN), so it can forecast a
product with a few weeks of history — the only option under 8 weeks — and it is an
extra candidate for the others. Poisson loss: demand is a count, never negative.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

from apps.analytics.services.forecasting import features
from apps.analytics.services.forecasting.base import SeriesContext

NAME = "global_gradient_boosting"
SEED = 0
#: Rows used to measure permutation importances (a sample keeps it fast).
IMPORTANCE_SAMPLE = 1500
PROFILES = ("SMOOTH", "ERRATIC", "INTERMITTENT", "LUMPY", "NO_DEMAND")
PRODUCT_FEATURES = ["category", "abc_class", "xyz_class", "demand_profile"]
PARAMS: dict[str, Any] = {
    "loss": "poisson",
    "learning_rate": 0.08,
    "max_iter": 150,
    "max_leaf_nodes": 15,
    "min_samples_leaf": 20,
}


@dataclass(frozen=True)
class ProductSeries:
    """One product's weekly demand, from its first week to the last complete week."""

    product_id: int
    y: np.ndarray
    weeks: tuple[date, ...]
    unit_price: float = 0.0
    category_id: int | None = None
    abc_class: str | None = None
    xyz_class: str | None = None
    demand_profile: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def context(self) -> SeriesContext:
        return SeriesContext(self.weeks, self.unit_price)


def names() -> list[str]:
    return [*features.names(True), *PRODUCT_FEATURES]


class GlobalModel:
    """Fitted on the panel truncated by ``drop_last`` weeks (a backtest origin, or 0)."""

    def __init__(self, panel: list[ProductSeries]) -> None:
        self.panel = panel
        categories = sorted({s.category_id for s in panel if s.category_id is not None})
        self._category_code = {category: code for code, category in enumerate(categories)}
        self._model: HistGradientBoostingRegressor | None = None
        self._x = np.empty((0, len(names())))
        self._target = np.empty(0)

    def _product_codes(self, series: ProductSeries) -> list[float]:
        def code(value: Any, choices: dict[Any, int] | tuple[str, ...]) -> float:
            if isinstance(choices, tuple):
                return float(choices.index(value)) if value in choices else math.nan
            return float(choices[value]) if value in choices else math.nan

        return [
            code(series.category_id, self._category_code),
            code(series.abc_class, ("A", "B", "C")),
            code(series.xyz_class, ("X", "Y", "Z")),
            code(series.demand_profile, PROFILES),
        ]

    def _row(self, series: ProductSeries, history: np.ndarray, week: date) -> list[float]:
        base = features.row(history, week, history.size, math.log1p(series.unit_price), True)
        return [*base, *self._product_codes(series)]

    def fit(self, drop_last: int) -> GlobalModel:
        rows: list[list[float]] = []
        target: list[float] = []
        for series in self.panel:
            end = series.y.size - drop_last
            for t in range(max(end, 0)):
                rows.append(self._row(series, series.y[:t], series.weeks[t]))
                target.append(float(series.y[t]))
        self._x = np.asarray(rows, dtype=float).reshape(-1, len(names()))
        self._target = np.asarray(target, dtype=float)
        if self._target.size == 0 or self._target.sum() <= 0:
            self._model = None
            return self
        mask = [name in PRODUCT_FEATURES for name in names()]
        self._model = HistGradientBoostingRegressor(
            **PARAMS,
            categorical_features=mask,  # pyright: ignore[reportArgumentType]
            random_state=SEED,
        ).fit(self._x, self._target)
        return self

    def predict(self, drop_last: int, steps: int) -> dict[int, np.ndarray]:
        """Recursive forecast of ``steps`` weeks after each product's truncated history,
        all products predicted together week after week."""
        histories = {
            s.product_id: s.y[: max(s.y.size - drop_last, 0)].astype(float) for s in self.panel
        }
        out: dict[int, list[float]] = {s.product_id: [] for s in self.panel}
        for step in range(steps):
            rows = []
            for series in self.panel:
                history = histories[series.product_id]
                end = series.y.size - drop_last
                week = series.weeks[0] if end <= 0 else series.weeks[end - 1]
                rows.append(self._row(series, history, _shift(week, step + (end > 0))))
            if self._model is None:
                values = np.zeros(len(rows))
            else:
                values = np.maximum(self._model.predict(np.asarray(rows, dtype=float)), 0.0)
            for series, value in zip(self.panel, values, strict=True):
                out[series.product_id].append(float(value))
                histories[series.product_id] = np.append(histories[series.product_id], value)
        return {product_id: np.asarray(values) for product_id, values in out.items()}

    def feature_importances(self) -> dict[str, float] | None:
        if self._model is None or self._target.size < 10:
            return None
        rng = np.random.default_rng(SEED)
        size = min(IMPORTANCE_SAMPLE, self._target.size)
        sample = rng.choice(self._target.size, size=size, replace=False)
        result: Any = permutation_importance(
            self._model,
            self._x[sample],
            self._target[sample],
            n_repeats=3,
            random_state=SEED,
            n_jobs=1,
        )
        scores = np.maximum(np.asarray(result.importances_mean, dtype=float), 0.0)
        total = float(scores.sum())
        if total <= 0:
            return None
        pairs = sorted(zip(names(), scores / total, strict=True), key=lambda pair: -pair[1])
        return {name: round(float(share), 4) for name, share in pairs if share >= 0.005}


def _shift(week: date, weeks: int) -> date:
    return week + timedelta(weeks=weeks)
