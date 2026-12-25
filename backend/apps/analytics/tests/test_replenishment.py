"""Replenishment formulas and the policy simulation, on hand-made values with known answers."""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.analytics.services import replenishment as rp
from apps.analytics.services import simulation

TODAY = date(2026, 12, 15)
POLICY = rp.Policy(ordering_cost=500, holding_rate=0.2)


def product(**overrides: object) -> rp.ProductInput:
    """d = 10 / day, sigma = 3, L = 4 ± 1 days, price 10 (H = 2 / unit / year), class B."""
    values: dict[str, object] = {
        "product_id": 1,
        "reference": "PRD-00001",
        "abc_class": "B",
        "unit_price": 10.0,
        "on_hand": 30,
        "pending_qty": 20,
        "avg_daily_demand": 10.0,
        "demand_std_daily": 3.0,
        "lead_time_mean_days": 4.0,
        "lead_time_std_days": 1.0,
    }
    values.update(overrides)
    return rp.ProductInput(**values)  # pyright: ignore[reportArgumentType]


# ─── Formulas ─────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("level", "z"), [(0.98, 2.05), (0.95, 1.65), (0.90, 1.28), (0.99, 2.33), (0.85, 1.04)]
)
def test_z_follows_the_service_level(level: float, z: float) -> None:
    assert rp.z_value(level) == z


def test_safety_stock_combines_demand_and_lead_time_variability() -> None:
    # 1,65 × √(4 × 3² + 10² × 1²) = 1,65 × √136
    assert rp.safety_stock(1.65, 10, 3, 4, 1) == pytest.approx(1.65 * math.sqrt(136))


def test_without_lead_time_variability_the_safety_stock_is_z_sigma_root_l() -> None:
    assert rp.safety_stock(1.65, 10, 3, 4, 0) == pytest.approx(1.65 * 3 * 2)


def test_reorder_point_is_lead_time_demand_plus_safety_stock() -> None:
    assert rp.reorder_point(10, 4, 19.24) == pytest.approx(59.24)


def test_eoq() -> None:
    # √(2 × 3 650 × 500 / 2) = √1 825 000
    assert rp.eoq(3650, 500, 2) == pytest.approx(math.sqrt(1_825_000))
    assert rp.eoq(0, 500, 2) == 0
    assert rp.eoq(3650, 500, 0) == 0


@pytest.mark.parametrize(
    ("cover", "expected"),
    [(None, "LOW"), (0, "HIGH"), (4, "HIGH"), (4.1, "MEDIUM"), (11, "MEDIUM"), (11.1, "LOW")],
)
def test_priority_from_days_of_cover(cover: float | None, expected: str) -> None:
    assert rp.priority(cover, 4) == expected


# ─── One product ──────────────────────────────────────────────────────


def test_a_position_under_the_reorder_point_orders_today() -> None:
    result = rp.recommend(product(), POLICY, TODAY)
    assert result.safety_stock == 20  # 19,24 rounded up
    assert result.reorder_point == 60  # 40 + 19,24 rounded up
    assert result.eoq == 1351  # 1 350,9 rounded up
    assert result.inventory_position == 50
    assert result.days_of_cover == pytest.approx(5)
    assert result.priority == "MEDIUM"  # 5 days of cover for a 4-day lead time + 7
    assert result.suggested_date == TODAY
    assert result.suggested_qty == 1351  # max(EOQ, ROP − position = 10)
    assert result.estimated_cost == Decimal("13510.00")
    assert result.rationale.startswith("Commander 1\u00a0351\u00a0unités dès aujourd'hui")


def test_the_gap_to_the_reorder_point_wins_over_a_smaller_eoq() -> None:
    # A dear product: H = 2 000 × 0,2 = 400, EOQ = √(2 × 3 650 × 500 / 400) = 95,5 → 96.
    result = rp.recommend(product(unit_price=2000.0, on_hand=0, pending_qty=0), POLICY, TODAY)
    assert result.eoq == 96
    assert result.suggested_qty == 96
    result = rp.recommend(
        product(unit_price=20000.0, on_hand=0, pending_qty=0), POLICY, TODAY
    )  # EOQ 31 < ROP − position = 60
    assert result.suggested_qty == 60
    assert result.priority == "HIGH"
    assert "dépasse la quantité économique" in result.rationale


def test_a_position_above_the_reorder_point_orders_when_it_reaches_it() -> None:
    result = rp.recommend(product(on_hand=100, pending_qty=0), POLICY, TODAY)
    # (100 − 60) / 10 = 4 days
    assert result.suggested_date == TODAY + timedelta(days=4)
    assert result.priority == "MEDIUM"
    result = rp.recommend(product(on_hand=200, pending_qty=0), POLICY, TODAY)
    assert result.suggested_date == TODAY + timedelta(days=14)
    assert result.priority == "LOW"
    assert "vers le 29/12/2026" in result.rationale


def test_the_abc_class_sets_the_service_level() -> None:
    a = rp.recommend(product(abc_class="A"), POLICY, TODAY)
    c = rp.recommend(product(abc_class="C"), POLICY, TODAY)
    unclassified = rp.recommend(product(abc_class=None), POLICY, TODAY)
    assert (a.service_level, a.z) == (0.98, 2.05)
    assert (c.service_level, c.z) == (0.90, 1.28)
    assert unclassified.service_level == 0.90
    assert a.safety_stock > c.safety_stock


# ─── Budget ───────────────────────────────────────────────────────────


def item(
    product_id: int, priority: str, cover: float, cost: str, **overrides: object
) -> rp.BudgetItem:
    values: dict[str, object] = {
        "product_id": product_id,
        "reference": f"PRD-{product_id:05d}",
        "abc_class": "B",
        "priority": priority,
        "days_of_cover": cover,
        "lead_time_mean_days": 5.0,
        "estimated_cost": Decimal(cost),
        "suggested_date": TODAY,
    }
    values.update(overrides)
    return rp.BudgetItem(**values)  # pyright: ignore[reportArgumentType]


def test_the_budget_goes_to_the_most_urgent_orders_first() -> None:
    items = [
        item(1, "LOW", 30, "400"),
        item(2, "HIGH", 4, "800"),
        item(3, "HIGH", 1, "500"),  # the shortest cover goes first
        item(4, "MEDIUM", 8, "300"),
        item(5, "LOW", 2, "900", suggested_date=TODAY + timedelta(days=3)),  # later
    ]
    outcome = rp.apply_budget(items, Decimal("1200"), TODAY)
    decisions = outcome.decisions
    assert decisions[3] == (True, "")
    assert decisions[2][0] is False  # 800 > the 700 left; the next ones still fit
    assert decisions[4] == (True, "")
    assert decisions[1] == (True, "")
    assert 5 not in decisions
    assert outcome.used == Decimal("1200")
    assert outcome.remaining == 0
    assert outcome.excluded_count == 1


def test_an_order_out_of_budget_says_why() -> None:
    outcome = rp.apply_budget(
        [item(1, "HIGH", 1, "800"), item(2, "HIGH", 2, "500")], Decimal("1000"), TODAY
    )
    within, note = outcome.decisions[2]
    assert within is False
    assert note == (
        "Hors budget : il restait 200,00\u00a0MRU pour un coût estimé de 500,00\u00a0MRU ; "
        "les commandes plus prioritaires ou plus urgentes passent d'abord."
    )


def test_ties_are_broken_by_abc_class() -> None:
    outcome = rp.apply_budget(
        [item(1, "HIGH", 2, "600", abc_class="C"), item(2, "HIGH", 2, "600", abc_class="A")],
        Decimal("700"),
        TODAY,
    )
    assert outcome.decisions[2] == (True, "")
    assert outcome.decisions[1][0] is False


# ─── Simulation ───────────────────────────────────────────────────────

SIM = {"unit_price": 10.0, "holding_rate": 0.365, "ordering_cost": 100.0}


def test_simulation_counts_stock_outs_fill_rate_and_costs() -> None:
    # 10 a day, 5 days of lead time. Threshold 20 (2 days of cover): every order arrives
    # 3 days late. ROP 60 covers the lead time.
    demand = [10] * 60
    current = simulation.simulate(
        demand, start_stock=100, lead_days=5, trigger=20, order_qty=100, **SIM
    )
    recommended = simulation.simulate(
        demand, start_stock=100, lead_days=5, trigger=60, order_qty=100, **SIM
    )
    assert recommended.stockout_days == 0
    assert recommended.fill_rate == 1
    assert current.stockout_days > 0
    assert current.fill_rate < 1
    assert current.served + (current.demand - current.served) == 600
    # Holding cost per day = stock × 10 × 0,365 / 365 = stock / 100.
    assert recommended.holding_cost == pytest.approx(sum(recommended.stock) / 100)
    assert recommended.ordering_cost == recommended.orders * 100
    assert recommended.avg_stock_value == pytest.approx(sum(recommended.stock) / 60 * 10)


def test_simulation_receives_orders_after_the_lead_time() -> None:
    outcome = simulation.simulate(
        [10] * 8, start_stock=30, lead_days=3, trigger=20, order_qty=50, **SIM
    )
    # Day 0 ends at 20 → order arrives on day 3; stock 10, 0, 0 (out) then +50.
    assert outcome.stock == [20, 10, 0, 40, 30, 20, 10, 0]
    assert outcome.orders == 2
    assert outcome.stockout_days == 2  # day 2 ends at 0, day 7 too


def test_a_rolling_policy_follows_the_demand_known_each_monday() -> None:
    history = [0] * 28 + [10] * 28
    weekdays = [(offset + 0) % 7 for offset in range(28)]  # starts on a Monday
    triggers, quantities = simulation.rolling_policy(
        history,
        28,
        simulation.RollingPolicy(z=1.65, ordering_cost=500, holding_cost=2),
        weekdays,
        [(4.0, 0.0)] * 28,
    )
    assert triggers[0] == 0  # nothing sold in the 28 days before the first day
    assert quantities[0] == 0
    assert triggers[7] > 0  # recomputed on the next Monday with 7 days of sales
    assert triggers[1:7] == [triggers[0]] * 6
    assert triggers[-1] >= triggers[7]


def test_compare_and_aggregate() -> None:
    days = [date(2026, 6, 1) + timedelta(days=offset) for offset in range(60)]
    block = simulation.compare(
        days,
        [10] * 60,
        months=2,
        start_stock=100,
        lead_days=5,
        reorder_point=60,
        order_qty=100,
        min_threshold=20,
        current_qty=100,
        **SIM,
    )
    assert block["recommended"]["stockout_days"] == 0
    assert block["current"]["stockout_days"] > 0
    assert len(block["daily"]) == 60
    assert block["daily"][0] == {"date": "2026-06-01", "recommended": 90, "current": 90}
    totals = simulation.aggregate([block, block])
    assert totals is not None
    assert totals["products"] == 2
    assert totals["recommended"]["stockout_days"] == 0
    assert totals["current"]["stockout_days"] == 2 * block["current"]["stockout_days"]
    assert totals["fewer_stockouts"] == 2
    assert simulation.aggregate([]) is None
    assert simulation.sentence(block).startswith(
        "Sur 2\u00a0mois, la politique recommandée aurait eu 0\u00a0jour de rupture contre"
    )


def test_the_lead_time_known_on_a_day_ignores_later_deliveries() -> None:
    delays = [
        (date(2026, 1, 5), 4.0),
        (date(2026, 2, 2), 6.0),
        (date(2026, 3, 2), 5.0),
        (date(2026, 6, 1), 30.0),  # received later: unknown on 01/04
    ]
    mean, spread, source = simulation.lead_time_known(delays, date(2026, 4, 1), declared=10)
    assert (mean, round(spread, 3), source) == (5.0, 1.0, "HISTORY")
    # The day itself is not known yet, and fewer than 3 orders fall back on the declaration.
    assert simulation.lead_time_known(delays, date(2026, 3, 2), declared=10) == (
        10.0,
        0.0,
        "DECLARED",
    )


def test_a_rolling_policy_uses_the_lead_time_known_each_monday() -> None:
    history = [10] * 56
    weekdays = [offset % 7 for offset in range(28)]
    short = [(2.0, 0.0)] * 7 + [(10.0, 0.0)] * 21
    triggers, _ = simulation.rolling_policy(
        history,
        28,
        simulation.RollingPolicy(z=1.65, ordering_cost=500, holding_cost=2),
        weekdays,
        short,
    )
    # ROP = d × L + SS with sigma = 0: 10 × 2 then 10 × 10 once the longer delay is known.
    assert triggers[0] == 20
    assert triggers[7] == 100
