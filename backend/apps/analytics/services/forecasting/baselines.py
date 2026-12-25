"""Baselines every model is compared with: naive, seasonal naive and moving average."""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np

from apps.analytics.services.forecasting.base import Forecaster, SeriesContext

SEASON_WEEKS = 52


class Naive(Forecaster):
    """Next weeks = the last observed week. The reference every model must beat."""

    name: ClassVar[str] = "naive"

    def fit(self, y: np.ndarray, context: SeriesContext) -> Naive:
        self._last = float(y[-1]) if y.size else 0.0
        return self

    def predict(self, steps: int) -> np.ndarray:
        return np.full(steps, max(self._last, 0.0))


class SeasonalNaive(Forecaster):
    """Next weeks = the same weeks one year (52 weeks) earlier."""

    name: ClassVar[str] = "seasonal_naive"
    min_history: ClassVar[int] = SEASON_WEEKS

    def fit(self, y: np.ndarray, context: SeriesContext) -> SeasonalNaive:
        if y.size < SEASON_WEEKS:
            raise ValueError("Seasonal naive needs 52 weeks of history.")
        self._season = y[-SEASON_WEEKS:].astype(float)
        return self

    def predict(self, steps: int) -> np.ndarray:
        repeats = int(np.ceil(steps / SEASON_WEEKS))
        return np.maximum(np.tile(self._season, repeats)[:steps], 0.0)


class MovingAverage(Forecaster):
    """Next weeks = the mean of the last ``window`` weeks."""

    name: ClassVar[str] = "moving_average"
    min_history: ClassVar[int] = 4

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        return [{"window": 4}, {"window": 8}, {"window": 12}]

    def fit(self, y: np.ndarray, context: SeriesContext) -> MovingAverage:
        window = int(self.params.get("window", 4))
        self._mean = float(np.mean(y[-window:])) if y.size else 0.0
        return self

    def predict(self, steps: int) -> np.ndarray:
        return np.full(steps, max(self._mean, 0.0))
