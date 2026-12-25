"""The replenishment step of an analytics run, one batch of products per task.

Products = those of the latest successful forecast (its id is kept in the progress, so
every batch reads the same one). Each call computes the policy, the suggested order and
the simulation of the next ``BATCH_SIZE`` products, writes them (its own rows deleted
first: idempotent) together with the progress, and returns ``None`` while products
remain; the last call applies the purchase budget and returns the run summary.

Inputs: d = mean daily demand of the forecast horizon; sigma = standard deviation of the
real daily demand of the last 12 weeks (days without demand count as 0; from the
forecast interval when the product has less than 4 weeks of history); L and sigma_L = delays
of the supplier's orders received in full over 12 months (from 3 orders on), else the
declared lead time with sigma_L = 0.

The simulation is walk-forward: the policy it replays uses only what was known on each
simulated day (see ``simulation``) — demand before that day, the supplier's delays
received before it, the ABC class of the 12 months before the simulated period and the
order quantities placed before it.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from apps.analytics.models import (
    AnalyticsRun,
    Forecast,
    Priority,
    Recommendation,
    RecommendationStatus,
    RunModule,
)
from apps.analytics.services import abc_xyz, data, forecasts, replenishment, simulation
from apps.core import formatting as fr
from apps.core.exceptions import DomainError
from apps.core.models import AuditAction, SystemSettings
from apps.core.services import record_audit
from apps.inventory.models import PurchaseOrder
from apps.inventory.services import LineInput, create_purchase_order

BATCH_SIZE = 10
#: Days of real demand behind sigma, and the least that is enough to measure it.
STD_DAYS = 84
MIN_STD_DAYS = 28
#: Delays measured from this many received orders on (as on the supplier page).
MIN_LEAD_TIME_SAMPLE = 3
#: z of the 80 % interval of the forecasts (10th-90th percentiles).
Z_80 = 1.2816


def months_back(day: date, months: int) -> date:
    """The same day ``months`` months earlier (the last day of a shorter month)."""
    index = day.year * 12 + day.month - 1 - months
    year, month = index // 12, index % 12 + 1
    for candidate in range(day.day, 0, -1):
        try:
            return date(year, month, candidate)
        except ValueError:
            continue
    return date(year, month, 1)  # pragma: no cover


def policy_settings(run: AnalyticsRun) -> dict[str, Any]:
    """The run's costs, service levels, budget and simulation period (``SystemSettings``
    for a run triggered before they were recorded)."""
    settings = SystemSettings.load()
    params = run.parameters
    budget = params.get("purchase_budget", settings.purchase_budget)
    return {
        "policy": replenishment.Policy(
            ordering_cost=float(params.get("ordering_cost", settings.ordering_cost)),
            holding_rate=float(params.get("holding_cost_rate", settings.holding_cost_rate)),
            service_levels={
                "A": float(params.get("service_level_a", settings.service_level_a)),
                "B": float(params.get("service_level_b", settings.service_level_b)),
                "C": float(params.get("service_level_c", settings.service_level_c)),
            },
        ),
        "budget": None if budget is None else Decimal(str(budget)),
        "simulation_months": int(params.get("simulation_months", settings.simulation_months)),
        "thresholds": abc_xyz.Thresholds(
            a=float(params.get("abc_threshold_a", settings.abc_threshold_a)),
            b=float(params.get("abc_threshold_b", settings.abc_threshold_b)),
        ),
        "currency": settings.currency,
    }


# ─── Inputs ───────────────────────────────────────────────────────────


def _forecast_rates(forecast_run_id: int, ids: list[int]) -> dict[int, tuple[float, float]]:
    """{product id: (mean daily demand, daily sigma from the 80 % interval)}."""
    weekly: dict[int, list[tuple[float, float]]] = {}
    rows = Forecast.objects.filter(run_id=forecast_run_id, product_id__in=ids).values_list(
        "product_id", "predicted_qty", "lower", "upper"
    )
    for product_id, predicted, lower, upper in rows:
        weekly.setdefault(product_id, []).append(
            (float(predicted), (float(upper) - float(lower)) / (2 * Z_80))
        )
    return {
        product_id: (
            sum(value for value, _ in values) / (7 * len(values)),
            (sum(spread for _, spread in values) / len(values)) / math.sqrt(7),
        )
        for product_id, values in weekly.items()
    }


def _daily_series(start: date, end: date, ids: list[int]) -> dict[int, dict[date, int]]:
    frame = data.daily_demand(start, end, ids)
    series: dict[int, dict[date, int]] = {}
    for product_id, day, qty in frame[["product_id", "day", "qty"]].itertuples(
        index=False, name=None
    ):
        series.setdefault(int(product_id), {})[day] = int(qty)
    return series


def _std(values: list[int]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    return math.sqrt(sum((value - mean) ** 2 for value in values) / (len(values) - 1))


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


# ─── Batch ────────────────────────────────────────────────────────────


def _leads_known(
    delays: list[tuple[date, float]], days: list[date], declared: float
) -> list[tuple[float, float]]:
    """(L, sigma_L) known on each simulated day, measured on Mondays (and the first day)
    like the policy, from the delays received before that day."""
    leads: list[tuple[float, float]] = []
    current = (declared, 0.0)
    for offset, day in enumerate(days):
        if offset == 0 or day.weekday() == 0:
            mean, spread, _ = simulation.lead_time_known(delays, day, declared)
            current = (mean, spread)
        leads.append(current)
    return leads


def _batch_rows(
    run: AnalyticsRun, forecast_run_id: int, ids: list[int], today: date
) -> list[Recommendation]:
    settings = policy_settings(run)
    policy: replenishment.Policy = settings["policy"]
    months = settings["simulation_months"]
    yesterday = today - timedelta(days=1)
    sim_start = months_back(today, months)
    first_day = min(
        sim_start - timedelta(days=simulation.SPREAD_DAYS), today - timedelta(days=STD_DAYS)
    )

    products = data.replenishment_products(ids)
    rates = _forecast_rates(forecast_run_id, ids)
    classes = data.latest_classes()
    delays = data.lead_times(today)
    pending = data.pending_quantities(ids)
    series = _daily_series(first_day, yesterday, ids)
    start_stock = data.stock_before(sim_start, ids)
    usual = data.usual_order_quantities(ids, before=sim_start)
    # Walk-forward inputs of the simulation: nothing measured during the replayed months.
    past_classes = abc_xyz.abc_classes(
        data.consumption_values(sim_start - timedelta(days=365), sim_start - timedelta(days=1)),
        settings["thresholds"],
    )["abc_class"].to_dict()
    supplier_delays = data.supplier_delays(
        sorted({product["supplier_id"] for product in products}),
        sim_start - timedelta(days=simulation.LEAD_TIME_DAYS),
        yesterday,
    )

    rows: list[Recommendation] = []
    for product in products:
        product_id = product["product_id"]
        d, interval_std = rates.get(product_id, (0.0, 0.0))
        if d <= 0:
            continue
        demand = series.get(product_id, {})
        std_from = max(today - timedelta(days=STD_DAYS), product["created_on"])
        window = [demand.get(day, 0) for day in _days(std_from, yesterday)]
        sigma = _std(window) if len(window) >= MIN_STD_DAYS else interval_std
        measured = delays.get(product["supplier_id"])
        if measured is not None and measured[2] >= MIN_LEAD_TIME_SAMPLE:
            lead, lead_std, source = measured[0], measured[1], "HISTORY"
        else:
            lead, lead_std, source = float(product["declared_lead_time_days"]), 0.0, "DECLARED"
        result = replenishment.recommend(
            replenishment.ProductInput(
                product_id=product_id,
                reference=product["reference"],
                abc_class=classes.get(product_id, (None, None, None))[0],
                unit_price=product["unit_price"],
                on_hand=product["quantity"],
                pending_qty=pending.get(product_id, 0),
                avg_daily_demand=d,
                demand_std_daily=sigma,
                lead_time_mean_days=lead,
                lead_time_std_days=lead_std,
                lead_time_source=source,
            ),
            policy,
            today,
        )
        sim_from = max(sim_start, product["created_on"])
        days = _days(sim_from, yesterday)
        known = _days(
            max(sim_from - timedelta(days=simulation.SPREAD_DAYS), product["created_on"]), yesterday
        )
        history_delays = supplier_delays.get(product["supplier_id"], [])
        declared = float(product["declared_lead_time_days"])
        leads = _leads_known(history_delays, days, declared)
        past_class = past_classes.get(product_id, "C")
        past_z = replenishment.z_value(policy.service_level(past_class))
        triggers, quantities = simulation.rolling_policy(
            [demand.get(day, 0) for day in known],
            len(known) - len(days),
            simulation.RollingPolicy(
                z=past_z,
                ordering_cost=policy.ordering_cost,
                holding_cost=product["unit_price"] * policy.holding_rate,
            ),
            [day.weekday() for day in days],
            leads,
        )
        # The environment: deliveries take the delay the supplier really had meanwhile.
        during = [delay for received_on, delay in history_delays if received_on >= sim_from]
        real_lead = sum(during) / len(during) if during else (leads[0][0] if leads else declared)
        block = simulation.compare(
            days,
            [demand.get(day, 0) for day in days],
            months=months,
            start_stock=start_stock.get(product_id, 0),
            lead_days=max(round(real_lead), 1),
            reorder_point=triggers,
            order_qty=quantities,
            min_threshold=product["min_threshold"],
            current_qty=usual.get(product_id, max(result.eoq, 1)),
            unit_price=product["unit_price"],
            holding_rate=policy.holding_rate,
            ordering_cost=policy.ordering_cost,
        )
        block["lead_time_source"] = source
        block["z"] = result.z
        block["policy_abc_class"] = past_class
        block["policy_z"] = past_z
        block["sentence"] = simulation.sentence(block, settings["currency"])
        rows.append(
            Recommendation(
                run=run,
                product_id=product_id,
                avg_daily_demand=Decimal(f"{result.avg_daily_demand:.4f}"),
                demand_std_daily=Decimal(f"{result.demand_std_daily:.4f}"),
                lead_time_mean_days=Decimal(f"{result.lead_time_mean_days:.2f}"),
                lead_time_std_days=Decimal(f"{result.lead_time_std_days:.2f}"),
                service_level=Decimal(f"{result.service_level:.3f}"),
                on_hand=result.on_hand,
                pending_qty=result.pending_qty,
                inventory_position=result.inventory_position,
                days_of_cover=None
                if result.days_of_cover is None
                else Decimal(f"{result.days_of_cover:.1f}"),
                safety_stock=result.safety_stock,
                reorder_point=result.reorder_point,
                eoq=result.eoq,
                suggested_qty=result.suggested_qty,
                suggested_date=result.suggested_date,
                priority=result.priority,
                estimated_cost=result.estimated_cost,
                simulation=block,
                rationale=result.rationale,
            )
        )
    return rows


def run_replenishment(run: AnalyticsRun) -> dict[str, Any] | None:
    """Compute the next batch of recommendations of ``run``; the summary once done."""
    from apps.analytics.selectors import latest_run

    today = forecasts.as_of(run)
    progress = dict(run.summary.get("progress") or {})
    if not progress:
        source = latest_run(RunModule.FORECAST)
        progress = {
            "forecast_run_id": source.pk if source else None,
            "done": 0,
            "batches": 0,
            "peak_memory_mb": 0.0,
        }
    forecast_run_id = progress["forecast_run_id"]
    candidates: list[int] = []
    if forecast_run_id is not None:
        candidates = sorted(
            set(
                Forecast.objects.filter(
                    run_id=forecast_run_id, product__is_active=True
                ).values_list("product_id", flat=True)
            )
        )
    done = int(progress["done"])
    ids = candidates[done : done + BATCH_SIZE]
    if ids and forecast_run_id is not None:
        rows = _batch_rows(run, int(forecast_run_id), ids, today)
        progress.update(
            done=done + len(ids),
            total=len(candidates),
            batches=int(progress["batches"]) + 1,
            peak_memory_mb=max(float(progress["peak_memory_mb"]), forecasts.peak_memory_mb()),
        )
        with transaction.atomic():
            AnalyticsRun.objects.select_for_update().get(pk=run.pk)
            Recommendation.objects.filter(run=run, product_id__in=ids).delete()
            Recommendation.objects.bulk_create(rows)
            run.summary = {"progress": progress}
            AnalyticsRun.objects.filter(pk=run.pk).update(summary=run.summary)
    if done + len(ids) < len(candidates):
        return None
    progress.setdefault("total", len(candidates))
    return finish(run, today, progress)


# ─── Last batch: budget and summary ───────────────────────────────────


def _apply_budget(
    run: AnalyticsRun, today: date, settings: dict[str, Any]
) -> dict[str, Any] | None:
    budget: Decimal | None = settings["budget"]
    rows = list(Recommendation.objects.filter(run=run).select_related("product"))
    if budget is None:
        return None
    classes = data.latest_classes()
    outcome = replenishment.apply_budget(
        [
            replenishment.BudgetItem(
                product_id=row.product_id,  # pyright: ignore[reportAttributeAccessIssue]
                reference=row.product.reference,
                abc_class=classes.get(row.product_id, (None,))[0],  # pyright: ignore[reportAttributeAccessIssue]
                priority=row.priority,
                days_of_cover=None if row.days_of_cover is None else float(row.days_of_cover),
                lead_time_mean_days=float(row.lead_time_mean_days),
                estimated_cost=row.estimated_cost,
                suggested_date=row.suggested_date,
            )
            for row in rows
        ],
        budget,
        today,
        settings["currency"],
    )
    for row in rows:
        decision = outcome.decisions.get(row.product_id)  # pyright: ignore[reportAttributeAccessIssue]
        row.within_budget, row.budget_note = decision if decision else (None, "")
    Recommendation.objects.bulk_update(rows, ["within_budget", "budget_note"])
    return {
        "amount": f"{outcome.amount:.2f}",
        "used": f"{outcome.used:.2f}",
        "remaining": f"{outcome.remaining:.2f}",
        "excluded_count": outcome.excluded_count,
    }


def finish(run: AnalyticsRun, today: date, progress: dict[str, Any]) -> dict[str, Any]:
    settings = policy_settings(run)
    budget = _apply_budget(run, today, settings)
    rows = list(
        Recommendation.objects.filter(run=run).values(
            "priority", "suggested_date", "estimated_cost", "simulation"
        )
    )
    due = [row for row in rows if row["suggested_date"] <= today]
    counts = Counter(row["priority"] for row in rows)
    summary: dict[str, Any] = {
        "products": len(rows),
        "without_demand": int(progress.get("total", 0)) - len(rows),
        "forecast_run_id": progress.get("forecast_run_id"),
        "priorities": {priority: counts.get(priority, 0) for priority in Priority.values},
        "to_order": len(due),
        "to_order_cost": f"{sum((row['estimated_cost'] for row in due), Decimal(0)):.2f}",
        "budget": budget,
        "simulation": simulation.aggregate([row["simulation"] for row in rows]),
        "progress": progress,
    }
    summary["explanations"] = explanations(summary, settings["currency"])
    return summary


def _plural(count: int, noun: str) -> str:
    return f"{fr.number(count)}{fr.NBSP}{noun}{'' if count == 1 else 's'}"


def explanations(summary: dict[str, Any], currency: str = "MRU") -> list[str]:
    """The French sentences of a replenishment run."""
    if summary["forecast_run_id"] is None:
        return ["Aucune prévision réussie : lancez d'abord les prévisions."]
    priorities = summary["priorities"]
    lines = [
        f"{_plural(summary['products'], 'recommandation')} : {fr.number(priorities['HIGH'])} "
        f"en priorité haute, {fr.number(priorities['MEDIUM'])} moyenne, "
        f"{fr.number(priorities['LOW'])} basse.",
        f"{_plural(summary['to_order'], 'commande')} à passer dès aujourd'hui pour "
        f"{fr.money(Decimal(summary['to_order_cost']), currency)}.",
    ]
    if summary["without_demand"]:
        lines.append(
            f"{_plural(summary['without_demand'], 'produit')} sans demande prévue : rien à "
            "commander."
        )
    budget = summary.get("budget")
    if budget:
        line = (
            f"Budget de {fr.money(Decimal(budget['amount']), currency)} : "
            f"{fr.money(Decimal(budget['used']), currency)} retenus"
        )
        if budget["excluded_count"]:
            line += f", {_plural(budget['excluded_count'], 'commande')} hors budget"
        lines.append(f"{line}.")
    block = summary.get("simulation")
    if block:
        lines.append(simulation.sentence(block, currency))
    return lines


# ─── Decisions ────────────────────────────────────────────────────────


class RecommendationNotOpenError(DomainError):
    """A recommendation was already ordered or dismissed, or a newer run replaced it."""


@dataclass(frozen=True)
class OrderItem:
    recommendation_id: int
    quantity: int | None = None
    unit_cost: Decimal | None = None


def _stale_message(recommendation: Recommendation) -> str:
    return (
        f"La recommandation pour {recommendation.product.reference} a déjà été traitée ou "
        "n'est plus à jour. Aucune commande créée."
    )


def create_orders(
    *,
    items: list[OrderItem],
    user: Any,
    expected_at: date | None = None,
    notes: str = "",
    request: Request | None = None,
) -> list[PurchaseOrder]:
    """One ``PENDING`` order per main supplier, one line per recommendation; every
    recommendation becomes ``ORDERED``. All or nothing: a recommendation that is not
    open or not from the latest run (409), an archived product or supplier (409) or an
    invalid line (400) creates nothing."""
    from apps.analytics.selectors import latest_run

    ids = [item.recommendation_id for item in items]
    with transaction.atomic():
        locked = {
            rec.pk: rec
            for rec in Recommendation.objects.select_for_update(of=("self",))
            .select_related("product", "product__supplier")
            .filter(pk__in=ids)
            .order_by("pk")
        }
        missing = [str(pk) for pk in ids if pk not in locked]
        if missing:
            raise ValidationError(
                {"items": [f"Recommandation introuvable : {', '.join(missing)}."]}
            )
        current = latest_run(RunModule.REPLENISHMENT)
        for pk in sorted(ids):
            recommendation = locked[pk]
            if (
                recommendation.status != RecommendationStatus.OPEN
                or current is None
                or recommendation.run_id != current.pk  # pyright: ignore[reportAttributeAccessIssue]
            ):
                raise RecommendationNotOpenError(_stale_message(recommendation))

        by_supplier: dict[int, list[tuple[OrderItem, Recommendation]]] = {}
        for item in items:
            recommendation = locked[item.recommendation_id]
            by_supplier.setdefault(recommendation.product.supplier_id, []).append(  # pyright: ignore[reportAttributeAccessIssue]
                (item, recommendation)
            )
        orders: list[PurchaseOrder] = []
        now = timezone.now()
        for pairs in sorted(
            by_supplier.values(), key=lambda pairs: pairs[0][1].product.supplier.name
        ):
            supplier = pairs[0][1].product.supplier
            lines = [
                LineInput(
                    product=recommendation.product,
                    quantity=item.quantity or recommendation.suggested_qty,
                    unit_cost=item.unit_cost,
                    recommendation_id=recommendation.pk,
                )
                for item, recommendation in pairs
            ]
            order = create_purchase_order(
                supplier=supplier,
                lines=lines,
                user=user,
                expected_at=expected_at,
                notes=notes,
                request=request,
            )
            orders.append(order)
            for line_input, (_, recommendation) in zip(lines, pairs, strict=True):
                recommendation.status = RecommendationStatus.ORDERED
                recommendation.decided_by = user
                recommendation.decided_at = now
                recommendation.save(update_fields=["status", "decided_by", "decided_at"])
                record_audit(
                    actor=user,
                    action=AuditAction.RECOMMENDATION_ORDER,
                    target=recommendation,
                    changes={
                        "status": [RecommendationStatus.OPEN, RecommendationStatus.ORDERED],
                        "order": [None, order.number],
                        "quantity": [recommendation.suggested_qty, line_input.quantity],
                    },
                    request=request,
                )
    return orders


def dismiss(
    *, recommendation_id: int, reason: str, user: Any, request: Request | None = None
) -> Recommendation:
    """Mark an open recommendation ``DISMISSED`` with the user's reason (409 otherwise)."""
    with transaction.atomic():
        recommendation = (
            Recommendation.objects.select_for_update(of=("self",))
            .select_related("product")
            .get(pk=recommendation_id)
        )
        if recommendation.status != RecommendationStatus.OPEN:
            raise RecommendationNotOpenError(
                "Cette recommandation a déjà été traitée : elle ne peut plus être ignorée."
            )
        recommendation.status = RecommendationStatus.DISMISSED
        recommendation.decided_by = user
        recommendation.decided_at = timezone.now()
        recommendation.dismiss_reason = reason
        recommendation.save(update_fields=["status", "decided_by", "decided_at", "dismiss_reason"])
        record_audit(
            actor=user,
            action=AuditAction.RECOMMENDATION_DISMISS,
            target=recommendation,
            changes={
                "status": [RecommendationStatus.OPEN, RecommendationStatus.DISMISSED],
                "dismiss_reason": [None, reason],
            },
            request=request,
        )
    return recommendation
