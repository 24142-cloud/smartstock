"""Trend and seasonality of a product's weekly demand (``endpoints.md`` § 11.2).

- Trend: the last 12 weeks against the 12 before; ±5 % or less is stable.
- Seasonality: monthly index = mean weekly demand of the weeks of that month (by their
  Thursday, as ISO weeks) ÷ mean weekly demand over the whole history. A month at 1.2 or
  more is a peak; it needs a year of history to mean anything.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import numpy as np

from apps.core import formatting as fr

TREND_WEEKS = 12
TREND_THRESHOLD = 0.05
PEAK_INDEX = 1.2
SEASONALITY_MIN_WEEKS = 52

MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip


def _join(words: list[str]) -> str:
    if len(words) == 1:
        return words[0]
    return f"{', '.join(words[:-1])} et {words[-1]}"


def trend(y: np.ndarray) -> dict[str, Any]:
    """``direction`` UP / DOWN / STABLE (``None`` under 24 weeks), ``change_pct`` and a
    French ``label``."""
    window = TREND_WEEKS
    if y.size < 2 * window:
        return {
            "direction": None,
            "change_pct": None,
            "label": f"Historique trop court pour mesurer une tendance (moins de "
            f"{2 * window}{fr.NBSP}semaines).",
        }
    recent, before = float(np.sum(y[-window:])), float(np.sum(y[-2 * window : -window]))
    period = f"sur les {window}{fr.NBSP}dernières semaines par rapport aux {window} précédentes"
    if before <= 0:
        if recent <= 0:
            return {
                "direction": "STABLE",
                "change_pct": None,
                "label": f"Aucune demande sur les {2 * window}{fr.NBSP}dernières semaines.",
            }
        return {
            "direction": "UP",
            "change_pct": None,
            "label": f"Demande apparue {period} (aucune avant).",
        }
    change = (recent - before) / before
    if change > TREND_THRESHOLD:
        direction, label = "UP", f"Demande en hausse de {fr.percent(change, 0)} {period}."
    elif change < -TREND_THRESHOLD:
        direction, label = "DOWN", f"Demande en baisse de {fr.percent(-change, 0)} {period}."
    else:
        direction, label = "STABLE", f"Demande stable {period} ({fr.percent(change, 0)})."
    return {"direction": direction, "change_pct": round(change, 4), "label": label}


def seasonality(y: np.ndarray, weeks: tuple[date, ...]) -> dict[str, Any]:
    """Monthly index over the whole history, the peak months and a French ``label``."""
    by_month: list[dict[str, Any]] = []
    overall = float(np.mean(y)) if y.size else 0.0
    months = np.asarray([(week + timedelta(days=3)).month for week in weeks])
    for month in range(1, 13):
        values = y[months == month]
        if values.size == 0:
            continue
        average = float(np.mean(values))
        by_month.append(
            {
                "month": month,
                "avg_weekly_qty": round(average, 2),
                "index": round(average / overall, 3) if overall > 0 else None,
            }
        )
    if y.size < SEASONALITY_MIN_WEEKS:
        return {
            "by_month": by_month,
            "peak_months": [],
            "label": "Moins d'un an d'historique : la saisonnalité ne peut pas encore être "
            "mesurée.",
        }
    if overall <= 0:
        return {
            "by_month": by_month,
            "peak_months": [],
            "label": "Aucune demande sur l'historique.",
        }
    peaks = [row["month"] for row in by_month if (row["index"] or 0) >= PEAK_INDEX]
    if not peaks:
        label = (
            "Pas de saisonnalité marquée : aucun mois ne dépasse de 20 % la demande "
            "hebdomadaire moyenne."
        )
    else:
        label = f"Demande plus forte en {_join([MONTHS[month - 1] for month in peaks])}."
    return {"by_month": by_month, "peak_months": peaks, "label": label}
