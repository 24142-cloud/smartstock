"""scikit-learn models on the lag features: Ridge, random forest, gradient boosting.

Multi-week forecasts are recursive: the prediction of week t + 1 becomes the lag 1 of
week t + 2. Every model uses one CPU (``n_jobs=1``) and small grids, to stay light on a
small machine. Feature importances are permutation importances on the training weeks,
normalised to sum to 1.
"""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np
from sklearn.base import RegressorMixin
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from apps.analytics.services.forecasting import features
from apps.analytics.services.forecasting.base import Forecaster, SeriesContext

#: Training weeks needed beyond the longest lag (a few dozen rows to learn from).
MIN_TRAINING_ROWS = 18
SEED = 0


class SklearnForecaster(Forecaster):
    min_history: ClassVar[int] = features.first_complete_row(False) + MIN_TRAINING_ROWS

    def estimator(self) -> Any:
        raise NotImplementedError

    def fit(self, y: np.ndarray, context: SeriesContext) -> SklearnForecaster:
        if y.size < self.min_history:
            raise ValueError(f"{self.name} needs {self.min_history} weeks of history.")
        seasonal = y.size >= features.SEASONAL_LAG + MIN_TRAINING_ROWS
        x, target = features.training_matrix(y, context.weeks, context.unit_price, seasonal)
        self._seasonal = seasonal
        self._x, self._target = x, target
        self._history = y.astype(float)
        self._context = context
        self._model = self.estimator().fit(x, target)
        return self

    def predict(self, steps: int) -> np.ndarray:
        history = self._history.copy()
        out = []
        for week in self._context.future_weeks(steps):
            x = features.row(history, week, history.size, self._context.unit_price, self._seasonal)
            value = max(float(self._model.predict(np.asarray([x]))[0]), 0.0)
            out.append(value)
            history = np.append(history, value)
        return np.asarray(out)

    def feature_importances(self) -> dict[str, float] | None:
        result: Any = permutation_importance(
            self._model, self._x, self._target, n_repeats=5, random_state=SEED, n_jobs=1
        )
        scores = np.maximum(np.asarray(result.importances_mean, dtype=float), 0.0)
        total = float(scores.sum())
        if total <= 0:
            return None
        pairs = sorted(
            zip(features.names(self._seasonal), scores / total, strict=True),
            key=lambda pair: -pair[1],
        )
        return {name: round(float(share), 4) for name, share in pairs if share >= 0.005}


class RidgeForecaster(SklearnForecaster):
    name: ClassVar[str] = "ridge"

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        return [{"alpha": alpha} for alpha in (0.3, 3.0, 30.0)]

    def estimator(self) -> Any:
        return make_pipeline(StandardScaler(), Ridge(alpha=float(self.params.get("alpha", 3.0))))


class RandomForestForecaster(SklearnForecaster):
    name: ClassVar[str] = "random_forest"

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        return [{"max_depth": 4}, {"max_depth": 8}]

    def estimator(self) -> RegressorMixin:
        return RandomForestRegressor(
            n_estimators=60,
            max_depth=self.params.get("max_depth", 6),
            min_samples_leaf=2,
            random_state=SEED,
            n_jobs=1,
        )


class GradientBoostingForecaster(SklearnForecaster):
    name: ClassVar[str] = "hist_gradient_boosting"

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        return [{"learning_rate": 0.05}, {"learning_rate": 0.15}]

    def estimator(self) -> RegressorMixin:
        return HistGradientBoostingRegressor(
            learning_rate=float(self.params.get("learning_rate", 0.1)),
            max_iter=80,
            max_depth=3,
            min_samples_leaf=5,
            early_stopping=False,  # pyright: ignore[reportArgumentType]
            random_state=SEED,
        )
