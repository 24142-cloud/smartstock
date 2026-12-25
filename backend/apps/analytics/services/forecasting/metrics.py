"""Forecast accuracy metrics and the empirical prediction interval.

WAPE = Σ|error| ÷ Σ actual: unlike MAPE it stays defined when some weeks have no demand;
it is ``None`` only when every actual week is zero (then MAE decides). Bias = mean of
(forecast − actual): positive = the model over-forecasts.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: The 80 % interval: 10th and 90th percentiles of the backtest residuals.
INTERVAL_PERCENTILES = (10.0, 90.0)


@dataclass(frozen=True)
class Metrics:
    mae: float
    rmse: float
    wape: float | None
    bias: float
    abs_error_sum: float
    actual_sum: float
    weeks: int

    @property
    def score(self) -> float:
        """What model selection minimises: WAPE, or MAE when every actual week is zero."""
        return self.wape if self.wape is not None else self.mae

    def as_dict(self) -> dict[str, float | int | None]:
        return {
            "mae": round(self.mae, 4),
            "rmse": round(self.rmse, 4),
            "wape": None if self.wape is None else round(self.wape, 4),
            "bias": round(self.bias, 4),
            "abs_error_sum": round(self.abs_error_sum, 4),
            "actual_sum": round(self.actual_sum, 4),
            "weeks": self.weeks,
        }


def wape(actual: np.ndarray, predicted: np.ndarray) -> float | None:
    """Σ|actual − predicted| ÷ Σ actual; 0 when both are all zero, ``None`` when only the
    actual weeks are (a ratio over nothing)."""
    total = float(np.sum(actual))
    error = float(np.sum(np.abs(actual - predicted)))
    if total <= 0:
        return 0.0 if error == 0 else None
    return error / total


def evaluate(actual: np.ndarray, predicted: np.ndarray) -> Metrics:
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if actual.size == 0:
        raise ValueError("No week to evaluate.")
    errors = predicted - actual
    return Metrics(
        mae=float(np.mean(np.abs(errors))),
        rmse=float(np.sqrt(np.mean(errors**2))),
        wape=wape(actual, predicted),
        bias=float(np.mean(errors)),
        abs_error_sum=float(np.sum(np.abs(errors))),
        actual_sum=float(np.sum(actual)),
        weeks=int(actual.size),
    )


def interval(predictions: np.ndarray, residuals: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(lower, upper): the forecast plus the 10th / 90th percentiles of the backtest
    residuals (actual − forecast), never below 0 and always around the forecast."""
    predictions = np.asarray(predictions, dtype=float)
    if residuals.size == 0:
        return predictions.copy(), predictions.copy()
    low, high = np.percentile(residuals, INTERVAL_PERCENTILES)
    lower = np.maximum(0.0, np.minimum(predictions + low, predictions))
    upper = np.maximum(predictions + high, predictions)
    return lower, upper
