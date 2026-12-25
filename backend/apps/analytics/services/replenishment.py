"""Replenishment policy per product: safety stock, reorder point, EOQ, suggested order.

Pure functions on plain values (no ORM): ``data.py`` gathers the inputs, the run step
(``services/recommendations.py``) stores the results.

With d = average daily demand expected by the forecasts, sigma = standard deviation of the
daily demand, L = mean lead time and sigma_L = its standard deviation (days):

- safety stock ``SS = z × √(L × sigma² + d² × sigma_L²)``, z from the service level of the ABC
  class (A 98 % → 2,05, B 95 % → 1,65, C 90 % → 1,28);
- reorder point ``ROP = d × L + SS``;
- inventory position = stock on hand + what remains to receive on open orders;
- ``EOQ = √(2 × D × S / H)``, D = annual demand, S = ordering cost,
  H = unit price × holding rate;
- position ≤ ROP: order ``max(EOQ, ROP − position)`` today; otherwise order the EOQ on the
  day the position should reach the reorder point, ``today + (position − ROP) / d``;
- priority from the days of cover (position / d): HIGH ≤ L, MEDIUM ≤ L + 7, else LOW.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from statistics import NormalDist

from apps.core import formatting as fr

#: The z values of the textbooks for the usual service levels; any other level uses the
#: inverse of the normal distribution (rounded to 2 decimals like these).
STANDARD_Z = {0.90: 1.28, 0.95: 1.65, 0.98: 2.05, 0.99: 2.33}
#: A product with no measurable lead time still waits a little for its goods.
MIN_LEAD_TIME_DAYS = 0.1
#: MEDIUM priority: the cover runs out within a week after the lead time.
MEDIUM_MARGIN_DAYS = 7
DAYS_PER_YEAR = 365

PRIORITY_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
ABC_RANK = {"A": 0, "B": 1, "C": 2}


@dataclass(frozen=True)
class Policy:
    """The costs and service levels a run uses (``SystemSettings`` at trigger time)."""

    ordering_cost: float
    holding_rate: float
    service_levels: dict[str, float] = field(
        default_factory=lambda: {"A": 0.98, "B": 0.95, "C": 0.90}
    )

    def service_level(self, abc_class: str | None) -> float:
        """The target of the product's ABC class; an unclassified product counts as C."""
        return self.service_levels.get(abc_class or "C", self.service_levels["C"])


@dataclass(frozen=True)
class ProductInput:
    product_id: int
    reference: str
    abc_class: str | None
    unit_price: float
    on_hand: int
    pending_qty: int
    avg_daily_demand: float
    demand_std_daily: float
    lead_time_mean_days: float
    lead_time_std_days: float
    lead_time_source: str = "DECLARED"


@dataclass(frozen=True)
class Result:
    product_id: int
    reference: str
    abc_class: str | None
    unit_price: float
    avg_daily_demand: float
    demand_std_daily: float
    lead_time_mean_days: float
    lead_time_std_days: float
    service_level: float
    z: float
    on_hand: int
    pending_qty: int
    inventory_position: int
    days_of_cover: float | None
    safety_stock: int
    reorder_point: int
    eoq: int
    suggested_qty: int
    suggested_date: date
    priority: str
    estimated_cost: Decimal
    rationale: str

    @property
    def order_now(self) -> bool:
        return self.inventory_position <= self.reorder_point


# ─── Formulas ─────────────────────────────────────────────────────────


def z_value(service_level: float) -> float:
    """z of the standard normal distribution for a one-sided service level."""
    rounded = round(service_level, 3)
    if rounded in STANDARD_Z:
        return STANDARD_Z[rounded]
    return round(NormalDist().inv_cdf(service_level), 2)


def safety_stock(z: float, d: float, sigma: float, lead: float, sigma_lead: float) -> float:
    """``z × √(L × sigma² + d² × sigma_L²)``: demand and lead-time variability during the lead
    time. With ``sigma_L = 0`` it is ``z × sigma × √L``."""
    return z * math.sqrt(lead * sigma**2 + d**2 * sigma_lead**2)


def reorder_point(d: float, lead: float, safety: float) -> float:
    """``d × L + SS``: the expected demand during the lead time plus the safety stock."""
    return d * lead + safety


def eoq(annual_demand: float, ordering_cost: float, holding_cost: float) -> float:
    """``√(2 × D × S / H)``; 0 when there is no demand or holding costs nothing."""
    if annual_demand <= 0 or holding_cost <= 0:
        return 0.0
    return math.sqrt(2 * annual_demand * ordering_cost / holding_cost)


def days_of_cover(position: int, d: float) -> float | None:
    """Days the inventory position lasts at the expected rate (``None`` without demand)."""
    if d <= 0:
        return None
    return max(position, 0) / d


def priority(cover: float | None, lead: float) -> str:
    """HIGH when the position does not cover the lead time, MEDIUM within a week more."""
    if cover is None:
        return "LOW"
    if cover <= lead:
        return "HIGH"
    if cover <= lead + MEDIUM_MARGIN_DAYS:
        return "MEDIUM"
    return "LOW"


# ─── One product ──────────────────────────────────────────────────────


def _units(count: int) -> str:
    return f"{fr.number(count)}{fr.NBSP}unité{'' if count == 1 else 's'}"


def _days(value: float) -> str:
    return f"{fr.number(value, 1)}{fr.NBSP}jour{'' if value < 2 else 's'}"


def rationale(result: Result, today: date) -> str:
    """The French explanation shown next to the recommendation."""
    position = (
        f"la position de stock ({_units(result.inventory_position)}, commandes en cours comprises)"
    )
    lead = _days(result.lead_time_mean_days)
    if result.order_now:
        cover = (
            "est épuisée"
            if result.days_of_cover is None or result.days_of_cover == 0
            else f"ne couvre que {_days(result.days_of_cover)}"
        )
        first = (
            f"Commander {_units(result.suggested_qty)} dès aujourd'hui : {position} est "
            f"passée sous le point de commande ({fr.number(result.reorder_point)}) et "
            f"{cover} pour un délai de livraison moyen de {lead}."
        )
    else:
        wait = (result.suggested_date - today).days
        first = (
            f"Commander {_units(result.suggested_qty)} vers le {fr.day(result.suggested_date)} : "
            f"{position} atteindra le point de commande ({fr.number(result.reorder_point)}) "
            f"dans {fr.number(wait)}{fr.NBSP}jour{'' if wait < 2 else 's'} au rythme prévu de "
            f"{fr.number(result.avg_daily_demand, 1)}{fr.NBSP}par jour."
        )
    gap = result.reorder_point - result.inventory_position
    if result.order_now and gap > result.eoq:
        second = (
            f"La quantité remonte la position au point de commande ; elle dépasse la quantité "
            f"économique ({fr.number(result.eoq)})."
        )
    else:
        second = (
            "La quantité est la quantité économique (EOQ), qui équilibre le coût des commandes "
            "et celui du stockage."
        )
    safety = (
        f"Stock de sécurité de {_units(result.safety_stock)} pour un taux de service de "
        f"{fr.percent(result.service_level)} (classe {result.abc_class or 'C'})."
    )
    return f"{first} {second} {safety}"


def recommend(product: ProductInput, policy: Policy, today: date) -> Result:
    """The policy and the suggested order of one product (``avg_daily_demand > 0``)."""
    d = product.avg_daily_demand
    lead = max(product.lead_time_mean_days, MIN_LEAD_TIME_DAYS)
    level = policy.service_level(product.abc_class)
    z = z_value(level)
    safety = safety_stock(z, d, product.demand_std_daily, lead, product.lead_time_std_days)
    rop = reorder_point(d, lead, safety)
    position = product.on_hand + product.pending_qty
    economic = math.ceil(
        eoq(d * DAYS_PER_YEAR, policy.ordering_cost, product.unit_price * policy.holding_rate)
    )
    safety_units, rop_units = math.ceil(safety), math.ceil(rop)
    if position <= rop_units:
        quantity = max(economic, rop_units - position, 1)
        suggested = today
    else:
        quantity = max(economic, 1)
        suggested = today + timedelta(days=math.floor((position - rop_units) / d))
    cover = days_of_cover(position, d)
    result = Result(
        product_id=product.product_id,
        reference=product.reference,
        abc_class=product.abc_class,
        unit_price=product.unit_price,
        avg_daily_demand=d,
        demand_std_daily=product.demand_std_daily,
        lead_time_mean_days=lead,
        lead_time_std_days=product.lead_time_std_days,
        service_level=level,
        z=z,
        on_hand=product.on_hand,
        pending_qty=product.pending_qty,
        inventory_position=position,
        days_of_cover=cover,
        safety_stock=safety_units,
        reorder_point=rop_units,
        eoq=economic,
        suggested_qty=quantity,
        suggested_date=suggested,
        priority=priority(cover, lead),
        estimated_cost=(Decimal(quantity) * Decimal(str(product.unit_price))).quantize(
            Decimal("0.01")
        ),
        rationale="",
    )
    return replace(result, rationale=rationale(result, today))


# ─── Budget ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class BudgetItem:
    """What the budget choice needs of a recommendation."""

    product_id: int
    reference: str
    abc_class: str | None
    priority: str
    days_of_cover: float | None
    lead_time_mean_days: float
    estimated_cost: Decimal
    suggested_date: date


@dataclass(frozen=True)
class BudgetOutcome:
    #: {product id: (within budget, note)} for the orders to place now.
    decisions: dict[int, tuple[bool, str]]
    amount: Decimal
    used: Decimal
    excluded_count: int

    @property
    def remaining(self) -> Decimal:
        return self.amount - self.used


def budget_key(item: BudgetItem) -> tuple[int, float, int, str]:
    """Priority, then stock-out risk (cover ÷ lead time, lowest first), then ABC class."""
    cover = item.days_of_cover
    risk = math.inf if cover is None else cover / item.lead_time_mean_days
    return (
        PRIORITY_RANK[item.priority],
        risk,
        ABC_RANK.get(item.abc_class or "C", 2),
        item.reference,
    )


def apply_budget(
    items: list[BudgetItem], budget: Decimal, today: date, currency: str = "MRU"
) -> BudgetOutcome:
    """Choose the orders to place now (suggested today or earlier) by priority, then
    stock-out risk, as long as each fits in what is left of the budget; the others are
    out of budget, with the reason. Later orders are not concerned."""
    remaining = budget
    decisions: dict[int, tuple[bool, str]] = {}
    excluded = 0
    for item in sorted((i for i in items if i.suggested_date <= today), key=budget_key):
        if item.estimated_cost <= remaining:
            remaining -= item.estimated_cost
            decisions[item.product_id] = (True, "")
            continue
        excluded += 1
        decisions[item.product_id] = (
            False,
            f"Hors budget : il restait {fr.money(remaining, currency)} pour un coût estimé de "
            f"{fr.money(item.estimated_cost, currency)} ; les commandes plus prioritaires ou "
            f"plus urgentes passent d'abord.",
        )
    return BudgetOutcome(
        decisions=decisions, amount=budget, used=budget - remaining, excluded_count=excluded
    )
