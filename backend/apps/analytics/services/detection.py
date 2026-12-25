"""The anomaly-detection step of an analytics run, one month of movements per task.

Each run scores the movements **entered** since the previous successful detection (its
``scored_until``), or the whole history after a 30-day warm-up the first time; the
entry time is used, not the time the movement happened, so a movement backdated by a
few days is still scored once. The movements are cut into calendar months: a task
scores one month with detectors fitted on the 12 months entered before it (what a
nightly run would have known then), writes the new anomalies and the progress, and
returns ``None`` while months remain. The last task also compares every stock with its
movements (``STOCK_INCONSISTENCY``) and returns the summary.

No duplicate, ever: an anomaly's fingerprint is unique, a movement gets at most one
movement-level anomaly, and a (kind, movement) pair that a review cleared
(``JUSTIFIED`` / ``FALSE_POSITIVE``) is not flagged again; those movements are also kept
out of the ML training.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import pandas as pd
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.request import Request

from apps.analytics.models import (
    CLEARED_STATUSES,
    AnalyticsRun,
    Anomaly,
    AnomalyKind,
    AnomalyStatus,
    RiskLevel,
    RunModule,
    RunStatus,
)
from apps.analytics.services import data
from apps.analytics.services.anomalies import ensemble, ml, rules
from apps.analytics.services.anomalies.base import Detection, Settings
from apps.analytics.services.forecasts import as_of, peak_memory_mb
from apps.core import formatting as fr
from apps.core.exceptions import DomainError
from apps.core.models import AuditAction, SystemSettings
from apps.core.services import record_audit
from apps.inventory.models import StockMovement
from apps.inventory.selectors import stock_inconsistencies

#: History behind the detectors of a batch, and the warm-up of the very first run.
HISTORY_DAYS = 365
WARMUP_DAYS = 30
SINGLE_MOVEMENT_KINDS = (*ensemble.MOVEMENT_KINDS, AnomalyKind.ML_OUTLIER)


def detection_settings(run: AnalyticsRun) -> Settings:
    """The run's detection parameters (``SystemSettings`` for those it did not record)."""
    current = SystemSettings.load()
    params = run.parameters

    def value(name: str, field: str) -> Any:
        return params.get(name, getattr(current, field))

    start = value("working_hours_start", "working_hours_start")
    end = value("working_hours_end", "working_hours_end")
    return Settings(
        zscore_threshold=float(value("anomaly_zscore_threshold", "anomaly_zscore_threshold")),
        burst_count=int(value("anomaly_burst_count", "anomaly_burst_count")),
        burst_window_minutes=int(
            value("anomaly_burst_window_minutes", "anomaly_burst_window_minutes")
        ),
        working_days=tuple(int(day) for day in value("working_days", "working_days")),
        working_hours_start=time.fromisoformat(start) if isinstance(start, str) else start,
        working_hours_end=time.fromisoformat(end) if isinstance(end, str) else end,
        medium_threshold=float(value("anomaly_medium_threshold", "anomaly_medium_threshold")),
        high_threshold=float(value("anomaly_high_threshold", "anomaly_high_threshold")),
        weight_rules=float(value("ensemble_weight_rules", "ensemble_weight_rules")),
        weight_iforest=float(value("ensemble_weight_iforest", "ensemble_weight_iforest")),
        weight_lof=float(value("ensemble_weight_lof", "ensemble_weight_lof")),
        iforest_contamination=float(value("iforest_contamination", "iforest_contamination")),
    )


# ─── Scoring one window ───────────────────────────────────────────────


def score_window(
    start: datetime,
    end: datetime,
    settings: Settings,
    excluded: set[int],
    labels: rules.Labels | None = None,
) -> ensemble.Combined:
    """Score the movements entered in [``start``, ``end``) with detectors fitted on the 12
    months entered before ``start`` (``excluded`` movements left out of ML training)."""
    history = data.movement_frame(start - timedelta(days=HISTORY_DAYS), start)
    batch = data.movement_frame(start, end)
    if batch.empty:
        return ensemble.Combined(
            [], pd.DataFrame(columns=["rules", "iforest", "lof", "ml", "ensemble"])
        )
    context = (
        pd.concat([history, batch], ignore_index=True)
        .sort_values(["occurred_at", "id"])
        .reset_index(drop=True)
    )
    rule_results: list[Detection] = []
    for detector in rules.detectors(settings, labels):
        detector.fit(history)
        rule_results.append(detector.detect(batch, context))
    iforest = ml.IsolationForestDetector(settings, excluded).fit(history).detect(batch, context)
    lof = ml.LocalOutlierFactorDetector(settings, excluded).fit(history).detect(batch, context)
    return ensemble.combine(batch, rule_results, iforest, lof, settings)


# ─── Writing ──────────────────────────────────────────────────────────


def _new_candidates(
    candidates: list[ensemble.Candidate], cleared: set[tuple[str, int]]
) -> tuple[list[ensemble.Candidate], int]:
    """The candidates not stored yet (fingerprint, one movement-level anomaly per
    movement, reasons a review cleared); and how many were skipped."""
    prints = {candidate.fingerprint for candidate in candidates}
    existing = set(
        Anomaly.objects.filter(fingerprint__in=prints).values_list("fingerprint", flat=True)
    )
    single_ids = [
        candidate.movement_id
        for candidate in candidates
        if candidate.kind in SINGLE_MOVEMENT_KINDS and candidate.movement_id is not None
    ]
    flagged = set(
        Anomaly.objects.filter(
            movement_id__in=single_ids, kind__in=SINGLE_MOVEMENT_KINDS
        ).values_list("movement_id", flat=True)
    )
    kept: list[ensemble.Candidate] = []
    for candidate in candidates:
        movement_ids = candidate.related_ids or (
            () if candidate.movement_id is None else (candidate.movement_id,)
        )
        # A group (burst, day, adjustments) is cleared only if every one of its movements
        # was: a movement added to a justified burst is reported again.
        cleared_reason = bool(movement_ids) and all(
            (candidate.kind, movement_id) in cleared for movement_id in movement_ids
        )
        if (
            candidate.fingerprint in existing
            or (candidate.kind in SINGLE_MOVEMENT_KINDS and candidate.movement_id in flagged)
            or cleared_reason
        ):
            continue
        existing.add(candidate.fingerprint)
        if candidate.kind in SINGLE_MOVEMENT_KINDS and candidate.movement_id is not None:
            flagged.add(candidate.movement_id)
        kept.append(candidate)
    return kept, len(candidates) - len(kept)


RISK_RANK: dict[str, int] = {RiskLevel.LOW: 0, RiskLevel.MEDIUM: 1, RiskLevel.HIGH: 2}


def _grow_groups(candidates: list[ensemble.Candidate]) -> int:
    """Stored group anomalies that gained movements since: take the new members, score
    and explanation, and go back to ``NEW`` if a review had cleared them — a burst
    justified at 10 movements says nothing about the 10 typed afterwards. Returns how
    many were updated (the caller holds a transaction)."""
    groups = {c.fingerprint: c for c in candidates if c.related_ids}
    if not groups:
        return 0
    stored = (
        Anomaly.objects.select_for_update(of=("self",))
        .filter(fingerprint__in=groups)
        .prefetch_related("related_movements")
    )
    updated = 0
    for anomaly in stored:
        candidate = groups[anomaly.fingerprint]
        known = {movement.pk for movement in anomaly.related_movements.all()}
        if set(candidate.related_ids) <= known:
            continue
        anomaly.related_movements.add(*(set(candidate.related_ids) - known))
        anomaly.score = Decimal(str(round(max(candidate.score, float(anomaly.score)), 4)))
        # The score keeps its maximum, so the risk level never goes down either.
        anomaly.risk_level = max(
            anomaly.risk_level, candidate.risk_level, key=lambda level: RISK_RANK[level]
        )
        anomaly.explanation = candidate.explanation
        anomaly.contributing_factors = candidate.factors
        fields = ["score", "risk_level", "explanation", "contributing_factors"]
        if anomaly.status in CLEARED_STATUSES:
            anomaly.status = AnomalyStatus.NEW
            fields.append("status")
        anomaly.save(update_fields=fields)
        updated += 1
    return updated


def write(run: AnalyticsRun, candidates: list[ensemble.Candidate]) -> list[Anomaly]:
    """Store the candidates and their related movements (the caller holds a transaction)."""
    rows = Anomaly.objects.bulk_create(
        Anomaly(
            run=run,
            product_id=candidate.product_id,
            movement_id=candidate.movement_id,
            user_id=candidate.user_id,
            kind=candidate.kind,
            score=f"{candidate.score:.4f}",
            risk_level=candidate.risk_level,
            explanation=candidate.explanation,
            contributing_factors=candidate.factors,
            fingerprint=candidate.fingerprint,
            occurred_at=candidate.occurred_at,
        )
        for candidate in candidates
    )
    through = Anomaly.related_movements.through
    through.objects.bulk_create(
        through(anomaly_id=row.pk, stockmovement_id=movement_id)
        for row, candidate in zip(rows, candidates, strict=True)
        for movement_id in candidate.related_ids
    )
    return rows


# ─── The step ─────────────────────────────────────────────────────────


def _aware(moment: str) -> datetime:
    return datetime.fromisoformat(moment)


def next_month(moment: datetime) -> datetime:
    local = timezone.localtime(moment)
    year, month = (local.year + 1, 1) if local.month == 12 else (local.year, local.month + 1)
    return timezone.make_aware(datetime(year, month, 1))


def _range_end(today: date) -> datetime:
    return min(
        timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min)),
        timezone.now(),
    )


def first_range(run: AnalyticsRun, today: date) -> tuple[datetime | None, datetime]:
    """[start, end) of a first detection: the whole history after the warm-up."""
    first = data.first_movement_entered()
    end = _range_end(today)
    return (None if first is None else first + timedelta(days=WARMUP_DAYS)), end


def scoring_range(run: AnalyticsRun, today: date) -> tuple[datetime | None, datetime]:
    """[start, end) of the entry times this run scores: from the previous successful
    detection (or the first movement + warm-up) to the end of ``today``."""
    previous = (
        AnalyticsRun.objects.filter(module=RunModule.ANOMALIES, status=RunStatus.SUCCESS)
        .exclude(pk=run.pk)
        .order_by("-finished_at", "-pk")
        .first()
    )
    if previous is not None and previous.summary.get("scored_until"):
        return _aware(previous.summary["scored_until"]), _range_end(today)
    return first_range(run, today)


def run_detection(run: AnalyticsRun) -> dict[str, Any] | None:
    """Score the next month of movements of ``run``; the summary once all are scored."""
    today = as_of(run)
    settings = detection_settings(run)
    progress = dict(run.summary.get("progress") or {})
    if not progress:
        start, end = scoring_range(run, today)
        progress = {
            "start": None if start is None else start.isoformat(),
            "end": end.isoformat(),
            "cursor": None if start is None else start.isoformat(),
            "batches": 0,
            "movements": 0,
            "created": 0,
            "skipped": 0,
            "updated": 0,
            "ml_batches": 0,
            "kinds": {},
            "risks": {},
            "peak_memory_mb": 0.0,
        }
    end = _aware(progress["end"])
    cursor = None if progress["cursor"] is None else _aware(progress["cursor"])

    labels = rules.Labels(users=data.user_names())
    excluded, cleared = data.cleared_reviews()
    candidates: list[ensemble.Candidate] = []
    finished = cursor is None or cursor >= end
    if not finished and cursor is not None:
        stop = min(next_month(cursor), end)
        product_ids = data.movement_frame(cursor, stop)["product_id"].unique().tolist()
        labels.products = data.product_labels([int(pk) for pk in product_ids])
        combined = score_window(cursor, stop, settings, excluded, labels)
        candidates = combined.candidates
        progress["movements"] += len(combined.scores)
        if len(combined.scores) and bool(combined.scores["ml"].notna().any()):
            progress["ml_batches"] += 1
        progress["batches"] += 1
        progress["cursor"] = stop.isoformat()
        finished = stop >= end
    if finished:
        rows = stock_inconsistencies()
        labels.products.update(data.product_labels([int(row["pk"]) for row in rows]))
        candidates += [
            ensemble.candidate(
                finding, 1.0, finding.explanation, [f.as_dict() for f in finding.factors], settings
            )
            for finding in rules.inconsistency_findings(rows, timezone.now())
        ]

    with transaction.atomic():
        AnalyticsRun.objects.select_for_update().get(pk=run.pk)
        grown = _grow_groups(candidates)
        kept, skipped = _new_candidates(candidates, cleared)
        write(run, kept)
        progress["created"] += len(kept)
        progress["skipped"] += skipped - grown
        progress["updated"] = int(progress.get("updated", 0)) + grown
        kinds, risks = Counter(progress["kinds"]), Counter(progress["risks"])
        kinds.update(candidate.kind for candidate in kept)
        risks.update(candidate.risk_level for candidate in kept)
        progress["kinds"], progress["risks"] = dict(kinds), dict(risks)
        progress["peak_memory_mb"] = max(float(progress["peak_memory_mb"]), peak_memory_mb())
        if not finished:
            run.summary = {"progress": progress}
            AnalyticsRun.objects.filter(pk=run.pk).update(summary=run.summary)
            return None
    return summarize(progress, settings)


def summarize(progress: dict[str, Any], settings: Settings) -> dict[str, Any]:
    risks = {level: int(progress["risks"].get(level, 0)) for level in RiskLevel.values}
    kinds = {kind: int(progress["kinds"].get(kind, 0)) for kind in AnomalyKind.values}
    summary: dict[str, Any] = {
        "scored_from": progress["start"],
        "scored_until": progress["end"],
        "movements": progress["movements"],
        "created": progress["created"],
        "skipped_duplicates": progress["skipped"],
        "updated": int(progress.get("updated", 0)),
        "risks": risks,
        "kinds": kinds,
        "ml_used": progress["ml_batches"] > 0,
        "batches": progress["batches"],
        "peak_memory_mb": round(float(progress["peak_memory_mb"]), 1),
        "progress": progress,
    }
    summary["explanations"] = explanations(summary, settings)
    return summary


def _count(value: int, noun: str) -> str:
    plural = "s" if value > 1 else ""
    return f"{fr.number(value)}{fr.NBSP}{noun}{plural}"


def explanations(summary: dict[str, Any], settings: Settings) -> list[str]:
    """French sentences of the detection results."""
    created = summary["created"]
    risks = summary["risks"]
    lines = [
        f"{_count(summary['movements'], 'mouvement')} analysé"
        f"{'s' if summary['movements'] > 1 else ''} : "
        f"{fr.number(created)}{fr.NBSP}nouvelle{'s' if created > 1 else ''} "
        f"anomalie{'s' if created > 1 else ''} "
        f"({fr.number(risks['HIGH'])} à risque élevé, {fr.number(risks['MEDIUM'])} moyen, "
        f"{fr.number(risks['LOW'])} faible)."
    ]
    if summary["skipped_duplicates"]:
        lines.append(
            f"{_count(summary['skipped_duplicates'], 'anomalie')} déjà signalée"
            f"{'s' if summary['skipped_duplicates'] > 1 else ''} ou écartée"
            f"{'s' if summary['skipped_duplicates'] > 1 else ''} par une vérification : "
            "non dupliquée"
            f"{'s' if summary['skipped_duplicates'] > 1 else ''}."
        )
    updated = int(summary.get("updated", 0))
    if updated:
        lines.append(
            f"{_count(updated, 'anomalie')} de groupe complétée"
            f"{'s' if updated > 1 else ''} par de nouveaux mouvements (et remise"
            f"{'s' if updated > 1 else ''} à vérifier si elle"
            f"{'s étaient écartées' if updated > 1 else ' était écartée'})."
        )
    if not summary["ml_used"] and summary["movements"]:
        lines.append(
            "Historique trop court pour les modèles d'apprentissage : seules les règles ont "
            "été appliquées."
        )
    lines.append(
        f"Score d'ensemble = {fr.percent(settings.weight_rules, 0)} règles + "
        f"{fr.percent(settings.weight_iforest, 0)} IsolationForest + "
        f"{fr.percent(settings.weight_lof, 0)} LOF ; risque élevé dès "
        f"{fr.number(settings.high_threshold, 2)}, moyen dès "
        f"{fr.number(settings.medium_threshold, 2)}."
    )
    return lines


# ─── Review ───────────────────────────────────────────────────────────


class ReviewNotAllowedError(DomainError):
    """A gestionnaire may not clear their own movements, nor overturn an admin's verdict."""

    status_code = status.HTTP_403_FORBIDDEN
    error_type = "permission_denied"


def _check_reviewer(anomaly: Anomaly, verdict: str, user: Any) -> None:
    """Separation of duties: clearing an anomaly (``JUSTIFIED`` / ``FALSE_POSITIVE``)
    keeps its movements out of training and the same reason is never flagged again, so a
    gestionnaire cannot do it for movements they entered; and only an admin changes a
    verdict an admin recorded. Confirming is always allowed."""
    if getattr(user, "is_admin", False):
        return
    if anomaly.reviewed_by is not None and anomaly.reviewed_by.is_admin:
        raise ReviewNotAllowedError(
            "Cette anomalie a été vérifiée par un administrateur : lui seul peut changer "
            "sa vérification."
        )
    if verdict not in CLEARED_STATUSES:
        return
    main: int | None = getattr(anomaly, "movement_id", None)
    movement_ids = [main] if main is not None else []
    movement_ids += list(anomaly.related_movements.values_list("pk", flat=True))
    own = (
        getattr(anomaly, "user_id", None) == user.pk
        or StockMovement.objects.filter(pk__in=movement_ids, created_by_id=user.pk).exists()
    )
    if own:
        raise ReviewNotAllowedError(
            "Vous ne pouvez pas justifier ni écarter une anomalie sur vos propres "
            "mouvements : demandez à un administrateur ou à un collègue."
        )


def review(
    *, anomaly_id: int, status: str, comment: str, user: Any, request: Request | None = None
) -> Anomaly:
    """Record a user's verdict on an anomaly (it may be reviewed again), audited
    ``ANOMALY_REVIEW`` with the before / after values. A ``JUSTIFIED`` or
    ``FALSE_POSITIVE`` verdict keeps its movements out of the next ML training and stops
    the same reason being flagged again."""
    with transaction.atomic():
        anomaly = (
            Anomaly.objects.select_for_update(of=("self",))
            .select_related("product", "reviewed_by")
            .get(pk=anomaly_id)
        )
        _check_reviewer(anomaly, status, user)
        before = {"status": anomaly.status, "review_comment": anomaly.review_comment}
        anomaly.status = status
        anomaly.review_comment = comment
        anomaly.reviewed_by = user
        anomaly.reviewed_at = timezone.now()
        anomaly.save(update_fields=["status", "review_comment", "reviewed_by", "reviewed_at"])
        record_audit(
            actor=user,
            action=AuditAction.ANOMALY_REVIEW,
            target=anomaly,
            changes={
                "status": [before["status"], status],
                "review_comment": [before["review_comment"] or None, comment or None],
            },
            request=request,
        )
    return anomaly
