"""The replenishment step and the decisions on its recommendations (database)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.analytics.models import (
    AnalyticsRun,
    Recommendation,
    RecommendationStatus,
    RunModule,
    RunStatus,
)
from apps.analytics.services import recommendations, runs
from apps.catalog.models import Product
from apps.core.exceptions import ArchivedObjectError
from apps.core.models import AuditAction, AuditLog, SystemSettings
from apps.inventory.models import OrderStatus, PurchaseOrder, PurchaseOrderLine
from apps.inventory.tests.helpers import order

pytestmark = pytest.mark.django_db


def recommendation(run: AnalyticsRun, product: Product) -> Recommendation:
    return Recommendation.objects.get(run=run, product=product)


# ─── The step ─────────────────────────────────────────────────────────


def test_every_product_with_expected_demand_gets_a_recommendation(
    replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    assert replenished.status == RunStatus.SUCCESS
    rice, oil, tea, _milk = stocked_catalog
    assert set(
        Recommendation.objects.filter(run=replenished).values_list("product", flat=True)
    ) == {
        rice.pk,
        oil.pk,
        tea.pk,
    }
    rec = recommendation(replenished, rice)
    # 20 a week = 2,857 a day; nothing in stock: order today, high priority.
    assert float(rec.avg_daily_demand) == pytest.approx(20 / 7, abs=0.01)
    assert rec.lead_time_mean_days == Decimal("7.00")  # declared: no received order yet
    assert rec.lead_time_std_days == 0
    assert rec.inventory_position == 0
    assert rec.priority == "HIGH"
    assert rec.suggested_date == timezone.localdate()
    assert rec.suggested_qty >= rec.reorder_point
    assert rec.estimated_cost == rec.suggested_qty * rice.unit_price
    assert rec.within_budget is None
    assert rec.rationale.startswith(f"Commander {rec.suggested_qty}")
    assert rec.simulation["recommended"]["trigger"] >= 0
    assert rec.simulation["months"] == 6
    summary = replenished.summary
    assert summary["products"] == 3
    assert summary["without_demand"] == 1
    assert summary["priorities"]["HIGH"] == 3
    assert summary["to_order"] == 3
    assert summary["simulation"]["products"] == 3
    assert summary["explanations"][0].startswith("3\u00a0recommandations")


def test_the_position_counts_what_remains_to_receive(stocked_catalog: list[Product]) -> None:
    rice = stocked_catalog[0]
    manager = UserFactory(role=Role.MANAGER)
    order(rice.supplier, [(rice, 500)], manager)
    runs.run_now(RunModule.FORECAST)
    run = runs.run_now(RunModule.REPLENISHMENT)
    rec = recommendation(run, rice)
    assert rec.pending_qty == 500
    assert rec.inventory_position == 500
    assert rec.priority == "LOW"  # 500 units last 175 days
    assert rec.suggested_date > timezone.localdate()


def test_the_lead_time_comes_from_the_received_orders(
    stocked_catalog: list[Product], suppliers: list[Any]
) -> None:
    manager = UserFactory(role=Role.MANAGER)
    now = timezone.now()
    for index, days in enumerate([4, 5, 6]):
        ordered = now - timedelta(days=60 + index * 10)
        PurchaseOrder.objects.create(
            number=f"CMD-2026-09{index}",
            supplier=suppliers[0],
            status=OrderStatus.RECEIVED,
            ordered_at=ordered,
            expected_at=(ordered + timedelta(days=5)).date(),
            received_at=ordered + timedelta(days=days),
            created_by=manager,
        )
    runs.run_now(RunModule.FORECAST)
    run = runs.run_now(RunModule.REPLENISHMENT)
    rec = recommendation(run, stocked_catalog[0])
    assert rec.lead_time_mean_days == Decimal("5.00")
    assert rec.lead_time_std_days == Decimal("1.00")
    assert rec.simulation["lead_time_source"] == "HISTORY"
    # The other supplier has no history: its declared 10 days.
    assert recommendation(run, stocked_catalog[2]).lead_time_mean_days == Decimal("10.00")


def test_the_simulation_learns_nothing_from_the_months_it_replays(
    stocked_catalog: list[Product], suppliers: list[Any]
) -> None:
    """Walk-forward: the current policy's quantity comes from the orders placed before the
    simulated period, its class from the 12 months before; the deliveries take the delay
    the supplier really had meanwhile."""
    rice = stocked_catalog[0]
    manager = UserFactory(role=Role.MANAGER)
    now = timezone.now()

    def received(number: str, days_ago: int, delay: int, quantity: int) -> None:
        ordered = now - timedelta(days=days_ago)
        purchase = PurchaseOrder.objects.create(
            number=number,
            supplier=suppliers[0],
            status=OrderStatus.RECEIVED,
            ordered_at=ordered,
            expected_at=(ordered + timedelta(days=delay)).date(),
            received_at=ordered + timedelta(days=delay),
            created_by=manager,
        )
        PurchaseOrderLine.objects.create(
            order=purchase,
            product=rice,
            quantity=quantity,
            quantity_received=quantity,
            unit_cost=rice.unit_price,
        )

    received("CMD-2026-0801", 200, 3, 77)  # before the 6 simulated months
    for index in range(3):  # during them: a much larger quantity, a longer delay
        received(f"CMD-2026-090{index}", 90 - index * 20, 12, 999)
    runs.run_now(RunModule.ABC_XYZ)
    runs.run_now(RunModule.FORECAST)
    block = recommendation(runs.run_now(RunModule.REPLENISHMENT), rice).simulation
    assert block["current"]["order_qty"] == 77
    assert block["lead_days"] == 12
    # 30 weeks of sales: rice already led the 12 months before the simulated period.
    assert block["policy_abc_class"] == "A"
    assert block["policy_z"] == pytest.approx(2.05, abs=0.01)


def test_the_step_runs_in_idempotent_batches(
    stocked_catalog: list[Product], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recommendations, "BATCH_SIZE", 2)
    runs.run_now(RunModule.ABC_XYZ)
    runs.run_now(RunModule.FORECAST)
    run = runs.trigger_run(module=RunModule.REPLENISHMENT, enqueue=False)
    assert runs.execute(run.pk) == run  # products remain: the same step is sent again
    run.refresh_from_db()
    assert run.summary["progress"]["done"] == 2
    first_ids = set(Recommendation.objects.filter(run=run).values_list("pk", flat=True))
    # The first batch delivered again (the worker died before acknowledging it).
    AnalyticsRun.objects.filter(pk=run.pk).update(
        summary={"progress": {**run.summary["progress"], "done": 0}}
    )
    assert runs.execute(run.pk) == run
    assert Recommendation.objects.filter(run=run).count() == 2
    assert not first_ids & set(Recommendation.objects.filter(run=run).values_list("pk", flat=True))
    assert runs.execute(run.pk) is None
    run.refresh_from_db()
    assert run.status == RunStatus.SUCCESS
    assert run.summary["progress"]["batches"] == 3
    assert Recommendation.objects.filter(run=run).count() == 3


def test_all_runs_the_replenishment_after_the_forecasts(stocked_catalog: list[Product]) -> None:
    run = runs.run_now(RunModule.ALL)
    assert run.status == RunStatus.SUCCESS
    step = run.steps.get(module=RunModule.REPLENISHMENT)  # pyright: ignore[reportAttributeAccessIssue]
    assert step.summary["products"] == 3
    assert "recommandations" in runs.summary_text(run)


def test_without_forecast_the_step_says_so(stocked_catalog: list[Product]) -> None:
    run = runs.run_now(RunModule.REPLENISHMENT)
    assert run.status == RunStatus.SUCCESS
    assert run.summary["products"] == 0
    assert run.summary["explanations"] == [
        "Aucune prévision réussie : lancez d'abord les prévisions."
    ]


def test_a_budget_keeps_the_most_urgent_orders(stocked_catalog: list[Product]) -> None:
    runs.run_now(RunModule.ABC_XYZ)
    runs.run_now(RunModule.FORECAST)
    unbounded = runs.run_now(RunModule.REPLENISHMENT)
    costs = sorted(
        Recommendation.objects.filter(run=unbounded).values_list("estimated_cost", flat=True)
    )
    settings = SystemSettings.load()
    settings.purchase_budget = costs[-1]  # room for the dearest order only, or the others
    settings.save()
    run = runs.run_now(RunModule.REPLENISHMENT)
    rows = Recommendation.objects.filter(run=run)
    kept = [row for row in rows if row.within_budget]
    left = [row for row in rows if row.within_budget is False]
    assert kept
    assert left
    assert sum(row.estimated_cost for row in kept) <= costs[-1]
    assert all(row.budget_note.startswith("Hors budget") for row in left)
    assert run.summary["budget"]["excluded_count"] == len(left)


# ─── Decisions ────────────────────────────────────────────────────────


def test_create_orders_makes_one_order_per_supplier(
    replenished: AnalyticsRun, stocked_catalog: list[Product], suppliers: list[Any]
) -> None:
    rice, oil, tea, _ = stocked_catalog
    manager = UserFactory(role=Role.MANAGER)
    recs = [recommendation(replenished, product) for product in (rice, oil, tea)]
    orders = recommendations.create_orders(
        items=[
            recommendations.OrderItem(recs[0].pk),
            recommendations.OrderItem(recs[1].pk, quantity=90, unit_cost=Decimal("8.50")),
            recommendations.OrderItem(recs[2].pk),
        ],
        user=manager,
    )
    assert [order.supplier for order in orders] == suppliers  # by supplier name
    assert all(order.status == OrderStatus.PENDING for order in orders)
    lines = PurchaseOrderLine.objects.filter(order__in=orders).order_by("pk")
    assert {line.recommendation_id: line.quantity for line in lines} == {  # pyright: ignore[reportAttributeAccessIssue]
        recs[0].pk: recs[0].suggested_qty,
        recs[1].pk: 90,
        recs[2].pk: recs[2].suggested_qty,
    }
    assert lines.get(recommendation=recs[1]).unit_cost == Decimal("8.50")
    for rec in recs:
        rec.refresh_from_db()
        assert rec.status == RecommendationStatus.ORDERED
        assert rec.decided_by == manager
        assert rec.decided_at is not None
    assert AuditLog.objects.filter(action=AuditAction.RECOMMENDATION_ORDER).count() == 3


def test_create_orders_is_all_or_nothing(
    replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    rice, oil, tea, _ = stocked_catalog
    manager = UserFactory(role=Role.MANAGER)
    dismissed = recommendation(replenished, tea)
    recommendations.dismiss(recommendation_id=dismissed.pk, reason="Fin de série", user=manager)
    items = [
        recommendations.OrderItem(recommendation(replenished, product).pk)
        for product in (rice, oil, tea)
    ]
    with pytest.raises(recommendations.RecommendationNotOpenError) as error:
        recommendations.create_orders(items=items, user=manager)
    assert error.value.message == (
        f"La recommandation pour {tea.reference} a déjà été traitée ou n'est plus à jour. "
        "Aucune commande créée."
    )
    assert PurchaseOrder.objects.count() == 0
    assert recommendation(replenished, rice).status == RecommendationStatus.OPEN


def test_a_recommendation_of_an_older_run_cannot_be_ordered(
    replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    old = recommendation(replenished, stocked_catalog[0])
    runs.run_now(RunModule.REPLENISHMENT)
    with pytest.raises(recommendations.RecommendationNotOpenError):
        recommendations.create_orders(
            items=[recommendations.OrderItem(old.pk)], user=UserFactory(role=Role.MANAGER)
        )


def test_an_archived_product_creates_nothing(
    replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    rice, oil, *_ = stocked_catalog
    Product.objects.filter(pk=oil.pk).update(is_active=False)
    with pytest.raises(ArchivedObjectError):
        recommendations.create_orders(
            items=[
                recommendations.OrderItem(recommendation(replenished, rice).pk),
                recommendations.OrderItem(recommendation(replenished, oil).pk),
            ],
            user=UserFactory(role=Role.MANAGER),
        )
    assert PurchaseOrder.objects.count() == 0
    assert recommendation(replenished, rice).status == RecommendationStatus.OPEN


def test_dismiss_keeps_the_reason_and_is_audited(
    replenished: AnalyticsRun, stocked_catalog: list[Product]
) -> None:
    manager = UserFactory(role=Role.MANAGER)
    rec = recommendation(replenished, stocked_catalog[0])
    recommendations.dismiss(recommendation_id=rec.pk, reason="Fournisseur en rupture", user=manager)
    rec.refresh_from_db()
    assert rec.status == RecommendationStatus.DISMISSED
    assert rec.dismiss_reason == "Fournisseur en rupture"
    assert rec.decided_by == manager
    log = AuditLog.objects.get(action=AuditAction.RECOMMENDATION_DISMISS)
    assert log.changes["dismiss_reason"] == [None, "Fournisseur en rupture"]
    with pytest.raises(recommendations.RecommendationNotOpenError):
        recommendations.dismiss(recommendation_id=rec.pk, reason="Encore", user=manager)


def test_months_back_keeps_the_day_or_takes_the_month_end() -> None:
    assert recommendations.months_back(date(2026, 8, 31), 6) == date(2026, 2, 28)
    assert recommendations.months_back(date(2026, 3, 15), 6) == date(2025, 9, 15)


def test_the_command_computes_the_recommendations(stocked_catalog: list[Product]) -> None:
    from io import StringIO

    from django.core.management import call_command

    runs.run_now(RunModule.FORECAST)
    out = StringIO()
    call_command("compute_replenishment", stdout=out)
    assert "3\u00a0recommandations" in out.getvalue()
