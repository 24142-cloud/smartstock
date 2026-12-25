"""The forecasting step of an analytics run, one batch of products per task.

Each call forecasts the next ``BATCH_SIZE`` products of the run that have no forecast
yet, writes them (its own rows deleted first: idempotent), records the progress and
returns ``None`` while products remain; the last call returns the run summary. The
global model is refitted in every batch from the weekly totals (deterministic, so every
batch sees the same model) rather than kept between tasks.

Before the first batch, the real demand of the forecast weeks that are over is filled
in (``fill_actuals``), so « prévu / réel » and the realized accuracy stay up to date.
"""

from __future__ import annotations

import math
import resource
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
from django.db import transaction
from django.utils import timezone

from apps.analytics.models import AnalyticsRun, Forecast, RunStatus
from apps.analytics.services import data
from apps.analytics.services.forecasting import analysis, selection
from apps.analytics.services.forecasting.global_model import GlobalModel, ProductSeries
from apps.core import formatting as fr

#: Products per task: a batch stays well under the 4-minute soft limit.
BATCH_SIZE = 10
#: Weeks of history read for each product (3 years).
HISTORY_WEEKS = 156
#: Realized accuracy: the forecast weeks over during the last 12 weeks.
REALIZED_WEEKS = 12


def as_of(run: AnalyticsRun) -> date:
    value = run.parameters.get("as_of")
    return date.fromisoformat(value) if value else timezone.localdate()


def _peak_memory_mb() -> float:
    """Peak resident memory of this process (Linux: ``ru_maxrss`` in KiB)."""
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


# ─── Actual demand of past forecast weeks ────────────────────────────


def fill_actuals(today: date | None = None) -> int:
    """Fill ``actual_qty`` of every forecast whose week is over (0 = no demand that
    week). Returns the number of rows filled."""
    current = data.monday(today or timezone.localdate())
    pending = Forecast.objects.filter(actual_qty__isnull=True, period_start__lt=current)
    pairs = set(pending.values_list("product_id", "period_start"))
    if not pairs:
        return 0
    products = sorted({product_id for product_id, _ in pairs})
    first = min(week for _, week in pairs)
    demand = data.weekly_demand(first, current, products)
    totals = {
        (int(product_id), week): int(qty)
        for product_id, week, qty in demand[["product_id", "week", "qty"]].itertuples(
            index=False, name=None
        )
    }
    filled = 0
    with transaction.atomic():
        for product_id, week in sorted(pairs):
            filled += pending.filter(product_id=product_id, period_start=week).update(
                actual_qty=totals.get((product_id, week), 0)
            )
    return filled


# ─── Panel ────────────────────────────────────────────────────────────


def build_panel(today: date, product_ids: list[int] | None = None) -> list[ProductSeries]:
    """Every active product with at least one complete week of history, as a weekly
    series from its first week (or 3 years back) to the last complete week."""
    current = data.monday(today)
    start = current - timedelta(weeks=HISTORY_WEEKS)
    products = data.forecast_products(product_ids)
    products = products[products["created_on"] < current]
    demand = data.weekly_demand(start, current, product_ids)
    classes = data.latest_classes()
    by_product: dict[int, dict[date, int]] = {}
    for product_id, week, qty in demand[["product_id", "week", "qty"]].itertuples(
        index=False, name=None
    ):
        by_product.setdefault(int(product_id), {})[week] = int(qty)
    panel: list[ProductSeries] = []
    for record in products.to_dict(orient="records"):  # pyright: ignore[reportCallIssue]
        product_id = int(record["product_id"])
        first = max(data.monday(record["created_on"]), start)
        count = (current - first).days // 7
        if count < 1:
            continue
        weeks = tuple(first + timedelta(weeks=index) for index in range(count))
        values = by_product.get(product_id, {})
        abc, xyz, profile = classes.get(product_id, (None, None, None))
        panel.append(
            ProductSeries(
                product_id=product_id,
                y=np.asarray([values.get(week, 0) for week in weeks], dtype=float),
                weeks=weeks,
                unit_price=float(record["unit_price"]),
                category_id=int(record["category_id"]),
                abc_class=abc,
                xyz_class=xyz,
                demand_profile=profile,
            )
        )
    return panel


def _relative_residuals(
    panel: list[ProductSeries], backtests: dict[int, dict[int, np.ndarray]], horizon: int
) -> np.ndarray:
    """The global model's backtest errors over every product, each divided by the
    product's mean weekly demand before the origin (at least 1)."""
    out: list[float] = []
    for drop, predictions in backtests.items():
        for series in panel:
            end = series.y.size - drop
            if end < 1:
                continue
            actual = series.y[end + selection.GAP : end + selection.GAP + horizon]
            predicted = predictions[series.product_id][selection.GAP : selection.GAP + actual.size]
            level = max(float(np.mean(series.y[:end])), 1.0)
            out.extend(((actual - predicted) / level).tolist())
    return np.asarray(out, dtype=float)


# ─── Rows ─────────────────────────────────────────────────────────────


def _money(value: float) -> Decimal:
    return Decimal(str(round(float(value), 2)))


def _total(result: selection.ProductResult) -> dict[str, float]:
    """The demand over the whole horizon and its range (weekly errors assumed
    independent: the deviations add up in quadrature)."""
    predicted = float(np.sum(result.predictions))
    below = math.sqrt(float(np.sum((result.predictions - result.lower) ** 2)))
    above = math.sqrt(float(np.sum((result.upper - result.predictions) ** 2)))
    return {
        "predicted_qty": round(predicted, 2),
        "lower": round(max(predicted - below, 0.0), 2),
        "upper": round(predicted + above, 2),
    }


def _metrics(series: ProductSeries, result: selection.ProductResult) -> dict[str, Any]:
    chosen = result.metrics.as_dict() if result.metrics else {
        "mae": None, "rmse": None, "wape": None, "bias": None,
        "abs_error_sum": None, "actual_sum": None, "weeks": 0,
    }  # fmt: skip
    return {
        **chosen,
        "label": selection.LABELS[result.model_name],
        "reason": result.reason,
        "beats_naive": result.beats_naive,
        "naive": result.naive.as_dict() if result.naive else None,
        "candidates": [
            candidate.as_dict(candidate.name == result.model_name)
            for candidate in result.candidates
        ],
        "demand_profile": result.demand_profile,
        "abc_class": series.abc_class,
        "xyz_class": series.xyz_class,
        "history_weeks": result.history_weeks,
        "last_week_qty": int(series.y[-1]) if series.y.size else None,
        "total": _total(result),
    }


def _rows(
    run: AnalyticsRun, series: ProductSeries, result: selection.ProductResult, today: date
) -> list[Forecast]:
    metrics = _metrics(series, result)
    trend = analysis.trend(series.y)
    seasonality = analysis.seasonality(series.y, series.weeks)
    first = data.monday(today) + timedelta(weeks=selection.GAP)
    return [
        Forecast(
            run=run,
            product_id=series.product_id,
            model_name=result.model_name,
            model_params=result.params,
            period_start=first + timedelta(weeks=step),
            horizon=step + 1,
            predicted_qty=_money(result.predictions[step]),
            lower=_money(result.lower[step]),
            upper=_money(result.upper[step]),
            metrics=metrics,
            feature_importances=result.feature_importances,
            trend=trend,
            seasonality=seasonality,
            is_low_confidence=result.is_low_confidence,
            explanation=result.reason,
        )
        for step in range(result.predictions.size)
    ]


# ─── Step ─────────────────────────────────────────────────────────────


def run_forecasts(run: AnalyticsRun) -> dict[str, Any] | None:
    """Forecast the next batch of products of ``run``; the summary once all are done."""
    today = as_of(run)
    horizon = int(run.parameters.get("horizon_weeks", 4))
    progress = dict(run.summary.get("progress") or {})
    if not progress:
        progress = {"filled_actuals": fill_actuals(today), "batches": 0, "peak_memory_mb": 0.0}

    panel = build_panel(today)
    done = set(Forecast.objects.filter(run=run).values_list("product_id", flat=True))
    remaining = [series for series in panel if series.product_id not in done]
    batch = remaining[:BATCH_SIZE]

    if batch:
        model = GlobalModel(panel)
        backtests = {}
        for drop in selection.global_origins(horizon):
            backtests[drop] = model.fit(drop).predict(drop, horizon + selection.GAP)
        forecasts = model.fit(0).predict(0, horizon + selection.GAP)
        importances = model.feature_importances()
        residuals = _relative_residuals(panel, backtests, horizon)
        del model

        rows: list[Forecast] = []
        for series in batch:
            result = selection.forecast_product(
                series, horizon, forecasts, backtests, residuals, importances
            )
            rows.extend(_rows(run, series, result, today))
        ids = [series.product_id for series in batch]
        with transaction.atomic():
            AnalyticsRun.objects.select_for_update().get(pk=run.pk)
            Forecast.objects.filter(run=run, product_id__in=ids).delete()
            Forecast.objects.bulk_create(rows, batch_size=1000)

    progress.update(
        done=len(done) + len(batch),
        total=len(panel),
        batches=int(progress.get("batches", 0)) + (1 if batch else 0),
        peak_memory_mb=max(float(progress.get("peak_memory_mb", 0.0)), _peak_memory_mb()),
    )
    if len(remaining) > len(batch):
        run.summary = {"progress": progress}
        AnalyticsRun.objects.filter(pk=run.pk).update(summary=run.summary)
        return None
    return summarize(run, horizon, today, progress)


# ─── Summary ──────────────────────────────────────────────────────────


def realized_accuracy(
    product_ids: list[int] | None = None, today: date | None = None, weeks: int = REALIZED_WEEKS
) -> dict[str, Any]:
    """WAPE of the past forecasts against the real demand over the last ``weeks`` weeks:
    for each product and week, the latest forecast made before that week."""
    current = data.monday(today or timezone.localdate())
    queryset = Forecast.objects.filter(
        actual_qty__isnull=False,
        period_start__lt=current,
        period_start__gte=current - timedelta(weeks=weeks),
        run__status=RunStatus.SUCCESS,
    )
    if product_ids is not None:
        queryset = queryset.filter(product_id__in=product_ids)
    latest = latest_per_week(queryset)
    error = sum(abs(float(row.predicted_qty) - row.actual_qty) for row in latest)  # pyright: ignore[reportOperatorIssue]
    actual = sum(row.actual_qty or 0 for row in latest)
    week_count = len({row.period_start for row in latest})
    if not latest:
        return {"wape": None, "weeks": 0, "forecasts": 0}
    value = None if actual <= 0 else round(error / actual, 4)
    return {"wape": value, "weeks": week_count, "forecasts": len(latest)}


def latest_per_week(queryset: Any) -> list[Forecast]:
    """One forecast per (product, week): the one of the most recent run."""
    return list(
        queryset.order_by("product_id", "period_start", "-run_id").distinct(
            "product_id", "period_start"
        )
    )


def summarize(
    run: AnalyticsRun, horizon: int, today: date, progress: dict[str, Any]
) -> dict[str, Any]:
    rows = list(
        Forecast.objects.filter(run=run, horizon=1).values(
            "model_name", "metrics", "is_low_confidence"
        )
    )
    evaluated = [row for row in rows if row["metrics"].get("naive")]
    beats = sum(1 for row in evaluated if row["metrics"].get("beats_naive"))
    error = sum(row["metrics"]["abs_error_sum"] or 0 for row in evaluated)
    actual = sum(row["metrics"]["actual_sum"] or 0 for row in evaluated)
    naive_error = sum(row["metrics"]["naive"]["abs_error_sum"] for row in evaluated)
    wape = round(error / actual, 4) if actual > 0 else None
    naive_wape = round(naive_error / actual, 4) if actual > 0 else None
    wins = Counter(row["model_name"] for row in rows)
    low = sum(1 for row in rows if row["is_low_confidence"])
    first = data.monday(today) + timedelta(weeks=selection.GAP)
    last = first + timedelta(weeks=horizon - 1)
    realized = realized_accuracy(today=today)
    summary: dict[str, Any] = {
        "products": len(rows),
        "horizon_weeks": horizon,
        "period_start": first.isoformat(),
        "period_end": (last + timedelta(days=6)).isoformat(),
        "evaluated": len(evaluated),
        "beats_naive": beats,
        "beats_naive_share": round(beats / len(evaluated), 4) if evaluated else None,
        "wape": wape,
        "naive_wape": naive_wape,
        "low_confidence": low,
        "wins": [
            {"model_name": name, "label": selection.LABELS[name], "count": count}
            for name, count in sorted(wins.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
        "realized": realized,
        "progress": progress,
    }
    summary["explanations"] = explanations(summary)
    return summary


def _plural(count: int, noun: str) -> str:
    return f"{fr.number(count)}{fr.NBSP}{noun}{'' if count == 1 else 's'}"


def explanations(summary: dict[str, Any]) -> list[str]:
    """The French sentences of a forecasting run."""
    lines = [
        f"Demande prévue sur {_plural(summary['horizon_weeks'], 'semaine')} pour "
        f"{_plural(summary['products'], 'produit')} (du "
        f"{fr.day(date.fromisoformat(summary['period_start']))} au "
        f"{fr.day(date.fromisoformat(summary['period_end']))})."
    ]
    if summary["evaluated"]:
        line = (
            f"Un modèle fait mieux que la référence naïve pour {fr.number(summary['beats_naive'])}"
            f" produits sur {fr.number(summary['evaluated'])}"
            f" ({fr.percent(summary['beats_naive_share'], 0)})"
        )
        if summary["wape"] is not None and summary["naive_wape"] is not None:
            line += (
                f" ; erreur moyenne (WAPE) {fr.percent(summary['wape'])} contre "
                f"{fr.percent(summary['naive_wape'])} pour la référence"
            )
        lines.append(f"{line}.")
    wins = [f"{win['label']} ({win['count']})" for win in summary["wins"][:3]]
    if wins:
        lines.append(f"Modèles retenus le plus souvent : {', '.join(wins)}.")
    if summary["low_confidence"]:
        lines.append(
            f"{_plural(summary['low_confidence'], 'produit')} en confiance faible "
            f"(moins de {selection.MIN_HISTORY_WEEKS}{fr.NBSP}semaines d'historique)."
        )
    realized = summary.get("realized") or {}
    if realized.get("wape") is not None:
        lines.append(
            f"Prévisions passées : erreur réelle (WAPE) de {fr.percent(realized['wape'])} sur "
            f"{_plural(realized['weeks'], 'semaine')}."
        )
    return lines
