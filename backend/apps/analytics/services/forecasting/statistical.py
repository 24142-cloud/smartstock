"""Statistical models written with NumPy: simple exponential smoothing, Holt, and
Croston / SBA for intermittent demand."""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np

from apps.analytics.services.forecasting.base import Forecaster, SeriesContext


class SimpleExponentialSmoothing(Forecaster):
    """Level ``l = alpha·y + (1 − alpha)·l``, initialised on the first week; flat forecast."""

    name: ClassVar[str] = "ses"
    min_history: ClassVar[int] = 2

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        return [{"alpha": alpha} for alpha in (0.1, 0.2, 0.3, 0.5)]

    def fit(self, y: np.ndarray, context: SeriesContext) -> SimpleExponentialSmoothing:
        alpha = float(self.params.get("alpha", 0.3))
        level = float(y[0])
        for value in y[1:]:
            level = alpha * float(value) + (1 - alpha) * level
        self._level = level
        return self

    def predict(self, steps: int) -> np.ndarray:
        return np.full(steps, max(self._level, 0.0))


class Holt(Forecaster):
    """Holt's linear trend: level and slope smoothed with alpha and beta; the forecast follows
    the slope. Initial level = first week, initial slope = second − first week."""

    name: ClassVar[str] = "holt"
    min_history: ClassVar[int] = 4

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        return [{"alpha": alpha, "beta": beta} for alpha in (0.2, 0.4, 0.8) for beta in (0.05, 0.2)]

    def fit(self, y: np.ndarray, context: SeriesContext) -> Holt:
        alpha = float(self.params.get("alpha", 0.4))
        beta = float(self.params.get("beta", 0.1))
        level = float(y[0])
        slope = float(y[1] - y[0]) if y.size > 1 else 0.0
        for value in y[1:]:
            previous = level
            level = alpha * float(value) + (1 - alpha) * (level + slope)
            slope = beta * (level - previous) + (1 - beta) * slope
        self._level, self._slope = level, slope
        return self

    def predict(self, steps: int) -> np.ndarray:
        horizon = np.arange(1, steps + 1, dtype=float)
        return np.maximum(self._level + horizon * self._slope, 0.0)


class Croston(Forecaster):
    """Croston: the size of the non-zero demands (z) and the interval between them (p)
    are smoothed separately with alpha; forecast per week = z ÷ p."""

    name: ClassVar[str] = "croston"
    min_history: ClassVar[int] = 4
    #: SBA multiplies by (1 − alpha/2) to remove Croston's positive bias.
    debiased: ClassVar[bool] = False

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        return [{"alpha": alpha} for alpha in (0.1, 0.2, 0.3)]

    def fit(self, y: np.ndarray, context: SeriesContext) -> Croston:
        alpha = float(self.params.get("alpha", 0.1))
        demand_weeks = np.flatnonzero(y > 0)
        if demand_weeks.size == 0:
            self._rate = 0.0
            return self
        first = int(demand_weeks[0])
        size, interval = float(y[first]), float(first + 1)
        last = first
        for week in demand_weeks[1:]:
            size += alpha * (float(y[week]) - size)
            interval += alpha * (float(week - last) - interval)
            last = int(week)
        factor = 1 - alpha / 2 if self.debiased else 1.0
        self._rate = factor * size / interval
        return self

    def predict(self, steps: int) -> np.ndarray:
        return np.full(steps, max(self._rate, 0.0))


class SBA(Croston):
    """Syntetos-Boylan approximation: Croston × (1 − alpha/2)."""

    name: ClassVar[str] = "croston_sba"
    debiased: ClassVar[bool] = True
