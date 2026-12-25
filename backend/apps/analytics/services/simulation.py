"""Policy simulation: replay the real daily demand of the last months with two policies.

- **recommended**: when the inventory position falls to the reorder point, order the
  economic quantity (ROP, Q). Like the nightly analysis, (ROP, Q) is recomputed every
  Monday from what was known **that day** only (walk-forward): the mean demand of the
  last 28 days, its spread over the last 84, the supplier's delays of the orders received
  in the previous 12 months, and z from the ABC class computed on the 12 months before the
  simulated period — no value measured during the replayed months reaches the policy;
- **current**: when it falls to the product's static ``min_threshold``, order the
  quantity usually ordered for this product (median of its order lines placed before the
  simulated period, else Q).

Both start from the real stock of the first day, receive their orders after the delay
the supplier really had during the simulated period (the environment, not a policy
input), and lose the demand they cannot serve (no back orders). Compared: stock-out
days (the stock is nil at the end of the day, or demand was not served), fill rate
(served ÷ demand), average stock value, holding cost (value × holding rate, per day) and
ordering cost (orders × ordering cost). Pure functions, no ORM.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from apps.core import formatting as fr

DAYS_PER_YEAR = 365


@dataclass(frozen=True)
class Outcome:
    stock: list[int]
    demand: int
    served: int
    stockout_days: int
    orders: int
    avg_stock_value: float
    holding_cost: float
    ordering_cost: float

    @property
    def fill_rate(self) -> float:
        return 1.0 if self.demand == 0 else self.served / self.demand

    @property
    def total_cost(self) -> float:
        return self.holding_cost + self.ordering_cost

    def as_dict(self, trigger: int, order_qty: int) -> dict[str, Any]:
        return {
            "trigger": trigger,
            "order_qty": order_qty,
            "stockout_days": self.stockout_days,
            "fill_rate": f"{self.fill_rate:.3f}",
            "demand": self.demand,
            "served": self.served,
            "orders": self.orders,
            "avg_stock_value": f"{self.avg_stock_value:.2f}",
            "holding_cost": f"{self.holding_cost:.2f}",
            "ordering_cost": f"{self.ordering_cost:.2f}",
            "total_cost": f"{self.total_cost:.2f}",
        }


def simulate(
    demand: list[int],
    *,
    start_stock: int,
    lead_days: int,
    trigger: int | list[int],
    order_qty: int | list[int],
    unit_price: float,
    holding_rate: float,
    ordering_cost: float,
) -> Outcome:
    """Replay ``demand`` (one value per day) with a (trigger, quantity) policy, fixed or
    given for each day."""
    triggers = trigger if isinstance(trigger, list) else [trigger] * len(demand)
    quantities = order_qty if isinstance(order_qty, list) else [order_qty] * len(demand)
    stock = max(start_stock, 0)
    arrivals: dict[int, int] = defaultdict(int)
    on_order = 0
    levels: list[int] = []
    served_total = stockouts = orders = 0
    for day, wanted in enumerate(demand):
        received = arrivals.pop(day, 0)
        stock += received
        on_order -= received
        served = min(stock, wanted)
        stock -= served
        served_total += served
        if stock == 0 or served < wanted:
            stockouts += 1
        position = stock + on_order
        level, quantity = triggers[day], quantities[day]
        if quantity > 0 and position <= level:
            count = math.floor((level - position) / quantity) + 1
            arrivals[day + max(lead_days, 1)] += count * quantity
            on_order += count * quantity
            orders += count
        levels.append(stock)
    days = max(len(demand), 1)
    mean_stock = sum(levels) / days
    return Outcome(
        stock=levels,
        demand=sum(demand),
        served=served_total,
        stockout_days=stockouts,
        orders=orders,
        avg_stock_value=mean_stock * unit_price,
        holding_cost=sum(levels) * unit_price * holding_rate / DAYS_PER_YEAR,
        ordering_cost=orders * ordering_cost,
    )


#: Days behind the mean demand and its spread when the policy is recomputed.
MEAN_DAYS = 28
SPREAD_DAYS = 84


#: Delays behind the lead time known on a day, and the least orders that measure it.
LEAD_TIME_DAYS = 365
MIN_LEAD_TIME_SAMPLE = 3


def lead_time_known(
    delays: list[tuple[date, float]],
    day: date,
    declared: float,
    window_days: int = LEAD_TIME_DAYS,
    min_sample: int = MIN_LEAD_TIME_SAMPLE,
) -> tuple[float, float, str]:
    """(L, sigma_L, source) as known on ``day``: the delays (``(received on, days)``) of
    the orders received in the ``window_days`` before it — strictly before, so an order
    received that day or later is unknown — else the declared lead time with sigma_L = 0."""
    since = day - timedelta(days=window_days)
    values = [delay for received_on, delay in delays if since <= received_on < day]
    if len(values) < min_sample:
        return float(declared), 0.0, "DECLARED"
    mean = sum(values) / len(values)
    spread = math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))
    return mean, spread, "HISTORY"


@dataclass(frozen=True)
class RollingPolicy:
    """What the recomputation needs besides the demand and the lead times."""

    z: float
    ordering_cost: float
    holding_cost: float


def rolling_policy(
    history: list[int],
    first: int,
    policy: RollingPolicy,
    weekdays: list[int],
    leads: list[tuple[float, float]],
) -> tuple[list[int], list[int]]:
    """(reorder point, quantity) for each simulated day: ``history`` holds the demand of
    the days before the simulation then of the simulated days (from index ``first``);
    ``leads`` the (L, sigma_L) known on each simulated day. The policy is recomputed on
    the first day and every Monday (``weekdays[i] == 0``) from the days before it only."""
    from apps.analytics.services import replenishment

    triggers: list[int] = []
    quantities: list[int] = []
    level = quantity = 0
    for offset, weekday in enumerate(weekdays):
        index = first + offset
        if offset == 0 or weekday == 0:
            recent = history[max(0, index - MEAN_DAYS) : index]
            spread = history[max(0, index - SPREAD_DAYS) : index]
            d = sum(recent) / len(recent) if recent else 0.0
            mean = sum(spread) / len(spread) if spread else 0.0
            sigma = (
                math.sqrt(sum((v - mean) ** 2 for v in spread) / (len(spread) - 1))
                if len(spread) >= 2
                else 0.0
            )
            lead, lead_std = leads[offset]
            safety = replenishment.safety_stock(policy.z, d, sigma, lead, lead_std)
            level = math.ceil(replenishment.reorder_point(d, lead, safety))
            economic = replenishment.eoq(
                d * DAYS_PER_YEAR, policy.ordering_cost, policy.holding_cost
            )
            quantity = max(math.ceil(economic), 1) if d > 0 else 0
        triggers.append(level)
        quantities.append(quantity)
    return triggers, quantities


def compare(
    days: list[date],
    demand: list[int],
    *,
    months: int,
    start_stock: int,
    lead_days: int,
    reorder_point: int | list[int],
    order_qty: int | list[int],
    min_threshold: int,
    current_qty: int,
    unit_price: float,
    holding_rate: float,
    ordering_cost: float,
) -> dict[str, Any]:
    """The ``Recommendation.simulation`` block: both policies and the daily stock."""
    common = {
        "start_stock": start_stock,
        "lead_days": lead_days,
        "unit_price": unit_price,
        "holding_rate": holding_rate,
        "ordering_cost": ordering_cost,
    }
    recommended = simulate(demand, trigger=reorder_point, order_qty=order_qty, **common)
    current = simulate(demand, trigger=min_threshold, order_qty=current_qty, **common)
    return {
        "months": months,
        "start": days[0].isoformat() if days else None,
        "end": days[-1].isoformat() if days else None,
        "lead_days": lead_days,
        "start_stock": start_stock,
        "recommended": recommended.as_dict(
            reorder_point if isinstance(reorder_point, int) else reorder_point[-1],
            order_qty if isinstance(order_qty, int) else order_qty[-1],
        ),
        "current": current.as_dict(min_threshold, current_qty),
        "daily": [
            {"date": day.isoformat(), "recommended": rec, "current": cur}
            for day, rec, cur in zip(days, recommended.stock, current.stock, strict=True)
        ],
    }


# ─── Over every product ───────────────────────────────────────────────

POLICIES = ("recommended", "current")


def aggregate(simulations: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Totals of both policies over the products of a run (fill rate pooled over every
    unit demanded); ``None`` without any simulation."""
    blocks = [block for block in simulations if block.get("recommended")]
    if not blocks:
        return None
    out: dict[str, Any] = {"products": len(blocks), "months": blocks[0]["months"]}
    for policy in POLICIES:
        rows = [block[policy] for block in blocks]
        demand = sum(row["demand"] for row in rows)
        served = sum(row["served"] for row in rows)
        holding = sum(float(row["holding_cost"]) for row in rows)
        ordering = sum(float(row["ordering_cost"]) for row in rows)
        out[policy] = {
            "stockout_days": sum(row["stockout_days"] for row in rows),
            "fill_rate": f"{(served / demand if demand else 1.0):.3f}",
            "avg_stock_value": f"{sum(float(row['avg_stock_value']) for row in rows):.2f}",
            "holding_cost": f"{holding:.2f}",
            "ordering_cost": f"{ordering:.2f}",
            "total_cost": f"{holding + ordering:.2f}",
            "orders": sum(row["orders"] for row in rows),
        }
    out["fewer_stockouts"] = sum(
        1
        for block in blocks
        if block["recommended"]["stockout_days"] < block["current"]["stockout_days"]
    )
    return out


def sentence(block: dict[str, Any], currency: str = "MRU") -> str:
    """« Sur 6 mois, la politique recommandée aurait eu 0 jour de rupture contre 11 avec
    le seuil actuel (taux de service 99,6 % contre 93,1 %), pour un coût de … »."""
    rec, cur = block["recommended"], block["current"]

    def days(count: int) -> str:
        return f"{fr.number(count)}{fr.NBSP}jour{'' if count < 2 else 's'}"

    return (
        f"Sur {fr.number(block['months'])}{fr.NBSP}mois, la politique recommandée aurait eu "
        f"{days(rec['stockout_days'])} de rupture contre {fr.number(cur['stockout_days'])} avec "
        f"le seuil actuel (taux de service {fr.percent(float(rec['fill_rate']))} contre "
        f"{fr.percent(float(cur['fill_rate']))}), pour un coût de stockage et de commande de "
        f"{fr.money(float(rec['total_cost']), currency)} contre "
        f"{fr.money(float(cur['total_cost']), currency)}."
    )
