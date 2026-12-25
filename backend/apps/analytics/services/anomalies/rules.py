"""Rule detectors: explainable, one French sentence per finding.

- ``LARGE_OUT``: an exit (sale, internal use) whose robust z-score against the product's
  usual exits - median and MAD of the last 12 months - exceeds the threshold (3.5) and
  which is at least 3 times the usual exit;
- ``LOSS_SPIKE``: a loss measured the same way against the product's usual exits;
- ``BURST``: at least 5 movements on one product by one user within 60 minutes;
- ``SUDDEN_VARIATION``: a day whose exits are far above the product's usual daily
  demand - robust z-score over its last 84 days, at least 3 times their mean, and above
  the product's highest day of the 12 months before (a lumpy or seasonal product's own
  peaks are not sudden changes) - not counting the exits already flagged one by one;
- ``LARGE_ADJUSTMENT``: an adjustment of at least 5 units and 20 % of the stock;
- ``FREQUENT_ADJUSTMENTS``: at least 3 adjustments on one product within 24 hours;
- ``OFF_HOURS``: a movement on a day that is not a working day, or outside the working
  hours (``SystemSettings``, business time zone);
- ``STOCK_INCONSISTENCY``: the stored quantity differs from the sum of the movements.

The MAD is floored at one unit: quantities are whole numbers, and a product always sold
by one unit would otherwise make every second unit « infinitely » unusual. Whole numbers
also make the MAD small for small quantities (a product sold by 4 or 5 has a MAD of 1),
hence the ratio conditions: an exit of 11 where 4 is usual is not suspicious, a day the
product's own past already saw is not a sudden change.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

from apps.analytics.services.anomalies.base import (
    AnomalyDetector,
    Detection,
    Factor,
    Finding,
    Movement,
    Settings,
    records,
    strength,
)
from apps.core import formatting as fr

#: Robust z = 0.6745 x (x - median) / MAD (0.6745 makes the MAD comparable to a sigma).
MAD_SCALE = 0.6745
MIN_MAD = 1.0
#: Exits behind a product's usual exit; fewer and the product is not judged.
MIN_EXITS = 10
#: A large exit is also at least this many times the usual exit.
LARGE_OUT_MIN_RATIO = 3.0
#: Days behind the usual daily demand (at least ``MIN_DAILY_DAYS``), and how far above
#: its mean a day must be.
DAILY_DAYS = 84
MIN_DAILY_DAYS = 28
DAILY_MIN_RATIO = 3.0
#: Large adjustment: at least this many units and this share of the stock before it.
ADJUSTMENT_MIN_UNITS = 5
ADJUSTMENT_MIN_SHARE = 0.20
#: Frequent adjustments: this many on one product within this many minutes.
FREQUENT_COUNT = 3
ENTRY_GRACE_MINUTES = 15  # last entries of the day, typed just after closing
FREQUENT_WINDOW_MINUTES = 24 * 60

DEMAND_REASONS = ("SALE", "INTERNAL_USE")
WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOVEMENT_NOUNS = {"IN": "Entrée", "OUT": "Sortie", "ADJUSTMENT": "Ajustement"}


@dataclass
class Labels:
    """Names used in the explanations."""

    products: dict[int, str] = field(default_factory=dict)
    users: dict[int, str] = field(default_factory=dict)

    def product(self, product_id: int) -> str:
        return self.products.get(product_id, f"produit n° {product_id}")

    def user(self, user_id: int | None) -> str:
        if user_id is None:
            return "un utilisateur"
        return self.users.get(user_id, f"utilisateur n° {user_id}")


def units(count: int) -> str:
    return f"{fr.number(count)}{fr.NBSP}unité{'' if abs(count) < 2 else 's'}"


def robust_z(value: float, median: float, mad: float) -> float:
    return MAD_SCALE * (value - median) / max(mad, MIN_MAD)


def median_mad(values: list[float]) -> tuple[float, float]:
    median = statistics.median(values)
    return median, statistics.median(abs(value - median) for value in values)


def _times(value: float, usual: float) -> str:
    return fr.number(value / usual, 1) if usual > 0 else "plus de 100"


def is_demand(movement: Movement) -> bool:
    return movement.movement_type == "OUT" and movement.reason in DEMAND_REASONS


def clusters(times: list[datetime], count: int, window: timedelta) -> list[tuple[int, int]]:
    """Maximal index ranges [first, last] in which some ``window`` holds at least
    ``count`` events (``times`` sorted); overlapping ranges are merged."""
    ranges: list[tuple[int, int]] = []
    start = 0
    for end in range(len(times)):
        while times[end] - times[start] > window:
            start += 1
        if end - start + 1 >= count:
            if ranges and start <= ranges[-1][1]:
                ranges[-1] = (ranges[-1][0], end)
            else:
                ranges.append((start, end))
    return ranges


def group_by[K: Hashable](
    items: Iterable[Movement], key: Callable[[Movement], K]
) -> dict[K, list[Movement]]:
    groups: dict[K, list[Movement]] = defaultdict(list)
    for item in items:
        groups[key(item)].append(item)
    return groups


class RuleDetector(AnomalyDetector):
    """A rule: ``learn`` reads the history records, ``findings`` judges the batch."""

    source = "rule"

    def __init__(self, settings: Settings, labels: Labels | None = None) -> None:
        self.settings = settings
        self.labels = labels or Labels()

    def learn(self, history: list[Movement]) -> None:
        """Learn from the history (nothing for most rules)."""

    def findings(self, batch: list[Movement], context: list[Movement]) -> list[Finding]:
        raise NotImplementedError

    def fit(self, history: pd.DataFrame) -> RuleDetector:
        self.learn(records(history))
        return self

    def detect(self, batch: pd.DataFrame, context: pd.DataFrame) -> Detection:
        return self.detect_records(records(batch), records(context))

    def detect_records(self, batch: list[Movement], context: list[Movement]) -> Detection:
        found = self.findings(batch, context) if batch else []
        scores = {movement.id: 0.0 for movement in batch}
        for finding in found:
            for movement_id in finding.movement_ids:
                if movement_id in scores:
                    scores[movement_id] = max(scores[movement_id], finding.strength)
        series = pd.Series(list(scores.values()), index=pd.Index(list(scores)), dtype="float64")
        return Detection(scores=series, findings=found)


class UsualExits(RuleDetector):
    """Shared by ``LARGE_OUT`` and ``LOSS_SPIKE``: the median and MAD of each product's
    demand exits in the history."""

    reasons: tuple[str, ...] = ()

    def learn(self, history: list[Movement]) -> None:
        self.usual: dict[int, tuple[float, float]] = {}
        exits = group_by(filter(is_demand, history), lambda m: m.product_id)
        for product_id, rows in exits.items():
            if len(rows) >= MIN_EXITS:
                self.usual[product_id] = median_mad([float(row.quantity) for row in rows])

    def z_score(self, movement: Movement) -> float | None:
        """Robust z of an exit; ``None`` for a product without enough history."""
        usual = self.usual.get(movement.product_id)
        return None if usual is None else robust_z(float(movement.quantity), *usual)

    def findings(self, batch: list[Movement], context: list[Movement]) -> list[Finding]:
        threshold = self.settings.zscore_threshold
        out: list[Finding] = []
        for movement in batch:
            if movement.movement_type != "OUT" or movement.reason not in self.reasons:
                continue
            z = self.z_score(movement)
            if z is None or z <= threshold:
                continue
            median = self.usual[movement.product_id][0]
            if movement.quantity >= self.min_ratio * median:
                out.append(self.finding(movement, z, median))
        return out

    min_ratio: float = 0.0

    def finding(self, movement: Movement, z: float, median: float) -> Finding:
        raise NotImplementedError


class LargeOut(UsualExits):
    name = "LARGE_OUT"
    reasons = DEMAND_REASONS
    min_ratio = LARGE_OUT_MIN_RATIO

    def finding(self, movement: Movement, z: float, median: float) -> Finding:
        threshold = self.settings.zscore_threshold
        return Finding(
            kind=self.name,
            product_id=movement.product_id,
            movement_id=movement.id,
            related_ids=(),
            user_id=movement.user_id,
            occurred_at=movement.occurred_at,
            strength=strength(z, threshold),
            explanation=(
                f"Sortie de {units(movement.quantity)} le {fr.moment_at(movement.occurred_at)}, "
                f"soit {_times(movement.quantity, median)} fois la sortie habituelle de ce "
                f"produit ({units(round(median))})."
            ),
            factors=(
                Factor("rule", self.name, "Z-score robuste", round(z, 1), threshold),
                Factor(
                    "rule",
                    "qty_ratio",
                    "Quantité / sortie habituelle",
                    round(movement.quantity / median, 1) if median > 0 else None,
                ),
            ),
            window=f"movement:{movement.id}",
        )


class LossSpike(UsualExits):
    name = "LOSS_SPIKE"
    reasons = ("LOSS",)

    def finding(self, movement: Movement, z: float, median: float) -> Finding:
        threshold = self.settings.zscore_threshold
        comment = f", motif « {movement.comment} »" if movement.comment else ""
        return Finding(
            kind=self.name,
            product_id=movement.product_id,
            movement_id=movement.id,
            related_ids=(),
            user_id=movement.user_id,
            occurred_at=movement.occurred_at,
            strength=strength(z, threshold),
            explanation=(
                f"Perte de {units(movement.quantity)} le {fr.moment_at(movement.occurred_at)}"
                f"{comment}, soit {_times(movement.quantity, median)} fois la sortie habituelle "
                f"de ce produit ({units(round(median))})."
            ),
            factors=(
                Factor("rule", self.name, "Z-score robuste de la perte", round(z, 1), threshold),
            ),
            window=f"movement:{movement.id}",
        )


class Burst(RuleDetector):
    name = "BURST"

    def findings(self, batch: list[Movement], context: list[Movement]) -> list[Finding]:
        settings = self.settings
        window = timedelta(minutes=settings.burst_window_minutes)
        in_batch = {movement.id for movement in batch}
        wanted = {(movement.product_id, movement.user_id) for movement in batch}
        out: list[Finding] = []
        for key, rows in group_by(context, lambda m: (m.product_id, m.user_id)).items():
            if key not in wanted or len(rows) < settings.burst_count:
                continue
            rows.sort(key=lambda m: (m.occurred_at, m.id))
            for first, last in clusters(
                [m.occurred_at for m in rows], settings.burst_count, window
            ):
                members = rows[first : last + 1]
                if in_batch.intersection(m.id for m in members):
                    out.append(self._finding(members))
        return out

    def _finding(self, members: list[Movement]) -> Finding:
        first, last = members[0], members[-1]
        count = len(members)
        minutes = max(round((last.occurred_at - first.occurred_at).total_seconds() / 60), 1)
        noun = "sorties" if all(m.movement_type == "OUT" for m in members) else "mouvements"
        total = sum(abs(m.delta) for m in members)
        start, end = first.occurred_at, last.occurred_at
        return Finding(
            kind=self.name,
            product_id=first.product_id,
            movement_id=first.id,
            related_ids=tuple(m.id for m in members),
            user_id=first.user_id,
            occurred_at=end,
            strength=strength(count, self.settings.burst_count),
            explanation=(
                f"{fr.number(count)} {noun} de {self.labels.product(first.product_id)} par "
                f"{self.labels.user(first.user_id)} en {fr.number(minutes)}{fr.NBSP}min, le "
                f"{fr.day(start.date())} de {start:%H:%M} à {end:%H:%M} "
                f"({units(total)} au total)."
            ),
            factors=(
                Factor(
                    "rule",
                    self.name,
                    f"Mouvements en {self.settings.burst_window_minutes}{fr.NBSP}min",
                    count,
                    self.settings.burst_count,
                ),
            ),
            window=f"burst:{first.id}",
        )


class SuddenVariation(RuleDetector):
    name = "SUDDEN_VARIATION"

    def __init__(self, settings: Settings, labels: Labels | None = None) -> None:
        super().__init__(settings, labels)
        self.single = LargeOut(settings, labels)

    def learn(self, history: list[Movement]) -> None:
        self.single.learn(history)

    def _flagged_alone(self, movement: Movement) -> bool:
        z = self.single.z_score(movement)
        if z is None or z <= self.settings.zscore_threshold:
            return False
        return movement.quantity >= LARGE_OUT_MIN_RATIO * self.single.usual[movement.product_id][0]

    def findings(self, batch: list[Movement], context: list[Movement]) -> list[Finding]:
        threshold = self.settings.zscore_threshold
        days_of = group_by(batch, lambda m: m.product_id)
        exits = [
            m
            for m in context
            if is_demand(m) and m.product_id in days_of and not self._flagged_alone(m)
        ]
        out: list[Finding] = []
        for product_id, rows in group_by(exits, lambda m: m.product_id).items():
            by_day = group_by(rows, lambda m: m.occurred_at.date())
            totals = {day: sum(m.quantity for m in items) for day, items in by_day.items()}
            first_day = min(totals)
            for day in sorted({m.occurred_at.date() for m in days_of[product_id]}):
                if day not in totals:
                    continue
                since = max(first_day, day - timedelta(days=DAILY_DAYS))
                span = (day - since).days
                if span < MIN_DAILY_DAYS:
                    continue  # not enough history to know the usual day
                past = [float(totals.get(since + timedelta(days=i), 0)) for i in range(span)]
                median, mad = median_mad(past)
                mean = sum(past) / len(past)
                value = float(totals[day])
                z = robust_z(value, median, mad)
                record = max((total for other, total in totals.items() if other < day), default=0)
                if (
                    z > threshold
                    and mean > 0
                    and value >= DAILY_MIN_RATIO * mean
                    and value > record
                ):
                    items = sorted(by_day[day], key=lambda m: (m.occurred_at, m.id))
                    out.append(self._finding(product_id, day, items, value, mean, z, record))
        return out

    def _finding(
        self,
        product_id: int,
        day: date,
        items: list[Movement],
        value: float,
        mean: float,
        z: float,
        record: float,
    ) -> Finding:
        threshold = self.settings.zscore_threshold
        largest = max(items, key=lambda m: (m.quantity, -m.id))
        users = {m.user_id for m in items}
        count = len(items)
        return Finding(
            kind=self.name,
            product_id=product_id,
            movement_id=largest.id,
            related_ids=tuple(m.id for m in items),
            user_id=next(iter(users)) if len(users) == 1 else None,
            occurred_at=items[-1].occurred_at,
            strength=strength(z, threshold),
            explanation=(
                f"Sorties du {fr.day(day)} : {units(round(value))} en {fr.number(count)}"
                f"{fr.NBSP}mouvement{'' if count < 2 else 's'}, soit {fr.number(value / mean, 1)} "
                f"fois la demande journalière habituelle ({fr.number(mean, 1)}{fr.NBSP}unités "
                f"en moyenne) ; le jour le plus chargé des 12 mois précédents en comptait "
                f"{fr.number(record)}."
            ),
            factors=(
                Factor("rule", self.name, "Z-score robuste du jour", round(z, 1), threshold),
                Factor("rule", "day_ratio", "Sorties du jour / moyenne", round(value / mean, 1)),
                Factor("rule", "previous_record", "Jour le plus chargé avant", round(record)),
            ),
            window=f"day:{day.isoformat()}",
        )


class LargeAdjustment(RuleDetector):
    name = "LARGE_ADJUSTMENT"

    def findings(self, batch: list[Movement], context: list[Movement]) -> list[Finding]:
        out: list[Finding] = []
        for movement in batch:
            if movement.movement_type != "ADJUSTMENT":
                continue
            before = movement.quantity_before
            share = abs(movement.delta) / before if before > 0 else 1.0
            if abs(movement.delta) < ADJUSTMENT_MIN_UNITS or share < ADJUSTMENT_MIN_SHARE:
                continue
            comment = f" ; motif « {movement.comment} »" if movement.comment else ""
            out.append(
                Finding(
                    kind=self.name,
                    product_id=movement.product_id,
                    movement_id=movement.id,
                    related_ids=(),
                    user_id=movement.user_id,
                    occurred_at=movement.occurred_at,
                    strength=strength(share, ADJUSTMENT_MIN_SHARE),
                    explanation=(
                        f"Ajustement de {fr.signed(movement.delta)}{fr.NBSP}unités le "
                        f"{fr.moment_at(movement.occurred_at)}, soit {fr.percent(share, 0)} du "
                        f"stock ({units(before)} avant){comment}."
                    ),
                    factors=(
                        Factor(
                            "rule",
                            self.name,
                            "Part du stock ajustée",
                            round(share, 3),
                            ADJUSTMENT_MIN_SHARE,
                        ),
                    ),
                    window=f"movement:{movement.id}",
                )
            )
        return out


class FrequentAdjustments(RuleDetector):
    name = "FREQUENT_ADJUSTMENTS"

    def findings(self, batch: list[Movement], context: list[Movement]) -> list[Finding]:
        in_batch = {m.id for m in batch if m.movement_type == "ADJUSTMENT"}
        if not in_batch:
            return []
        window = timedelta(minutes=FREQUENT_WINDOW_MINUTES)
        adjustments = (m for m in context if m.movement_type == "ADJUSTMENT")
        out: list[Finding] = []
        for rows in group_by(adjustments, lambda m: m.product_id).values():
            rows.sort(key=lambda m: (m.occurred_at, m.id))
            for first, last in clusters([m.occurred_at for m in rows], FREQUENT_COUNT, window):
                members = rows[first : last + 1]
                if in_batch.intersection(m.id for m in members):
                    out.append(self._finding(members))
        return out

    def _finding(self, members: list[Movement]) -> Finding:
        first, last = members[0], members[-1]
        count = len(members)
        hours = (last.occurred_at - first.occurred_at).total_seconds() / 3600
        span = (
            f"en {fr.number(max(round(hours * 60), 1))}{fr.NBSP}min"
            if hours < 1
            else f"en {fr.number(hours, 0)}{fr.NBSP}h"
        )
        users = {m.user_id for m in members}
        user_id = next(iter(users)) if len(users) == 1 else None
        by = f" par {self.labels.user(user_id)}" if user_id is not None else ""
        net = sum(m.delta for m in members)
        return Finding(
            kind=self.name,
            product_id=first.product_id,
            movement_id=first.id,
            related_ids=tuple(m.id for m in members),
            user_id=user_id,
            occurred_at=last.occurred_at,
            strength=strength(count, FREQUENT_COUNT),
            explanation=(
                f"{fr.number(count)} ajustements de {self.labels.product(first.product_id)} "
                f"{span}{by}, à partir du {fr.moment_at(first.occurred_at)} (solde "
                f"{fr.signed(net)}{fr.NBSP}unités)."
            ),
            factors=(Factor("rule", self.name, "Ajustements en 24 h", count, FREQUENT_COUNT),),
            window=f"adjustments:{first.id}",
        )


class OffHours(RuleDetector):
    """A movement dated, or entered, outside the working days and hours of the settings.

    ``occurred_at`` is typed by the user (up to 7 days back), so it alone could hide a
    night-time entry: the server's entry time is checked as well, with
    ``ENTRY_GRACE_MINUTES`` after closing for the day's last entries.
    """

    name = "OFF_HOURS"

    def _outside(self, moment: datetime, grace: timedelta) -> tuple[float, str, str] | None:
        """(strength, « when » text, factor value) when ``moment`` is outside working time."""
        settings = self.settings
        start, end = settings.working_hours_start, settings.working_hours_end
        clock, day = moment.time(), moment.date()
        if moment.isoweekday() not in settings.working_days:
            weekday = WEEKDAYS[moment.weekday()]
            return 1.0, f"le {weekday} {fr.day(day)}, un jour non ouvré", weekday
        closing = datetime.combine(day, end) + grace
        if clock >= start and datetime.combine(day, clock) < closing:
            return None
        edge = datetime.combine(day, start) if clock < start else closing
        gap = abs((datetime.combine(day, clock) - edge).total_seconds())
        return (
            min(1.0, 0.6 + 0.2 * gap / 3600),
            f"le {fr.day(day)} à {clock:%H:%M}, hors des heures ouvrées "
            f"(de {start:%H:%M} à {end:%H:%M})",
            f"{clock:%H:%M}",
        )

    def findings(self, batch: list[Movement], context: list[Movement]) -> list[Finding]:
        grace = timedelta(minutes=ENTRY_GRACE_MINUTES)
        out: list[Finding] = []
        for movement in batch:
            noun = MOVEMENT_NOUNS.get(movement.movement_type, "Mouvement")
            amount = units(abs(movement.delta))
            dated = self._outside(movement.occurred_at, timedelta(0))
            entered = (
                None
                if dated is not None or movement.entered_at is None
                else self._outside(movement.entered_at, grace)
            )
            if dated is not None:
                value, when, shown = dated
                label = "Jour non ouvré" if "non ouvré" in when else "Hors heures ouvrées"
                explanation = f"{noun} de {amount} {when}."
            elif entered is not None:
                value, when, shown = entered
                label = "Saisi hors heures ouvrées"
                e = "" if movement.movement_type == "ADJUSTMENT" else "e"
                explanation = (
                    f"{noun} de {amount} daté{e} du {fr.moment_at(movement.occurred_at)}, mais "
                    f"saisi{e} {when}."
                )
            else:
                continue
            out.append(
                Finding(
                    kind=self.name,
                    product_id=movement.product_id,
                    movement_id=movement.id,
                    related_ids=(),
                    user_id=movement.user_id,
                    occurred_at=movement.occurred_at,
                    strength=value,
                    explanation=explanation,
                    factors=(Factor("rule", self.name, label, shown),),
                    window=f"movement:{movement.id}",
                )
            )
        return out


def inconsistency_findings(rows: list[dict[str, Any]], now: datetime) -> list[Finding]:
    """``STOCK_INCONSISTENCY`` for each product whose stored quantity (``quantity``)
    differs from the sum of its movements (``recomputed``) - always a clear finding."""
    out: list[Finding] = []
    for row in rows:
        stored, recomputed = int(row["quantity"]), int(row["recomputed"])
        gap = stored - recomputed
        out.append(
            Finding(
                kind="STOCK_INCONSISTENCY",
                product_id=int(row["pk"]),
                movement_id=None,
                related_ids=(),
                user_id=None,
                occurred_at=now,
                strength=1.0,
                explanation=(
                    f"Le stock enregistré ({units(stored)}) ne correspond pas à la somme des "
                    f"mouvements ({units(recomputed)}) : écart de "
                    f"{fr.signed(gap)}{fr.NBSP}unités."
                ),
                factors=(
                    Factor("rule", "STOCK_INCONSISTENCY", "Écart stock / mouvements", gap, 0),
                ),
                window=f"stock:{stored}:{recomputed}",
            )
        )
    return out


def detectors(settings: Settings, labels: Labels | None = None) -> list[RuleDetector]:
    """Every rule detector, in the order a movement's main kind is chosen on a tie."""
    return [
        LargeOut(settings, labels),
        LossSpike(settings, labels),
        LargeAdjustment(settings, labels),
        OffHours(settings, labels),
        Burst(settings, labels),
        FrequentAdjustments(settings, labels),
        SuddenVariation(settings, labels),
    ]
