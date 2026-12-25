"""Anomaly detectors on hand-made movements (no database): each rule on crafted data,
the ML detectors flag an obvious outlier, and the ensemble's levels and fingerprints."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from itertools import count
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from apps.analytics.services import evaluation
from apps.analytics.services.anomalies import ensemble, ml, rules
from apps.analytics.services.anomalies.base import Detection, Settings, strength
from apps.analytics.services.data import MOVEMENT_COLUMNS

TZ = ZoneInfo("Africa/Nouakchott")
SETTINGS = Settings()
IDS = count(1)
#: A Monday.
START = date(2026, 3, 2)


def at(day: date, hour: int = 10, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), TZ)


def move(
    when: datetime,
    *,
    product: int = 1,
    user: int = 1,
    kind: str = "OUT",
    reason: str = "SALE",
    quantity: int = 3,
    after: int = 100,
    comment: str = "",
) -> dict[str, Any]:
    delta = quantity if kind == "IN" else -quantity if kind == "OUT" else quantity
    return {
        "id": next(IDS),
        "product_id": product,
        "user_id": user,
        "movement_type": kind,
        "reason": reason if kind == "OUT" else "",
        "quantity": quantity,
        "delta": delta,
        "quantity_after": after,
        "comment": comment,
        "occurred_at": when,
        "created_at": when,
    }


def frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=MOVEMENT_COLUMNS)


def working_days(days: int) -> list[date]:
    out, day = [], START
    while len(out) < days:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return out


def usual_sales(days: int = 60, per_day: int = 2, quantity: int = 3) -> list[dict[str, Any]]:
    """Two sales of 3 units each working day, at 09:00 and 15:00, by two users."""
    return [
        move(at(day, 9 + 6 * index), user=1 + index, quantity=quantity)
        for day in working_days(days)
        for index in range(per_day)
    ]


def score_of(result: Detection, row: dict[str, Any]) -> float:
    return float(result.scores.to_dict()[row["id"]])


def run(detector: rules.RuleDetector, history: list[dict], batch: list[dict]) -> Detection:
    detector.fit(frame(history))
    return detector.detect(frame(batch), frame(history + batch))


# ─── Helpers ──────────────────────────────────────────────────────────


def test_strength_is_06_at_the_threshold_and_1_at_twice() -> None:
    assert strength(3.5, 3.5) == pytest.approx(0.6)
    assert strength(7.0, 3.5) == 1.0
    assert strength(100, 3.5) == 1.0


def test_clusters_merge_overlapping_windows() -> None:
    base = at(START)
    times = [base + timedelta(minutes=m) for m in (0, 10, 20, 30, 40, 200, 500)]
    assert rules.clusters(times, 5, timedelta(minutes=60)) == [(0, 4)]
    assert rules.clusters(times, 3, timedelta(minutes=25)) == [(0, 4)]
    assert rules.clusters(times, 8, timedelta(minutes=60)) == []


# ─── Rules ────────────────────────────────────────────────────────────


def test_a_very_large_exit_is_flagged_with_its_robust_z_score() -> None:
    history = usual_sales()
    day = START + timedelta(days=100)
    large = move(at(day), quantity=40)
    small = move(at(day, 11), quantity=7)  # z above 3.5, but not 3 times the usual 3
    result = run(rules.LargeOut(SETTINGS), history, [large, small])
    assert [f.movement_id for f in result.findings] == [large["id"]]
    finding = result.findings[0]
    assert finding.kind == "LARGE_OUT"
    assert finding.strength == 1.0
    assert finding.factors[0].value == pytest.approx(0.6745 * 37, abs=0.1)
    assert "13,3 fois la sortie habituelle" in finding.explanation
    assert score_of(result, small) == 0


def test_a_product_without_enough_history_is_not_judged() -> None:
    history = usual_sales(days=4)  # 8 exits < 10
    batch = [move(at(START + timedelta(days=30)), quantity=500)]
    assert run(rules.LargeOut(SETTINGS), history, batch).findings == []


def test_a_loss_spike_is_measured_against_the_usual_exits() -> None:
    history = usual_sales()
    loss = move(at(START + timedelta(days=100)), reason="LOSS", quantity=30, comment="Casse.")
    ordinary = move(at(START + timedelta(days=100), 12), reason="LOSS", quantity=2)
    result = run(rules.LossSpike(SETTINGS), history, [loss, ordinary])
    assert [f.movement_id for f in result.findings] == [loss["id"]]
    assert "motif « Casse. »" in result.findings[0].explanation


def test_a_burst_needs_five_movements_by_one_user_within_the_hour() -> None:
    day = START + timedelta(days=100)
    burst = [move(at(day, 10, 7 * i), user=3, quantity=1) for i in range(6)]
    spread = [move(at(day, 10 + 2 * i), user=4, quantity=1) for i in range(5)]
    others = [move(at(day, 14, 5 * i), user=5 + i, quantity=1) for i in range(5)]
    result = run(rules.Burst(SETTINGS), usual_sales(), burst + spread + others)
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.related_ids == tuple(m["id"] for m in burst)
    assert finding.user_id == 3
    assert finding.window == f"burst:{burst[0]['id']}"
    assert "6 sorties" in finding.explanation
    assert "35\u00a0min" in finding.explanation


def test_a_burst_across_the_batch_boundary_keeps_its_first_movement() -> None:
    day = START + timedelta(days=100)
    before = [move(at(day, 10, i * 5), user=3) for i in range(3)]
    after = [move(at(day, 10, 15 + i * 5), user=3) for i in range(3)]
    result = run(rules.Burst(SETTINGS), usual_sales() + before, after)
    assert result.findings[0].window == f"burst:{before[0]['id']}"


def test_a_sudden_day_is_far_above_the_usual_day_and_its_record() -> None:
    history = usual_sales(days=60)
    day = START + timedelta(days=100)
    surge = [move(at(day, 9 + i), user=1, quantity=6) for i in range(5)]  # 30 units
    result = run(rules.SuddenVariation(SETTINGS), history, surge)
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.kind == "SUDDEN_VARIATION"
    assert set(finding.related_ids) == {m["id"] for m in surge}
    assert finding.window == f"day:{day.isoformat()}"
    assert "le jour le plus chargé des 12 mois précédents en comptait 6" in finding.explanation


def test_a_day_the_product_already_saw_is_not_sudden() -> None:
    history = usual_sales(days=60)
    peak_day = START + timedelta(days=50)
    history += [move(at(peak_day, 11 + i), quantity=6) for i in range(5)]  # a 36-unit day
    day = START + timedelta(days=100)
    batch = [move(at(day, 9 + i), quantity=6) for i in range(5)]  # 30 units
    assert run(rules.SuddenVariation(SETTINGS), history, batch).findings == []


def test_exits_flagged_alone_are_left_out_of_the_day() -> None:
    history = usual_sales(days=60)
    batch = [move(at(START + timedelta(days=100)), quantity=40)]  # a LARGE_OUT, not a day
    assert run(rules.SuddenVariation(SETTINGS), history, batch).findings == []


def test_a_large_adjustment_is_five_units_and_a_fifth_of_the_stock() -> None:
    day = START + timedelta(days=100)
    large = move(at(day), kind="ADJUSTMENT", quantity=-40, after=60, comment="Correction.")
    tiny = move(at(day, 11), kind="ADJUSTMENT", quantity=-4, after=6, comment="Comptage.")
    share = move(at(day, 12), kind="ADJUSTMENT", quantity=-10, after=990, comment="Comptage.")
    result = run(rules.LargeAdjustment(SETTINGS), [], [large, tiny, share])
    assert [f.movement_id for f in result.findings] == [large["id"]]
    assert "40\u00a0% du stock (100\u00a0unités avant)" in result.findings[0].explanation


def test_frequent_adjustments_are_three_within_a_day() -> None:
    day = START + timedelta(days=100)
    series = [
        move(at(day, 9 + i), kind="ADJUSTMENT", quantity=-1, user=2, comment="Correction.")
        for i in range(3)
    ]
    apart = move(at(day + timedelta(days=5)), kind="ADJUSTMENT", quantity=-1, comment="x")
    result = run(rules.FrequentAdjustments(SETTINGS), [], [*series, apart])
    assert len(result.findings) == 1
    assert result.findings[0].related_ids == tuple(m["id"] for m in series)
    assert "solde \u22123\u00a0unités" in result.findings[0].explanation


def test_movements_outside_the_working_days_and_hours() -> None:
    saturday = START + timedelta(days=5)
    night = move(at(START, 22, 30))
    weekend = move(at(saturday, 11))
    edge = move(at(START, 18, 0))  # the end of the working hours is excluded
    normal = move(at(START, 10))
    result = run(rules.OffHours(SETTINGS), [], [night, weekend, edge, normal])
    flagged = {f.movement_id: f for f in result.findings}
    assert set(flagged) == {night["id"], weekend["id"], edge["id"]}
    assert flagged[weekend["id"]].strength == 1.0
    assert flagged[night["id"]].strength == 1.0  # 4 h 30 after the end
    assert flagged[edge["id"]].strength == pytest.approx(0.6)
    assert "le samedi 07/03/2026, un jour non ouvré" in flagged[weekend["id"]].explanation
    assert "hors des heures ouvrées (de 08:00 à 18:00)" in flagged[night["id"]].explanation


def test_a_movement_typed_at_night_is_flagged_whatever_date_it_was_given() -> None:
    backdated = move(at(START, 10))  # dated in the morning...
    backdated["created_at"] = at(START, 23, 5)  # ...but typed at night
    closing = move(at(START, 17, 50))
    closing["created_at"] = at(START, 18, 10)  # the day's last entries: within the grace
    result = run(rules.OffHours(SETTINGS), [], [backdated, closing])
    assert [f.movement_id for f in result.findings] == [backdated["id"]]
    finding = result.findings[0]
    assert finding.explanation == (
        "Sortie de 3\u00a0unités datée du 02/03/2026 à 10:00, mais saisie le 02/03/2026 à 23:05, "
        "hors des heures ouvrées (de 08:00 à 18:00)."
    )
    assert finding.factors[0].label == "Saisi hors heures ouvrées"


def test_the_working_days_come_from_the_settings() -> None:
    saturday = START + timedelta(days=5)
    six_days = Settings(working_days=(1, 2, 3, 4, 5, 6))
    result = run(rules.OffHours(six_days), [], [move(at(saturday, 11))])
    assert result.findings == []


def test_a_stock_that_differs_from_its_movements() -> None:
    now = at(START)
    findings = rules.inconsistency_findings(
        [{"pk": 7, "reference": "X", "quantity": 120, "recomputed": 115}], now
    )
    assert findings[0].kind == "STOCK_INCONSISTENCY"
    assert findings[0].strength == 1.0
    assert findings[0].window == "stock:120:115"
    assert "écart de +5\u00a0unités" in findings[0].explanation


# ─── ML ───────────────────────────────────────────────────────────────


def ml_history() -> list[dict[str, Any]]:
    rng = np.random.default_rng(1)
    rows = []
    for day in working_days(120):
        for _ in range(4):
            hour = int(rng.integers(8, 17))
            rows.append(
                move(
                    at(day, hour, int(rng.integers(0, 59))),
                    product=int(rng.integers(1, 4)),
                    user=int(rng.integers(1, 4)),
                    quantity=int(rng.integers(2, 6)),
                )
            )
    return rows


@pytest.mark.parametrize(
    "detector", [ml.IsolationForestDetector, ml.LocalOutlierFactorDetector], ids=["if", "lof"]
)
def test_the_ml_detectors_flag_an_obvious_outlier(detector: type[ml.MlDetector]) -> None:
    history = ml_history()
    day = working_days(121)[-1]  # the working day after the history
    outlier = move(at(day, 3, 10), product=1, user=9, quantity=400)
    usual = move(at(day, 10, 0), product=2, user=2, quantity=3)
    model = detector(SETTINGS).fit(frame(history))
    result = model.detect(frame([outlier, usual]), frame([*history, outlier, usual]))
    assert score_of(result, outlier) > 0.9
    assert score_of(result, usual) < 0.5
    names = {factor.name for factor in result.top_features[outlier["id"]]}
    assert "qty_ratio" in names
    assert usual["id"] not in result.top_features


def test_the_ml_detectors_abstain_without_enough_history() -> None:
    history = ml_history()[:50]
    batch = [move(at(START + timedelta(days=200)))]
    result = (
        ml.IsolationForestDetector(SETTINGS)
        .fit(frame(history))
        .detect(frame(batch), frame(history + batch))
    )
    assert result.scores.isna().all()


def test_cleared_movements_are_left_out_of_training() -> None:
    history = ml_history()
    excluded = {row["id"] for row in history[: len(history) - ml.MIN_TRAIN + 1]}
    model = ml.IsolationForestDetector(SETTINGS, excluded).fit(frame(history))
    assert not model.ready  # what remains is below the minimum


def test_normalize_maps_median_cut_and_maximum() -> None:
    train = np.linspace(0, 1, 101)
    scores = ml.normalize(np.array([0.5, 0.98, 1.0, 2.0, 0.0]), train, 0.02)
    assert scores.tolist() == pytest.approx([0.0, 0.5, 1.0, 1.0, 0.0])


# ─── Ensemble ─────────────────────────────────────────────────────────


def detection(scores: dict[int, float], findings: list[Any] | None = None) -> Detection:
    series = pd.Series(list(scores.values()), index=pd.Index(list(scores)), dtype="float64")
    return Detection(scores=series, findings=findings or [])


def test_ensemble_levels_combine_rules_and_ml() -> None:
    day = START + timedelta(days=98)  # a Monday: day + 5 is a Saturday
    batch = frame(
        [
            move(at(day, 22, 30)),  # off hours, unusual for the ML too
            move(at(day + timedelta(days=5), 11)),  # Saturday, usual for the ML
            move(at(day, 10)),  # usual
            move(at(day, 11)),  # ML only
        ]
    )
    ids = batch["id"].tolist()
    off = rules.OffHours(SETTINGS).detect(batch, batch)
    iforest = detection({ids[0]: 1.0, ids[1]: 0.0, ids[2]: 0.1, ids[3]: 1.0})
    lof = detection({ids[0]: 1.0, ids[1]: 0.0, ids[2]: 0.0, ids[3]: 1.0})
    combined = ensemble.combine(batch, [off], iforest, lof, SETTINGS)
    by_movement = {c.movement_id: c for c in combined.candidates}
    assert by_movement[ids[0]].score == 1.0
    assert by_movement[ids[0]].risk_level == "HIGH"
    assert by_movement[ids[1]].score == 0.5  # rule 1.0 × 0.5, ML 0
    assert by_movement[ids[1]].risk_level == "MEDIUM"
    assert ids[2] not in by_movement
    assert by_movement[ids[3]].kind == "ML_OUTLIER"
    assert by_movement[ids[3]].score == 0.5
    assert combined.scores.loc[ids[3], "ml"] == 1.0
    assert combined.scores.loc[ids[2], "rules"] == 0.0


def test_without_ml_the_rule_strength_is_the_score() -> None:
    batch = frame([move(at(START, 22, 30))])
    off = rules.OffHours(SETTINGS).detect(batch, batch)
    empty = detection({int(batch["id"].iloc[0]): float("nan")})
    combined = ensemble.combine(batch, [off], empty, empty, SETTINGS)
    assert combined.candidates[0].score == 1.0
    assert combined.candidates[0].risk_level == "HIGH"


def test_a_movement_firing_several_rules_is_one_anomaly() -> None:
    history = usual_sales()
    day = START + timedelta(days=100)
    batch = [move(at(day, 22, 30), quantity=40)]
    rows, context = frame(batch), frame(history + batch)
    detected = []
    for detector in (rules.LargeOut(SETTINGS), rules.OffHours(SETTINGS)):
        detector.fit(frame(history))
        detected.append(detector.detect(rows, context))
    empty = detection({batch[0]["id"]: float("nan")})
    combined = ensemble.combine(rows, detected, empty, empty, SETTINGS)
    assert len(combined.candidates) == 1
    candidate = combined.candidates[0]
    assert candidate.kind == "LARGE_OUT"  # same strength: the first rule names it
    assert {f["name"] for f in candidate.factors} >= {"LARGE_OUT", "OFF_HOURS"}
    assert "hors des heures ouvrées" in candidate.explanation


def test_fingerprints_are_stable_and_distinct() -> None:
    first = ensemble.fingerprint("BURST", 1, "burst:10")
    assert first == ensemble.fingerprint("BURST", 1, "burst:10")
    assert first != ensemble.fingerprint("BURST", 2, "burst:10")
    assert len(first) == 64


def test_risk_levels_follow_the_thresholds() -> None:
    assert ensemble.risk_level(0.7, SETTINGS) == "HIGH"
    assert ensemble.risk_level(0.69, SETTINGS) == "MEDIUM"
    assert ensemble.risk_level(0.4, SETTINGS) == "MEDIUM"
    assert ensemble.risk_level(0.39, SETTINGS) == "LOW"


def test_a_long_curve_is_thinned_and_keeps_its_ends() -> None:
    precision = np.linspace(0.1, 1.0, 5000)
    recall = np.linspace(1.0, 0.0, 5000)
    curve = evaluation.thin_curve(precision, recall, points=50)
    assert len(curve["precision"]) == 50
    assert curve["precision"][0] == 0.1
    assert curve["precision"][-1] == 1.0
    assert curve["recall"][-1] == 0.0
    short = evaluation.thin_curve(precision[:3], recall[:3])
    assert len(short["recall"]) == 3
