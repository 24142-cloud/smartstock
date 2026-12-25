"""Features of the ML models, built only from the weeks **before** the predicted one.

Lags 1, 2, 3, 4, 8 (and 52 when the history is long enough), rolling mean / std / min /
max of the previous weeks, week of year and month as sin/cos, a trend index and the
unit price. A feature row for week ``t`` reads ``history[:t]`` only, so training rows
never see the future and the same function drives the recursive multi-week forecast.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

LAGS = (1, 2, 3, 4, 8)
SEASONAL_LAG = 52
ROLLING_MEAN_WINDOWS = (4, 8)
ROLLING_WINDOW = 8
#: Weeks of the year, on average (365.25 ÷ 7).
YEAR_WEEKS = 52.1775

CALENDAR = ["week_sin", "week_cos", "month_sin", "month_cos"]


def names(seasonal: bool) -> list[str]:
    lags = [*LAGS, SEASONAL_LAG] if seasonal else list(LAGS)
    return [
        *(f"lag_{lag}" for lag in lags),
        *(f"rolling_mean_{window}" for window in ROLLING_MEAN_WINDOWS),
        f"rolling_std_{ROLLING_WINDOW}",
        f"rolling_min_{ROLLING_WINDOW}",
        f"rolling_max_{ROLLING_WINDOW}",
        *CALENDAR,
        "trend",
        "unit_price",
    ]


def calendar(week: date) -> list[float]:
    """Week of year and month (of the week's Thursday, as ISO weeks) as sin / cos."""
    thursday = week + timedelta(days=3)
    week_angle = 2 * math.pi * thursday.isocalendar().week / YEAR_WEEKS
    month_angle = 2 * math.pi * (thursday.month - 1) / 12
    return [
        math.sin(week_angle),
        math.cos(week_angle),
        math.sin(month_angle),
        math.cos(month_angle),
    ]


def row(
    history: np.ndarray, week: date, trend: int, unit_price: float, seasonal: bool
) -> list[float]:
    """The features of the week starting ``week``, from the weeks before it (``history``,
    oldest first). Missing lags or windows are NaN."""
    size = history.size
    lags = [*LAGS, SEASONAL_LAG] if seasonal else list(LAGS)
    values = [float(history[-lag]) if size >= lag else math.nan for lag in lags]
    for window in ROLLING_MEAN_WINDOWS:
        values.append(float(np.mean(history[-window:])) if size else math.nan)
    recent = history[-ROLLING_WINDOW:]
    if size:
        values += [float(np.std(recent)), float(np.min(recent)), float(np.max(recent))]
    else:
        values += [math.nan, math.nan, math.nan]
    return [*values, *calendar(week), float(trend), unit_price]


def first_complete_row(seasonal: bool) -> int:
    """The first week whose lags and windows are all available."""
    return SEASONAL_LAG if seasonal else max(*LAGS, ROLLING_WINDOW)


def training_matrix(
    y: np.ndarray, weeks: tuple[date, ...], unit_price: float, seasonal: bool
) -> tuple[np.ndarray, np.ndarray]:
    """(X, target) of every week with complete features."""
    start = first_complete_row(seasonal)
    rows = [row(y[:t], weeks[t], t, unit_price, seasonal) for t in range(start, y.size)]
    return np.asarray(rows, dtype=float).reshape(-1, len(names(seasonal))), y[start:].astype(float)
