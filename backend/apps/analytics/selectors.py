"""Reads of the analytics results (``endpoints.md`` § 11.1 and 11.5)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import (
    Case,
    Count,
    DecimalField,
    F,
    FloatField,
    IntegerField,
    OuterRef,
    Prefetch,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.fields.json import KT
from django.db.models.functions import Cast, Coalesce
from django.utils import timezone

from apps.analytics.models import (
    ATTENTION_CELLS,
    AnalyticsRun,
    Anomaly,
    AnomalyStatus,
    Forecast,
    ProductClassification,
    Recommendation,
    RecommendationStatus,
    RiskLevel,
    RunModule,
    RunStatus,
)
from apps.analytics.services.abc_xyz import ADVICE


def run_list() -> QuerySet[AnalyticsRun]:
    """Top-level runs with who triggered them and their steps."""
    return (
        AnalyticsRun.objects.filter(parent__isnull=True)
        .select_related("triggered_by")
        .prefetch_related(Prefetch("steps", queryset=AnalyticsRun.objects.order_by("pk")))
    )


def latest_run(module: str = RunModule.ABC_XYZ) -> AnalyticsRun | None:
    """The last successful run of ``module`` (a step of an ``ALL`` chain counts)."""
    return (
        AnalyticsRun.objects.filter(module=module, status=RunStatus.SUCCESS)
        .order_by("-finished_at", "-pk")
        .first()
    )


def classification_run(run_id: int | None) -> AnalyticsRun | None:
    """The ABC/XYZ run asked for (``?run=``), or the latest successful one."""
    if run_id is None:
        return latest_run()
    return AnalyticsRun.objects.filter(
        pk=run_id, module=RunModule.ABC_XYZ, status=RunStatus.SUCCESS
    ).first()


def classification_list() -> QuerySet[ProductClassification]:
    return ProductClassification.objects.select_related(
        "product", "product__category", "run"
    ).order_by("-consumption_value", "product__name")


def matrix(run: AnalyticsRun | None) -> dict[str, Any]:
    """The 9 cells of the matrix (always all of them), with count and share of value."""
    rows = {}
    total = Decimal("0")
    if run is not None:
        grouped = (
            ProductClassification.objects.filter(run=run)
            .values("abc_class", "xyz_class")
            .annotate(count=Count("pk"), value=Sum("consumption_value"))
        )
        rows = {(row["abc_class"], row["xyz_class"]): row for row in grouped}
        total = sum((row["value"] or Decimal("0") for row in rows.values()), Decimal("0"))
    cells = []
    for abc in "ABC":
        for xyz in "XYZ":
            row = rows.get((abc, xyz))
            value = (row["value"] or Decimal("0")) if row else Decimal("0")
            share = (value / total).quantize(Decimal("0.000001")) if total else Decimal("0")
            cells.append(
                {
                    "abc_class": abc,
                    "xyz_class": xyz,
                    "product_count": row["count"] if row else 0,
                    "consumption_value": value,
                    "value_share": share,
                    "needs_attention": f"{abc}{xyz}" in ATTENTION_CELLS,
                    "advice": ADVICE[f"{abc}{xyz}"],
                }
            )
    summary = run.summary if run is not None else {}
    return {
        "run_id": run.pk if run else None,
        "finished_at": run.finished_at if run else None,
        "period_start": summary.get("period_start"),
        "period_end": summary.get("period_end"),
        "total_value": total,
        "product_count": sum(cell["product_count"] for cell in cells),
        "explanations": summary.get("explanations", []),
        "cells": cells,
    }


def pareto(run: AnalyticsRun | None) -> dict[str, Any]:
    """Every product of the run, by consumption value (descending), with its share."""
    points: list[ProductClassification] = []
    total = Decimal("0")
    if run is not None:
        points = list(
            ProductClassification.objects.filter(run=run)
            .select_related("product")
            .order_by("-consumption_value", "product__name")
        )
        total = sum((point.consumption_value for point in points), Decimal("0"))
    parameters = run.parameters if run else {}
    return {
        "run_id": run.pk if run else None,
        "total_value": total,
        "threshold_a": parameters.get("abc_threshold_a"),
        "threshold_b": parameters.get("abc_threshold_b"),
        "points": points,
    }


def changed_q() -> Q:
    """Classifications whose cell differs from the previous run's (first runs excluded)."""
    return Q(previous_abc_class__isnull=False) & (
        ~Q(abc_class=F("previous_abc_class")) | ~Q(xyz_class=F("previous_xyz_class"))
    )


# ─── Forecasts (§ 11.2) ───────────────────────────────────────────────

DISCLAIMER = (
    "Estimation statistique, pas une garantie : la demande réelle peut sortir de "
    "l'intervalle, qui couvre 80\u00a0% des écarts observés en testant le modèle sur "
    "l'historique."
)
HISTORY_WEEKS_DEFAULT = 52
HISTORY_WEEKS_MAX = 104


def forecast_run(run_id: int | None) -> AnalyticsRun | None:
    """The forecasting run asked for (``?run=``), or the latest successful one."""
    if run_id is None:
        return latest_run(RunModule.FORECAST)
    return AnalyticsRun.objects.filter(
        pk=run_id, module=RunModule.FORECAST, status=RunStatus.SUCCESS
    ).first()


def forecast_list() -> QuerySet[Forecast]:
    return Forecast.objects.select_related("product", "product__category").order_by(
        "product__name", "period_start"
    )


def _json_float(path: str) -> Cast:
    return Cast(KT(path), FloatField())


def forecast_overview(run: AnalyticsRun | None) -> QuerySet[Forecast]:
    """One row per product (its first forecast week), carrying the product-level results;
    annotated for ordering by WAPE and by expected demand."""
    if run is None:
        return Forecast.objects.none()
    return (
        Forecast.objects.filter(run=run, horizon=1)
        .select_related("product", "product__category")
        .annotate(
            wape=_json_float("metrics__wape"),
            expected_qty=_json_float("metrics__total__predicted_qty"),
        )
        .order_by("product__name", "pk")
    )


def accuracy(wape: float | None) -> float | None:
    """Accuracy shown to the user: 1 − WAPE, between 0 and 1."""
    if wape is None:
        return None
    return round(min(max(1 - float(wape), 0.0), 1.0), 4)


def realized_by_product(
    product_ids: list[int], today: date | None = None, weeks: int = 12
) -> dict[int, dict[str, Any]]:
    """Realized WAPE of each product's past forecasts (latest forecast of each week that is
    over, among the last ``weeks`` weeks)."""
    from apps.analytics.services import data
    from apps.analytics.services.forecasts import latest_per_week

    current = data.monday(today or timezone.localdate())
    rows = latest_per_week(
        Forecast.objects.filter(
            product_id__in=product_ids,
            actual_qty__isnull=False,
            period_start__lt=current,
            period_start__gte=current - timedelta(weeks=weeks),
            run__status=RunStatus.SUCCESS,
        )
    )
    grouped: dict[int, list[Forecast]] = defaultdict(list)
    for row in rows:
        grouped[row.product_id].append(row)  # pyright: ignore[reportAttributeAccessIssue]
    out: dict[int, dict[str, Any]] = {}
    for product_id, items in grouped.items():
        actual = sum(item.actual_qty or 0 for item in items)
        error = sum(abs(float(item.predicted_qty) - (item.actual_qty or 0)) for item in items)
        if actual > 0:
            wape: float | None = round(error / actual, 4)
        else:
            wape = 0.0 if error == 0 else None
        out[product_id] = {"wape": wape, "accuracy": accuracy(wape), "weeks": len(items)}
    return out


def realized_in_period(product_ids: list[int], start: date, end: date) -> dict[int, float | None]:
    """Accuracy (1 − WAPE) of each product's past forecasts for the weeks entirely within
    [``start``, ``end``] whose real demand is known (the latest forecast of each week)."""
    from apps.analytics.services.forecasts import latest_per_week

    rows = latest_per_week(
        Forecast.objects.filter(
            product_id__in=product_ids,
            actual_qty__isnull=False,
            period_start__gte=start,
            period_start__lte=end - timedelta(days=6),
            run__status=RunStatus.SUCCESS,
        )
    )
    totals: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for row in rows:
        total = totals[row.product_id]  # pyright: ignore[reportAttributeAccessIssue]
        total[0] += abs(float(row.predicted_qty) - (row.actual_qty or 0))
        total[1] += row.actual_qty or 0
    return {
        product_id: accuracy(error / actual) if actual > 0 else (1.0 if error == 0 else None)
        for product_id, (error, actual) in totals.items()
    }


def forecast_summary(run: AnalyticsRun | None) -> dict[str, Any]:
    """The cards of /previsions: accuracy against the naive baseline, low confidence,
    the models chosen most often, and the realized accuracy (always up to date)."""
    from apps.analytics.services.forecasts import realized_accuracy

    summary = run.summary if run is not None else {}
    realized = realized_accuracy()
    realized["accuracy"] = accuracy(realized["wape"])
    progress = summary.get("progress") or {}
    return {
        "run_id": run.pk if run else None,
        "finished_at": run.finished_at if run else None,
        "duration_seconds": run.duration_seconds if run else None,
        "products": summary.get("products", 0),
        "horizon_weeks": summary.get("horizon_weeks"),
        "period_start": summary.get("period_start"),
        "period_end": summary.get("period_end"),
        "evaluated": summary.get("evaluated", 0),
        "beats_naive": summary.get("beats_naive", 0),
        "beats_naive_share": summary.get("beats_naive_share"),
        "wape": summary.get("wape"),
        "naive_wape": summary.get("naive_wape"),
        "accuracy": accuracy(summary.get("wape")),
        "naive_accuracy": accuracy(summary.get("naive_wape")),
        "low_confidence": summary.get("low_confidence", 0),
        "wins": summary.get("wins", []),
        "realized": realized,
        "peak_memory_mb": progress.get("peak_memory_mb"),
        "explanations": summary.get("explanations", []),
    }


def product_forecast(product_id: int, history_weeks: int) -> dict[str, Any] | None:
    """Everything the forecast page of one product shows (``ProductForecast``); ``None``
    when the latest forecasting run has no forecast for it."""
    from apps.analytics.services import data
    from apps.analytics.services.forecasts import latest_per_week

    run = latest_run(RunModule.FORECAST)
    if run is None:
        return None
    rows = list(
        Forecast.objects.filter(run=run, product_id=product_id)
        .select_related("product", "product__category")
        .order_by("horizon")
    )
    if not rows:
        return None
    first = rows[0]
    product = first.product
    current = data.monday(
        timezone.localdate(run.finished_at) if run.finished_at else timezone.localdate()
    )
    start = current - timedelta(weeks=history_weeks)
    created = data.monday(timezone.localtime(product.created_at).date())
    weekly = data.weekly_demand(max(start, created), current, [product_id])
    totals = {week: int(qty) for week, qty in zip(weekly["week"], weekly["qty"], strict=True)}
    history = [
        {"period_start": week, "actual_qty": totals.get(week, 0)}
        for week in (
            max(start, created) + timedelta(weeks=index)
            for index in range((current - max(start, created)).days // 7)
        )
    ]
    past = latest_per_week(
        Forecast.objects.filter(
            product_id=product_id,
            actual_qty__isnull=False,
            period_start__gte=start,
            run__status=RunStatus.SUCCESS,
        )
    )
    metrics = first.metrics
    realized = realized_by_product([product_id]).get(product_id) or {
        "wape": None,
        "accuracy": None,
        "weeks": 0,
    }
    return {
        "product": product,
        "run_id": run.pk,
        "run_finished_at": run.finished_at,
        "history": history,
        "forecast": rows,
        "past_forecasts": past,
        "model": {
            "name": first.model_name,
            "label": metrics.get("label", first.model_name),
            "params": first.model_params,
            "reason": first.explanation,
            "is_low_confidence": first.is_low_confidence,
            "feature_importances": [
                {"feature": name, "share": share}
                for name, share in (first.feature_importances or {}).items()
            ],
        },
        "metrics": {key: metrics.get(key) for key in ("mae", "rmse", "wape", "bias")}
        | {"accuracy": accuracy(metrics.get("wape")), "weeks": metrics.get("weeks", 0)},
        "naive_metrics": (
            metrics["naive"] | {"accuracy": accuracy(metrics["naive"].get("wape"))}
            if metrics.get("naive")
            else None
        ),
        "candidates": metrics.get("candidates", []),
        "total": metrics.get("total"),
        "demand_profile": metrics.get("demand_profile"),
        "history_weeks": metrics.get("history_weeks", 0),
        "realized_accuracy": realized,
        "trend": first.trend,
        "seasonality": first.seasonality,
        "disclaimer": DISCLAIMER,
    }


# ─── Forecasts on the dashboard ───────────────────────────────────────

DASHBOARD_WEEKS = 4


def _daily_rates(rows: list[Forecast]) -> list[tuple[date, float]]:
    """(Monday, demand per day) of each forecast week, in order."""
    return [(row.period_start, float(row.predicted_qty) / 7) for row in rows]


def _rate_on(day: date, weeks: list[tuple[date, float]]) -> float:
    """Daily demand on ``day``: its forecast week, the first week before the forecast
    starts (the week in progress), the last week after the horizon."""
    rate = weeks[0][1]
    for monday, value in weeks:
        if monday <= day:
            rate = value
    return rate


def stockout_risks(today: date | None = None) -> dict[str, Any]:
    """Products whose stock should run out before their next delivery, by the forecast.

    Next delivery = the earliest expected date of an open order line not yet received
    (today at the soonest when it is late), else today + the lead time (an order placed
    today). Only the forecast horizon is simulated, so a far-off delivery costs no more
    than a near one. Products already out of stock are alerts, not risks.
    """
    from apps.inventory.models import OPEN_ORDER_STATUSES, PurchaseOrderLine

    today = today or timezone.localdate()
    run = latest_run(RunModule.FORECAST)
    if run is None:
        return {"count": 0, "run_id": None, "items": []}
    rows = (
        Forecast.objects.filter(run=run, product__is_active=True, product__quantity__gt=0)
        .select_related("product", "product__supplier")
        .order_by("product_id", "horizon")
    )
    by_product: dict[int, list[Forecast]] = defaultdict(list)
    for row in rows:
        by_product[row.product_id].append(row)  # pyright: ignore[reportAttributeAccessIssue]
    lines = (
        PurchaseOrderLine.objects.filter(
            product_id__in=list(by_product),
            order__status__in=OPEN_ORDER_STATUSES,
            quantity_received__lt=F("quantity"),
        )
        .select_related("order")
        .order_by("order__expected_at", "order__ordered_at")
    )
    next_order: dict[int, Any] = {}
    for line in lines:
        next_order.setdefault(line.product_id, line.order)  # pyright: ignore[reportAttributeAccessIssue]

    items: list[dict[str, Any]] = []
    for product_id, forecasts in by_product.items():
        product = forecasts[0].product
        order = next_order.get(product_id)
        if order is not None:
            delivery = max(order.expected_at, today)
        else:
            delivery = today + timedelta(days=product.effective_lead_time_days)
        weeks = _daily_rates(forecasts)
        # The forecast says nothing after its horizon (12 weeks at most): a delivery
        # further away is only checked up to the horizon's last day.
        end = min(delivery, weeks[-1][0] + timedelta(days=7))
        remaining = float(product.quantity)
        demand = 0.0
        stockout: date | None = None
        day = today
        while day < end:
            used = _rate_on(day, weeks)
            demand += used
            if stockout is None and demand >= remaining:
                stockout = day
            day += timedelta(days=1)
        if stockout is None:
            continue
        items.append(
            {
                "product": product,
                "quantity": product.quantity,
                "stockout_date": stockout,
                "days_left": (stockout - today).days,
                "next_delivery_date": delivery,
                "delivery_source": "ORDER" if order is not None else "LEAD_TIME",
                "order_id": order.pk if order is not None else None,
                "order_number": order.number if order is not None else None,
                "expected_demand": Decimal(str(round(demand, 2))),
                "explanation": _risk_sentence(product, stockout, delivery, order),
            }
        )
    items.sort(key=lambda item: (item["stockout_date"], item["product"].name))
    return {"count": len(items), "run_id": run.pk, "items": items}


def _risk_sentence(product: Any, stockout: date, delivery: date, order: Any) -> str:
    from apps.core import formatting as fr

    units = f"{fr.number(product.quantity)}{fr.NBSP}unité{'' if product.quantity == 1 else 's'}"
    text = f"Stock de {units} épuisé vers le {fr.day(stockout)} selon la prévision"
    if order is not None:
        return f"{text} ; la commande {order.number} est attendue le {fr.day(delivery)}."
    days = product.effective_lead_time_days
    return (
        f"{text} ; aucune commande en cours, une commande passée aujourd'hui arriverait le "
        f"{fr.day(delivery)} (délai de {days}{fr.NBSP}jour{'' if days == 1 else 's'})."
    )


def dashboard_forecast(
    today: date | None = None, risk_count: int | None = None
) -> dict[str, Any] | None:
    """« Prévisions — 4 prochaines semaines »: expected demand (value at today's prices
    and units) against the last 4 complete weeks, accuracy of the latest run against the
    naive baseline, and the number of products at risk (``risk_count`` when the caller
    already has it). ``None`` before any forecast."""
    from apps.analytics.services import data
    from apps.core import formatting as fr
    from apps.inventory.models import MovementType, OutReason, StockMovement

    today = today or timezone.localdate()
    run = latest_run(RunModule.FORECAST)
    if run is None:
        return None
    weeks = min(DASHBOARD_WEEKS, int(run.summary.get("horizon_weeks") or DASHBOARD_WEEKS))
    expected = Forecast.objects.filter(
        run=run, horizon__lte=weeks, product__is_active=True
    ).aggregate(
        qty=Sum("predicted_qty"),
        value=Sum(F("predicted_qty") * F("product__unit_price"), output_field=DecimalField()),
    )
    current = data.monday(today)
    start = current - timedelta(weeks=weeks)
    past = StockMovement.objects.filter(
        movement_type=MovementType.OUT,
        reason__in=(OutReason.SALE, OutReason.INTERNAL_USE),
        product__is_active=True,
        occurred_at__date__gte=start,
        occurred_at__date__lt=current,
    ).aggregate(
        qty=Sum("quantity"),
        value=Sum(F("quantity") * F("product__unit_price"), output_field=DecimalField()),
    )
    expected_value = (expected["value"] or Decimal("0")).quantize(Decimal("0.01"))
    past_value = (past["value"] or Decimal("0")).quantize(Decimal("0.01"))
    change = (
        ((expected_value - past_value) / past_value).quantize(Decimal("0.0001"))
        if past_value
        else None
    )
    if risk_count is None:
        risk_count = stockout_risks(today)["count"]
    summary = run.summary
    sentence = (
        f"Demande attendue sur les {weeks}{fr.NBSP}prochaines semaines : "
        f"{fr.money(expected_value, 'MRU')}"
    )
    if change is not None:
        direction = "de plus" if change >= 0 else "de moins"
        sentence += f", {fr.percent(abs(change), 0)} {direction} que les {weeks} dernières"
    sentence += "."
    return {
        "run_id": run.pk,
        "finished_at": run.finished_at,
        "weeks": weeks,
        "period_start": current + timedelta(weeks=1),
        "period_end": current + timedelta(weeks=weeks + 1) - timedelta(days=1),
        "expected_qty": (expected["qty"] or Decimal("0")).quantize(Decimal("0.01")),
        "expected_value": expected_value,
        "last_weeks_qty": int(past["qty"] or 0),
        "last_weeks_value": past_value,
        "change_pct": change,
        "accuracy": accuracy(summary.get("wape")),
        "naive_accuracy": accuracy(summary.get("naive_wape")),
        "stockout_risk_count": risk_count,
        "explanation": sentence,
    }


# ─── Recommendations ──────────────────────────────────────────────────

#: Default order of the recommendations: priority, then the shortest cover, then value.
PRIORITY_RANK = Case(
    When(priority="HIGH", then=Value(0)),
    When(priority="MEDIUM", then=Value(1)),
    default=Value(2),
    output_field=IntegerField(),
)
ABC_RANK = Case(
    When(abc_class="A", then=Value(0)),
    When(abc_class="B", then=Value(1)),
    default=Value(2),
    output_field=IntegerField(),
)


def recommendation_run(run_id: int | None) -> AnalyticsRun | None:
    """The replenishment run asked for (``?run=``), or the latest successful one."""
    if run_id is None:
        return latest_run(RunModule.REPLENISHMENT)
    return AnalyticsRun.objects.filter(
        pk=run_id, module=RunModule.REPLENISHMENT, status=RunStatus.SUCCESS
    ).first()


def recommendation_list() -> QuerySet[Recommendation]:
    """Recommendations with their product, supplier, order line and decision maker, the
    product's latest ABC class and the ranks of the default order, in one query."""
    from apps.catalog.selectors import latest_class

    return (
        Recommendation.objects.select_related(
            "product",
            "product__supplier",
            "product__category",
            "decided_by",
            "purchase_order_line__order",
        )
        .annotate(abc_class=latest_class("abc_class", "product"))
        .annotate(priority_rank=PRIORITY_RANK, abc_rank=ABC_RANK)
        .order_by("priority_rank", F("days_of_cover").asc(nulls_last=True), "abc_rank", "pk")
    )


def recommendation_summary(run: AnalyticsRun | None, today: date | None = None) -> dict[str, Any]:
    """The summary bar of /reapprovisionnement: what to order today and what it costs,
    the open recommendations by priority, the budget and the simulation of the run."""
    today = today or timezone.localdate()
    empty = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    if run is None:
        return {
            "run_id": None, "generated_at": None, "to_order_count": 0, "open_count": 0,
            "high_priority_count": 0, "priorities": empty,
            "total_estimated_cost": Decimal(0), "budget": None, "simulation": None,
            "explanations": [],
        }  # fmt: skip
    rows = Recommendation.objects.filter(run=run, status=RecommendationStatus.OPEN)
    due = rows.filter(suggested_date__lte=today)
    counts = dict(rows.values_list("priority").annotate(count=Count("id")))
    budget = run.summary.get("budget")
    if budget is not None:
        within = Recommendation.objects.filter(run=run, within_budget=True).exclude(
            status=RecommendationStatus.DISMISSED
        )
        used = within.aggregate(
            total=Coalesce(
                Sum("estimated_cost"),
                Value(Decimal(0)),
                output_field=DecimalField(max_digits=16, decimal_places=2),
            )
        )["total"]
        amount = Decimal(budget["amount"])
        budget = {
            "amount": amount,
            "used": used,
            "remaining": amount - used,
            "excluded_count": rows.filter(within_budget=False).count(),
        }
    return {
        "run_id": run.pk,
        "generated_at": run.finished_at,
        "to_order_count": due.count(),
        "open_count": rows.count(),
        "high_priority_count": counts.get("HIGH", 0),
        "priorities": {key: counts.get(key, 0) for key in empty},
        "total_estimated_cost": due.aggregate(
            total=Coalesce(
                Sum("estimated_cost"),
                Value(Decimal(0)),
                output_field=DecimalField(max_digits=16, decimal_places=2),
            )
        )["total"],
        "budget": budget,
        "simulation": run.summary.get("simulation"),
        "explanations": run.summary.get("explanations", []),
    }


def urgent_recommendations(limit: int, today: date | None = None) -> dict[str, Any]:
    """The open recommendations of the latest run whose order date is today or past,
    by priority (dashboard « À traiter »: the orders to place now)."""
    run = latest_run(RunModule.REPLENISHMENT)
    if run is None:
        return {"count": 0, "run_id": None, "items": []}
    rows = recommendation_list().filter(
        run=run,
        status=RecommendationStatus.OPEN,
        suggested_date__lte=today or timezone.localdate(),
    )
    return {"count": rows.count(), "run_id": run.pk, "items": list(rows[:limit])}


def open_recommendation_id() -> Subquery:
    """The open recommendation of the latest replenishment run for ``OuterRef("product")``
    (alerts: « Créer la commande » goes through it)."""
    latest = (
        AnalyticsRun.objects.filter(module=RunModule.REPLENISHMENT, status=RunStatus.SUCCESS)
        .order_by("-finished_at", "-pk")
        .values("pk")[:1]
    )
    return Subquery(
        Recommendation.objects.filter(
            product=OuterRef("product"),
            run=Subquery(latest),
            status=RecommendationStatus.OPEN,
        ).values("pk")[:1]
    )


def latest_reorder_point(product_id: int) -> int | None:
    """The product's reorder point in the latest replenishment run, whatever the decision
    (stock-level chart); ``None`` before the first run or for a product without demand."""
    run = latest_run(RunModule.REPLENISHMENT)
    if run is None:
        return None
    return (
        Recommendation.objects.filter(run=run, product_id=product_id)
        .values_list("reorder_point", flat=True)
        .first()
    )


# ─── Anomalies ────────────────────────────────────────────────────────


def anomaly_list() -> QuerySet[Anomaly]:
    """Anomalies with their product, movement, user and reviewer in one query, most
    recent first."""
    return Anomaly.objects.select_related("product", "movement", "user", "reviewed_by").order_by(
        "-occurred_at", "-pk"
    )


def anomaly_detail() -> QuerySet[Anomaly]:
    """``anomaly_list`` plus the related movements (with their own relations)."""
    from apps.inventory.selectors import movement_list

    return anomaly_list().prefetch_related(
        Prefetch("related_movements", queryset=movement_list().order_by("occurred_at", "id"))
    )


def high_risk_anomalies(limit: int) -> dict[str, Any]:
    """New high-risk anomalies, most recent first (dashboard « À traiter »)."""
    rows = anomaly_list().filter(status=AnomalyStatus.NEW, risk_level=RiskLevel.HIGH)
    run = latest_run(RunModule.ANOMALIES)
    return {
        "count": rows.count(),
        "run_id": None if run is None else run.pk,
        "items": list(rows[:limit]),
    }
