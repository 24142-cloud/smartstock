"""Ensemble: rules and ML detectors → one score, a risk level and the anomalies to store.

Score of a movement = w_rules × (strength of the rules it fired, 0-1) + w_iforest ×
IsolationForest score + w_lof × LOF score (weights in ``SystemSettings``, summing to 1);
without enough history for the ML detectors, the rule strength alone. A group finding
(burst, day of exits, series of adjustments) takes the highest ML scores of its movements.
Risk: HIGH from ``high_threshold`` (0.70), MEDIUM from ``medium_threshold`` (0.40), else LOW.

What is stored: every rule finding (one anomaly per movement — its strongest rule names
it, the other rules join its factors — plus one per group), and the movements no rule
flagged, alone or in a group, whose ML-driven score still reaches the medium threshold
(``ML_OUTLIER``).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from apps.analytics.services.anomalies.base import Detection, Factor, Finding, Settings
from apps.core import formatting as fr

MOVEMENT_KINDS = ("LARGE_OUT", "LOSS_SPIKE", "LARGE_ADJUSTMENT", "OFF_HOURS")


@dataclass(frozen=True)
class Candidate:
    """An anomaly ready to be stored."""

    kind: str
    product_id: int
    movement_id: int | None
    related_ids: tuple[int, ...]
    user_id: int | None
    occurred_at: datetime
    score: float
    risk_level: str
    explanation: str
    factors: list[dict[str, Any]]
    fingerprint: str


def fingerprint(kind: str, product_id: int, window: str) -> str:
    """``sha256(kind, product, movement or window)``: the same anomaly is never stored twice."""
    return hashlib.sha256(f"{kind}|{product_id}|{window}".encode()).hexdigest()


def risk_level(score: float, settings: Settings) -> str:
    if score >= settings.high_threshold:
        return "HIGH"
    if score >= settings.medium_threshold:
        return "MEDIUM"
    return "LOW"


def _ml_phrase(factor: Factor) -> str:
    match factor.name:
        case "qty_ratio":
            return f"quantité {fr.number(float(factor.value), 1)} fois la médiane du produit"
        case "hour":
            return f"saisi à {factor.value}"
        case "weekday":
            return f"un {factor.value}"
        case "minutes_since_previous":
            return f"{fr.number(int(factor.value))}{fr.NBSP}min après le mouvement précédent"
        case "user_share":
            return f"utilisateur qui saisit {factor.value} des mouvements de ce produit"
        case "user_deviation":
            return "quantité inhabituelle pour cet utilisateur"
        case _:
            return f"type de mouvement rare ({str(factor.value).lower()})"


def ml_explanation(factors: list[Factor]) -> str:
    """« Mouvement inhabituel selon les modèles d'apprentissage : quantité 6,0 fois la
    médiane du produit, saisi à 22:14. »"""
    if not factors:
        return "Mouvement inhabituel selon les modèles d'apprentissage."
    return (
        "Mouvement inhabituel selon les modèles d'apprentissage : "
        + ", ".join(_ml_phrase(factor) for factor in factors)
        + "."
    )


@dataclass
class Combined:
    candidates: list[Candidate]
    #: One row per movement of the batch: ``rules``, ``iforest``, ``lof``, ``ml`` and
    #: ``ensemble`` scores (0-1; ML columns NaN when the detectors abstained).
    scores: pd.DataFrame


def combine(
    batch: pd.DataFrame,
    rules: list[Detection],
    iforest: Detection,
    lof: Detection,
    settings: Settings,
) -> Combined:
    ids = pd.Index(batch["id"].astype("int64"))
    rule_score = pd.concat(
        [pd.Series(0.0, index=ids)]
        + [detection.scores.reindex(ids).fillna(0.0) for detection in rules],
        axis=1,
    ).max(axis=1)
    s_if = iforest.scores.reindex(ids)
    s_lof = lof.scores.reindex(ids)
    w_r, w_if, w_lof = settings.weight_rules, settings.weight_iforest, settings.weight_lof
    has_ml = s_if.notna() & s_lof.notna()
    ml = ((w_if * s_if + w_lof * s_lof) / max(w_if + w_lof, 1e-9)).where(has_ml)
    movement_score = (w_r * rule_score + w_if * s_if.fillna(0) + w_lof * s_lof.fillna(0)).where(
        has_ml, rule_score
    )
    top = {**lof.top_features, **iforest.top_features}

    def ml_part(movement_ids: tuple[int, ...]) -> tuple[float, float, list[Factor]]:
        known = [m for m in movement_ids if m in ids and bool(has_ml.loc[m])]
        if not known:
            return np.nan, np.nan, []
        best = max(known, key=lambda m: float(ml.loc[m]))
        return (
            float(s_if.loc[known].max()),
            float(s_lof.loc[known].max()),
            top.get(best, []),
        )

    def blend(rule: float, movement_ids: tuple[int, ...]) -> tuple[float, list[Factor]]:
        best_if, best_lof, features = ml_part(movement_ids)
        if np.isnan(best_if):
            return rule, []
        return w_r * rule + w_if * best_if + w_lof * best_lof, features

    findings = [finding for detection in rules for finding in detection.findings]
    by_movement: dict[int, list[Finding]] = {}
    groups: list[Finding] = []
    for finding in findings:
        if finding.kind in MOVEMENT_KINDS and finding.movement_id is not None:
            by_movement.setdefault(finding.movement_id, []).append(finding)
        else:
            groups.append(finding)

    candidates: list[Candidate] = []
    group_score: dict[int, float] = {}
    for movement_id, found in by_movement.items():
        order = {kind: rank for rank, kind in enumerate(MOVEMENT_KINDS)}
        found.sort(key=lambda f: (-f.strength, order[f.kind]))
        main = found[0]
        score, features = blend(main.strength, (movement_id,))
        explanation = " ".join(f.explanation for f in found)
        factors = [factor.as_dict() for f in found for factor in f.factors]
        factors += [factor.as_dict() for factor in features]
        candidates.append(candidate(main, score, explanation, factors, settings))
    for finding in groups:
        score, features = blend(finding.strength, finding.movement_ids)
        factors = [factor.as_dict() for factor in finding.factors]
        factors += [factor.as_dict() for factor in features]
        candidates.append(candidate(finding, score, finding.explanation, factors, settings))
        for movement_id in finding.movement_ids:
            group_score[movement_id] = max(group_score.get(movement_id, 0.0), score)

    rows = batch.set_index("id")
    for movement_id in ids:
        # A movement a rule already reported (alone or in a group) is not reported again:
        # its ML scores are part of that anomaly's score.
        if movement_id in by_movement or movement_id in group_score:
            continue
        if not bool(has_ml.loc[movement_id]):
            continue
        score = float(movement_score.loc[movement_id])
        if score < settings.medium_threshold:
            continue
        row = rows.loc[movement_id]
        features = top.get(int(movement_id), [])
        candidates.append(
            Candidate(
                kind="ML_OUTLIER",
                product_id=int(row["product_id"]),
                movement_id=int(movement_id),
                related_ids=(),
                user_id=int(row["user_id"]),
                occurred_at=row["occurred_at"],
                score=round(score, 4),
                risk_level=risk_level(score, settings),
                explanation=ml_explanation(features),
                factors=[factor.as_dict() for factor in features],
                fingerprint=fingerprint(
                    "ML_OUTLIER", int(row["product_id"]), f"movement:{movement_id}"
                ),
            )
        )

    ensemble = movement_score.copy()
    for movement_id, score in group_score.items():
        if movement_id in ensemble.index:
            ensemble.loc[movement_id] = max(float(ensemble.loc[movement_id]), score)
    scores = pd.DataFrame(
        {"rules": rule_score, "iforest": s_if, "lof": s_lof, "ml": ml, "ensemble": ensemble},
        index=ids,
    )
    return Combined(candidates=candidates, scores=scores)


def candidate(
    finding: Finding,
    score: float,
    explanation: str,
    factors: list[dict[str, Any]],
    settings: Settings,
) -> Candidate:
    score = float(min(max(score, 0.0), 1.0))
    return Candidate(
        kind=finding.kind,
        product_id=finding.product_id,
        movement_id=finding.movement_id,
        related_ids=finding.related_ids,
        user_id=finding.user_id,
        occurred_at=finding.occurred_at,
        score=round(score, 4),
        risk_level=risk_level(score, settings),
        explanation=explanation,
        factors=factors,
        fingerprint=fingerprint(finding.kind, finding.product_id, finding.window),
    )
