"""ML detectors: ``IsolationForest`` and ``LocalOutlierFactor`` (novelty mode).

Both learn what a usual movement looks like from the history (the movements entered
before the batch, over 12 months, without those a review cleared) and score the batch.
Features of a movement, all computed from the history only:

- ``qty_ratio``: log of the quantity / the product's median quantity for that type;
- ``hour`` (sine and cosine of the local time) and ``weekday``;
- ``minutes_since_previous``: log of the minutes since the previous movement of the
  product;
- the kind of movement (entry, adjustment, loss, return; a sale is the reference);
- ``user_share``: the share of the product's movements entered by this user;
- ``user_deviation``: how far the quantity ratio is from this user's usual ratio.

Scores are normalized to 0-1 from the training scores: the median training movement is
0, the IsolationForest contamination quantile (2 % most unusual) is 0.5 and the most
unusual training movement is 1 - a score above 0.5 means « more unusual than 98 % of the
past ». ``n_jobs=1`` and at most ``MAX_TRAIN`` training rows keep memory flat.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import StandardScaler

from apps.analytics.services.anomalies.base import (
    AnomalyDetector,
    Detection,
    Factor,
    Movement,
    Settings,
    records,
)
from apps.analytics.services.anomalies.rules import WEEKDAYS
from apps.core import formatting as fr

FEATURES = (
    "qty_ratio",
    "hour_sin",
    "hour_cos",
    "weekday",
    "minutes_since_previous",
    "is_in",
    "is_adjustment",
    "is_loss",
    "is_return",
    "user_share",
    "user_deviation",
)
#: Fewer training movements and the ML detectors abstain (the rules still run).
MIN_TRAIN = 300
MAX_TRAIN = 12_000
#: Minutes since the previous movement are capped at 30 days (a first movement too).
MAX_GAP_MINUTES = 30 * 24 * 60
LOF_NEIGHBORS = 20
RANDOM_STATE = 0
#: A feature is named among the « most unusual » when it is this many standard
#: deviations away from the training mean.
TOP_FEATURE_Z = 2.0
TOP_FEATURES = 3
MIN_USER_SPREAD = 0.25


@dataclass
class Stats:
    """What the features need from the history."""

    median_qty: dict[tuple[int, str], float] = field(default_factory=dict)
    type_median: dict[str, float] = field(default_factory=dict)
    user_share: dict[tuple[int, int], float] = field(default_factory=dict)
    user_ratio: dict[int, tuple[float, float]] = field(default_factory=dict)

    def log_ratio(self, movement: Movement) -> float:
        median = self.median_qty.get(
            (movement.product_id, movement.movement_type),
            self.type_median.get(movement.movement_type, 1.0),
        )
        return math.log(max(abs(movement.delta), 1) / max(median, 1.0))


def history_stats(history: list[Movement]) -> Stats:
    stats = Stats()
    quantities: dict[tuple[int, str], list[float]] = defaultdict(list)
    by_type: dict[str, list[float]] = defaultdict(list)
    for movement in history:
        quantity = float(max(abs(movement.delta), 1))
        quantities[(movement.product_id, movement.movement_type)].append(quantity)
        by_type[movement.movement_type].append(quantity)
    stats.median_qty = {key: statistics.median(values) for key, values in quantities.items()}
    stats.type_median = {key: statistics.median(values) for key, values in by_type.items()}
    pairs = Counter((m.product_id, m.user_id) for m in history)
    totals = Counter(m.product_id for m in history)
    stats.user_share = {pair: count / totals[pair[0]] for pair, count in pairs.items()}
    ratios: dict[int, list[float]] = defaultdict(list)
    for movement in history:
        ratios[movement.user_id].append(stats.log_ratio(movement))
    stats.user_ratio = {
        user_id: (
            statistics.fmean(values),
            max(statistics.stdev(values) if len(values) > 1 else 0.0, MIN_USER_SPREAD),
        )
        for user_id, values in ratios.items()
    }
    return stats


def gaps(context: list[Movement]) -> dict[int, float]:
    """{movement id: minutes since the previous movement of its product} (capped)."""
    previous: dict[int, datetime] = {}
    out: dict[int, float] = {}
    for movement in sorted(context, key=lambda m: (m.occurred_at, m.id)):
        before = previous.get(movement.product_id)
        minutes = (
            MAX_GAP_MINUTES
            if before is None
            else (movement.occurred_at - before).total_seconds() / 60
        )
        out[movement.id] = min(max(minutes, 0.0), MAX_GAP_MINUTES)
        previous[movement.product_id] = movement.occurred_at
    return out


def features(rows: list[Movement], minutes: dict[int, float], stats: Stats) -> np.ndarray:
    """The feature matrix of ``rows`` (one row per movement, columns ``FEATURES``)."""
    matrix = np.zeros((len(rows), len(FEATURES)), dtype="float64")
    for index, movement in enumerate(rows):
        moment = movement.occurred_at
        hour = moment.hour + moment.minute / 60
        ratio = stats.log_ratio(movement)
        mean, spread = stats.user_ratio.get(movement.user_id, (0.0, 1.0))
        matrix[index] = (
            ratio,
            math.sin(2 * math.pi * hour / 24),
            math.cos(2 * math.pi * hour / 24),
            moment.weekday() / 6,
            math.log1p(minutes.get(movement.id, MAX_GAP_MINUTES)),
            float(movement.movement_type == "IN"),
            float(movement.movement_type == "ADJUSTMENT"),
            float(movement.reason == "LOSS"),
            float(movement.reason == "RETURN_TO_SUPPLIER"),
            stats.user_share.get((movement.product_id, movement.user_id), 0.0),
            min(max((ratio - mean) / spread, -10.0), 10.0),
        )
    return matrix


def normalize(raw: np.ndarray, train_raw: np.ndarray, contamination: float) -> np.ndarray:
    """Map raw anomaly scores (higher = more unusual) to 0-1 against the training scores:
    median -> 0, contamination quantile -> 0.5, training maximum -> 1."""
    median = float(np.median(train_raw))
    cut = float(np.quantile(train_raw, 1 - contamination))
    top = float(train_raw.max())
    low = np.clip((raw - median) / max(cut - median, 1e-9), 0, 1) * 0.5
    high = 0.5 + 0.5 * np.clip((raw - cut) / max(top - cut, 1e-9), 0, 1)
    return np.where(raw >= cut, high, low)


def describe(name: str, values: np.ndarray, movement: Movement, source: str) -> Factor:
    """A feature of ``movement`` (its row ``values``) as a factor with a French label."""
    column = dict(zip(FEATURES, values.tolist(), strict=True))
    moment = movement.occurred_at
    match name:
        case "qty_ratio":
            ratio = round(math.exp(column[name]), 1)
            return Factor(source, name, "Quantité / médiane du produit", ratio)
        case "hour":
            return Factor(source, name, "Heure", f"{moment:%H:%M}")
        case "weekday":
            return Factor(source, name, "Jour", WEEKDAYS[moment.weekday()])
        case "minutes_since_previous":
            minutes = round(math.expm1(column[name]))
            return Factor(source, name, "Minutes depuis le mouvement précédent", minutes)
        case "user_share":
            share = fr.percent(column[name], 0)
            label = "Part des mouvements du produit saisis par l'utilisateur"
            return Factor(source, name, label, share)
        case "user_deviation":
            label = "Écart à l'habitude de l'utilisateur (écarts-types)"
            return Factor(source, name, label, round(column[name], 1))
        case _:
            kinds = {
                "is_in": "Entrée",
                "is_adjustment": "Ajustement",
                "is_loss": "Perte",
                "is_return": "Retour fournisseur",
            }
            return Factor(source, name, "Type de mouvement", kinds.get(name, name))


def top_features(scaled: np.ndarray) -> list[str]:
    """The most unusual features of one standardized row (hour sine / cosine as one)."""
    names: list[str] = []
    for column in np.argsort(-np.abs(scaled)):
        if abs(float(scaled[column])) < TOP_FEATURE_Z:
            break
        name = FEATURES[int(column)]
        key = "hour" if name.startswith("hour_") else name
        if key not in names:
            names.append(key)
        if len(names) == TOP_FEATURES:
            break
    return names


class MlDetector(AnomalyDetector):
    def __init__(self, settings: Settings, excluded: set[int] | None = None) -> None:
        self.settings = settings
        self.excluded = excluded or set()
        self.ready = False

    def train(self, matrix: np.ndarray) -> np.ndarray:
        """Fit on ``matrix`` and return the raw training scores (higher = unusual)."""
        raise NotImplementedError

    def raw_scores(self, matrix: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def scale(self, matrix: np.ndarray) -> np.ndarray:
        return np.asarray(self.scaler.transform(matrix), dtype="float64")

    def fit(self, history: pd.DataFrame) -> MlDetector:
        rows = records(history)
        train = [movement for movement in rows if movement.id not in self.excluded]
        self.ready = len(train) >= MIN_TRAIN
        if not self.ready:
            return self
        if len(train) > MAX_TRAIN:
            picked = np.random.default_rng(RANDOM_STATE).choice(
                len(train), MAX_TRAIN, replace=False
            )
            train = [train[int(position)] for position in sorted(picked)]
        self.stats = history_stats(rows)
        matrix = features(train, gaps(rows), self.stats)
        self.scaler = StandardScaler().fit(matrix)
        self.train_raw = self.train(self.scale(matrix))
        return self

    def detect(self, batch: pd.DataFrame, context: pd.DataFrame) -> Detection:
        rows = records(batch)
        index = pd.Index([movement.id for movement in rows])
        if not self.ready or not rows:
            return Detection(scores=pd.Series(np.nan, index=index, dtype="float64"))
        matrix = features(rows, gaps(records(context)), self.stats)
        scaled = self.scale(matrix)
        scores = normalize(
            self.raw_scores(scaled), self.train_raw, self.settings.iforest_contamination
        )
        top: dict[int, list[Factor]] = {}
        for position, movement in enumerate(rows):
            if scores[position] >= 0.5:
                top[movement.id] = [
                    describe(name, matrix[position], movement, self.source)
                    for name in top_features(scaled[position])
                ]
        return Detection(scores=pd.Series(scores, index=index), top_features=top)


class IsolationForestDetector(MlDetector):
    name = "ISOLATION_FOREST"
    source = "isolation_forest"

    def train(self, matrix: np.ndarray) -> np.ndarray:
        self.model = IsolationForest(
            n_estimators=100,
            contamination=self.settings.iforest_contamination,  # pyright: ignore[reportArgumentType]
            random_state=RANDOM_STATE,
            n_jobs=1,
        ).fit(matrix)
        return -self.model.score_samples(matrix)

    def raw_scores(self, matrix: np.ndarray) -> np.ndarray:
        return -self.model.score_samples(matrix)


class LocalOutlierFactorDetector(MlDetector):
    name = "LOCAL_OUTLIER_FACTOR"
    source = "local_outlier_factor"

    def train(self, matrix: np.ndarray) -> np.ndarray:
        self.model = LocalOutlierFactor(
            n_neighbors=min(LOF_NEIGHBORS, len(matrix) - 1), novelty=True, n_jobs=1
        ).fit(matrix)
        return -self.model.negative_outlier_factor_

    def raw_scores(self, matrix: np.ndarray) -> np.ndarray:
        return -self.model.score_samples(matrix)
