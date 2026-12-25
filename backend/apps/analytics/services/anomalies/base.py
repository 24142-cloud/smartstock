"""What every anomaly detector shares: the ``AnomalyDetector`` interface and its results.

A detector is fitted on the **history** — the movements entered before the batch it
scores, over the last 12 months — then scores the movements of the batch. Fitting on the
past only is what a real nightly run can do, and it keeps the evaluation honest: no
detector ever learns from the movements it judges.

Pure code: pandas DataFrames in (``data.movement_frame`` columns), dataclasses out.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class Settings:
    """The detection parameters (``SystemSettings``)."""

    zscore_threshold: float = 3.5
    burst_count: int = 5
    burst_window_minutes: int = 60
    working_days: tuple[int, ...] = (1, 2, 3, 4, 5)
    working_hours_start: time = time(8, 0)
    working_hours_end: time = time(18, 0)
    medium_threshold: float = 0.4
    high_threshold: float = 0.7
    weight_rules: float = 0.5
    weight_iforest: float = 0.3
    weight_lof: float = 0.2
    iforest_contamination: float = 0.02


@dataclass(frozen=True, slots=True)
class Movement:
    """One row of ``data.movement_frame``, typed (``delta`` is the signed change)."""

    id: int
    product_id: int
    user_id: int
    movement_type: str
    reason: str
    quantity: int
    delta: int
    quantity_after: int
    comment: str
    occurred_at: datetime
    entered_at: datetime | None = None  # server time of entry (``created_at``), local

    @property
    def quantity_before(self) -> int:
        return self.quantity_after - self.delta


def records(frame: pd.DataFrame) -> list[Movement]:
    """The rows of a movement frame as ``Movement`` records, in the frame's order."""
    columns = [
        "id",
        "product_id",
        "user_id",
        "movement_type",
        "reason",
        "quantity",
        "delta",
        "quantity_after",
        "comment",
        "occurred_at",
    ]
    entered = frame["created_at"] if "created_at" in frame else [None] * len(frame)
    return [
        Movement(
            int(pk),
            int(product),
            int(user),
            str(kind),
            str(reason or ""),
            int(quantity),
            int(delta),
            int(after),
            str(comment or ""),
            occurred,
            None if entry is None or pd.isna(entry) else entry,
        )
        for (
            pk,
            product,
            user,
            kind,
            reason,
            quantity,
            delta,
            after,
            comment,
            occurred,
        ), entry in zip(frame[columns].itertuples(index=False, name=None), entered, strict=True)
    ]


@dataclass(frozen=True)
class Factor:
    """One reason an anomaly was raised: a rule that fired or a feature of an ML model."""

    source: str  # "rule", "isolation_forest" or "local_outlier_factor"
    name: str
    label: str
    value: Any
    threshold: Any = None

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "source": self.source,
            "name": self.name,
            "label": self.label,
            "value": self.value,
        }
        if self.threshold is not None:
            out["threshold"] = self.threshold
        return out


@dataclass(frozen=True)
class Finding:
    """What a rule found: one movement, or a group (burst, day, series of adjustments).

    ``strength`` (0-1) says how clearly the rule fired: 0.6 at its threshold, 1 at twice
    the threshold or more. ``window`` identifies the finding in its fingerprint (the
    movement, or the group's first movement / day)."""

    kind: str
    product_id: int
    movement_id: int | None
    related_ids: tuple[int, ...]
    user_id: int | None
    occurred_at: datetime
    strength: float
    explanation: str
    factors: tuple[Factor, ...]
    window: str

    @property
    def movement_ids(self) -> tuple[int, ...]:
        if self.related_ids:
            return self.related_ids
        return () if self.movement_id is None else (self.movement_id,)


@dataclass
class Detection:
    """A detector's result on a batch: a 0-1 score per movement id, the rule findings
    (empty for ML detectors) and, for ML detectors, the most unusual features per
    movement (``top_features[movement id] = [Factor, …]``)."""

    scores: pd.Series
    findings: list[Finding] = field(default_factory=list)
    top_features: dict[int, list[Factor]] = field(default_factory=dict)


def strength(value: float, threshold: float) -> float:
    """0.6 at the threshold, rising linearly to 1 at twice the threshold."""
    if threshold <= 0:
        return 1.0
    return float(min(1.0, 0.6 + 0.4 * max(0.0, value - threshold) / threshold))


class AnomalyDetector(ABC):
    """Fitted on the history, scores a batch of movements (0 = normal, 1 = anomalous)."""

    name: str
    source: str

    @abstractmethod
    def fit(self, history: pd.DataFrame) -> AnomalyDetector:
        """Learn what is usual from the movements entered before the batch."""

    @abstractmethod
    def detect(self, batch: pd.DataFrame, context: pd.DataFrame) -> Detection:
        """Score ``batch``; ``context`` = the history followed by the batch, oldest first
        (bursts and daily totals need the movements just before the batch)."""
