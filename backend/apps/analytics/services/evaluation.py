"""Evaluation of anomaly detection on the anomalies injected by ``seed_demo_data``.

The ground truth (``docs/evaluation/injected_anomalies.csv``) is read **here only**: the
detectors never see it, neither to train nor to choose a threshold for the application.
The history is scored exactly as a first detection run scores it — month after month,
each month with detectors fitted on the 12 months entered before it — but nothing is
written. Each movement then has three scores (0-1):

- **rules**: the strength of the strongest rule it fired (0 when none);
- **ML**: IsolationForest and LOF combined with their ensemble weights;
- **ensemble**: the score the application stores (rules + ML, groups included).

For each: precision, recall and F1 at the application's threshold (a rule fires; ML
score ≥ 0.5, i.e. beyond the contamination quantile; ensemble ≥ the medium-risk
threshold), the precision-recall curve, its average precision, and the threshold that
maximizes F1. A movement counts as detected when its score reaches the threshold; the
injected labels are movements (a burst of 7 exits = 7 labels).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve

from apps.analytics.services import detection
from apps.analytics.services.anomalies.base import Settings

METHODS = ("rules", "ml", "ensemble")
METHOD_LABELS = {"rules": "Règles seules", "ml": "ML seul", "ensemble": "Ensemble"}


CURVE_POINTS = 200


def load_labels(path: Path) -> dict[int, str]:
    """{movement id: injected kind} from the ground-truth file."""
    with path.open(encoding="utf-8", newline="") as handle:
        return {int(row["movement_id"]): row["kind"] for row in csv.DictReader(handle)}


def score_history(today: date, settings: Settings) -> pd.DataFrame:
    """Every movement scored as a first detection run would score it (index = movement
    id; columns ``rules``, ``iforest``, ``lof``, ``ml``, ``ensemble``)."""
    from apps.analytics.models import AnalyticsRun, RunModule

    probe = AnalyticsRun(module=RunModule.ANOMALIES)  # never saved: no previous run used
    start, end = detection.first_range(probe, today)
    frames: list[pd.DataFrame] = []
    cursor = start
    while cursor is not None and cursor < end:
        stop = min(detection.next_month(cursor), end)
        frames.append(detection.score_window(cursor, stop, settings, excluded=set()).scores)
        cursor = stop
    if not frames:
        return pd.DataFrame(columns=["rules", "iforest", "lof", "ml", "ensemble"])
    return pd.concat(frames)


@dataclass(frozen=True)
class Metrics:
    threshold: float
    precision: float
    recall: float
    f1: float
    flagged: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "threshold": round(self.threshold, 4),
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
            "flagged": self.flagged,
        }


def at_threshold(
    truth: np.ndarray, scores: np.ndarray, threshold: float, strict: bool = False
) -> Metrics:
    predicted = scores > threshold if strict else scores >= threshold
    true_positive = int(np.sum(predicted & truth))
    flagged = int(np.sum(predicted))
    positives = int(np.sum(truth))
    precision = true_positive / flagged if flagged else 0.0
    recall = true_positive / positives if positives else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return Metrics(threshold, precision, recall, f1, flagged)


def best_threshold(truth: np.ndarray, scores: np.ndarray) -> Metrics:
    """The threshold of the precision-recall curve with the best F1."""
    precision, recall, thresholds = precision_recall_curve(truth, scores)
    f1 = np.where(precision + recall > 0, 2 * precision * recall / (precision + recall + 1e-12), 0)
    index = int(np.argmax(f1[:-1])) if len(thresholds) else 0
    threshold = float(thresholds[index]) if len(thresholds) else 0.0
    return at_threshold(truth, scores, threshold)


def thin_curve(
    precision: np.ndarray, recall: np.ndarray, points: int = CURVE_POINTS
) -> dict[str, list[float]]:
    """At most ``points`` evenly spaced points of the curve, both ends kept.

    The curve has one point per distinct score (tens of thousands with ML); the chart and
    the stored report need its shape only — the best threshold is found on the full curve.
    """
    keep = np.unique(np.linspace(0, len(precision) - 1, min(points, len(precision))).round())
    index = keep.astype(int)
    return {
        "precision": [round(float(v), 4) for v in precision[index]],
        "recall": [round(float(v), 4) for v in recall[index]],
    }


def evaluate(scores: pd.DataFrame, labels: dict[int, str], settings: Settings) -> dict[str, Any]:
    """Metrics of the three methods on the scored movements (labels outside the scored
    period — the warm-up — are left out of both sides)."""
    ids = scores.index.to_numpy()
    truth = np.isin(ids, np.array(list(labels), dtype="int64"))
    defaults = {
        "rules": (0.0, True),
        "ml": (0.5, False),
        "ensemble": (settings.medium_threshold, False),
    }
    out: dict[str, Any] = {
        "movements": len(ids),
        "anomalies": int(truth.sum()),
        "methods": {},
    }
    kinds = pd.Series([labels.get(int(pk), "") for pk in ids], index=ids)
    for method in METHODS:
        column = scores[method].astype("float64")
        values = column.fillna(0.0).to_numpy()
        threshold, strict = defaults[method]
        precision, recall, _ = precision_recall_curve(truth, values)
        default = at_threshold(truth, values, threshold, strict=strict)
        flagged = values > threshold if strict else values >= threshold
        recall_by_kind = {
            kind: round(float(np.mean(flagged[(kinds == kind).to_numpy()])), 4)
            for kind in sorted(set(labels.values()))
            if bool((kinds == kind).any())
        }
        out["methods"][method] = {
            "label": METHOD_LABELS[method],
            "default": default.as_dict(),
            "best": best_threshold(truth, values).as_dict(),
            "average_precision": round(float(average_precision_score(truth, values)), 4),
            "recall_by_kind": recall_by_kind,
            "curve": thin_curve(precision[::-1], recall[::-1]),
        }
    return out
