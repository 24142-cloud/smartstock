"""``dashboard/summary/``, ``dashboard/movements-chart/`` and ``dashboard/top-products/``
(``endpoints.md`` § 10) on a small shop whose every number is known by hand.

The shop, seen on Wednesday 16/12/2026 at 10:00 (Nouakchott):

========  =====  =====  =========  ====================================================
Product   Price  Seuil  Catégorie  History
========  =====  =====  =========  ====================================================
Riz       100    10     Épicerie   +40 (01/11), sold 25 (14/12), lost 3 (15/12), +1 adj.
Huile     50     5      Ménage     +20 (01/11), internal use 18 (14/12) → stock faible
Sel       20     2      Ménage     +8 (01/11), never requested
Sucre     10     3      Ménage     created 01/12: +5, sold 5 the same day → rupture
Archivé   450    20     Ménage     archived, ignored everywhere
========  =====  =====  =========  ====================================================

Two open orders: sugar expected 12/12 (late), salt expected 20/12.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest
import time_machine
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.catalog.models import Product
from apps.catalog.tests.factories import CategoryFactory, ProductFactory, SupplierFactory
from apps.inventory.tests.helpers import adjust, order, receive, sell

pytestmark = pytest.mark.django_db

SUMMARY = "/api/v1/dashboard/summary/"
CHART = "/api/v1/dashboard/movements-chart/"
TOP = "/api/v1/dashboard/top-products/"


def at(day: date, hour: int = 10) -> Any:
    tz = timezone.get_current_timezone()
    return time_machine.travel(
        datetime(day.year, day.month, day.day, hour, 0, tzinfo=tz), tick=False
    )


TODAY = date(2026, 12, 16)


@pytest.fixture
def shop(manager_user: User) -> Iterator[dict[str, Product]]:
    supplier = SupplierFactory(name="Sahel Distribution")
    SupplierFactory(name="Ancien fournisseur", is_active=False)
    grocery = CategoryFactory(name="Épicerie")
    household = CategoryFactory(name="Ménage")
    CategoryFactory(name="Catégorie archivée", is_active=False)

    def product(name: str, price: str, threshold: int, category: Any) -> Product:
        return ProductFactory(
            name=name,
            unit_price=Decimal(price),
            min_threshold=threshold,
            category=category,
            supplier=supplier,
        )

    with at(date(2026, 11, 1)):
        rice = product("Riz", "100", 10, grocery)
        oil = product("Huile", "50", 5, household)
        salt = product("Sel", "20", 2, household)
        ProductFactory(name="Archivé", is_active=False, category=household, supplier=supplier)
        receive(rice, 40, manager_user)
        receive(oil, 20, manager_user)
        receive(salt, 8, manager_user)
    with at(date(2026, 12, 1)):
        sugar = product("Sucre", "10", 3, household)
        receive(sugar, 5, manager_user)
        sell(sugar, 5, manager_user)
    with at(date(2026, 12, 8)):
        order(supplier, [(sugar, 10)], manager_user, expected_at=date(2026, 12, 12))
        order(supplier, [(salt, 10)], manager_user, expected_at=date(2026, 12, 20))
    with at(date(2026, 12, 14), 11):
        sell(rice, 25, manager_user)
        sell(oil, 18, manager_user, reason="INTERNAL_USE")
    with at(date(2026, 12, 15), 11):
        sell(rice, 3, manager_user, reason="LOSS")
    with at(TODAY, 9):
        adjust(rice, 1, manager_user)
    with at(TODAY):
        yield {"rice": rice, "oil": oil, "salt": salt, "sugar": sugar}


# ─── Permissions ──────────────────────────────────────────────────────


@pytest.mark.parametrize("url", [SUMMARY, CHART, TOP])
def test_every_role_reads_the_dashboard(
    url: str, admin_client: APIClient, manager_client: APIClient
) -> None:
    assert admin_client.get(url).status_code == 200
    assert manager_client.get(url).status_code == 200


@pytest.mark.parametrize("url", [SUMMARY, CHART, TOP])
def test_anonymous_and_inactive_users_are_refused(url: str) -> None:
    assert APIClient().get(url).status_code == 401
    inactive = APIClient()
    inactive.force_authenticate(UserFactory(is_active=False))
    assert inactive.get(url).status_code == 403


# ─── Summary ──────────────────────────────────────────────────────────


def test_summary_kpis(manager_client: APIClient, shop: dict[str, Product]) -> None:
    body = manager_client.get(SUMMARY).json()

    assert body["generated_at"] == "2026-12-16T10:00:00Z"
    assert body["kpis"] == {
        "active_products": 4,
        "products_added_this_month": 1,
        "categories": 2,
        "categories_with_open_alerts": 1,
        "suppliers": 1,
        "open_orders": 2,
        "late_orders": 1,
        # Riz 13 × 100 + Huile 2 × 50 + Sel 8 × 20.
        "stock_value": "1560.00",
        # On 16/11: Riz 40 × 100 + Huile 20 × 50 + Sel 8 × 20.
        "stock_value_30_days_ago": "5160.00",
        "out_of_stock": 1,
        "out_of_stock_on_order": 1,
        "low_stock": 1,
        "low_stock_on_order": 0,
    }


def test_summary_lists_what_to_process(manager_client: APIClient, shop: dict[str, Product]) -> None:
    body = manager_client.get(SUMMARY).json()
    alerts, orders = body["to_process"]["open_alerts"], body["to_process"]["due_orders"]

    assert alerts["count"] == 2
    # The stock-out comes first, although the low-stock alert is more recent.
    assert [(a["type"], a["product"]["name"]) for a in alerts["items"]] == [
        ("OUT_OF_STOCK", "Sucre"),
        ("LOW_STOCK", "Huile"),
    ]
    assert orders["count"] == 1
    [late] = orders["items"]
    assert late["expected_at"] == "2026-12-12"
    assert late["is_overdue"] is True
    assert late["total_qty"] == 10


def test_summary_lists_the_latest_operations(
    manager_client: APIClient, shop: dict[str, Product]
) -> None:
    recent = manager_client.get(SUMMARY).json()["recent_movements"]

    assert len(recent) == 9
    assert [(m["movement_type"], m["product"]["name"], m["quantity"]) for m in recent[:3]] == [
        ("ADJUSTMENT", "Riz", 1),
        ("OUT", "Riz", 3),
        ("OUT", "Huile", 18),
    ]


def test_summary_of_an_empty_shop(manager_client: APIClient) -> None:
    body = manager_client.get(SUMMARY).json()

    assert body["kpis"]["active_products"] == 0
    assert body["kpis"]["stock_value"] == "0.00"
    assert body["kpis"]["stock_value_30_days_ago"] == "0.00"
    assert body["to_process"]["open_alerts"] == {"count": 0, "items": []}
    assert body["recent_movements"] == []


def test_extreme_amounts_never_break_the_dashboard(
    manager_client: APIClient, manager_user: User
) -> None:
    # 2 billion units at the highest price: a 20-digit stock value.
    product = ProductFactory(unit_price=Decimal("9999999999.99"))
    receive(product, 2_000_000_000, manager_user)

    summary = manager_client.get(SUMMARY)
    chart = manager_client.get(CHART, {"period": "7d"})

    assert summary.status_code == chart.status_code == 200
    assert summary.json()["kpis"]["stock_value"] == "19999999999980000000.00"
    assert chart.json()["totals"]["in_value"] == "19999999999980000000.00"


def test_summary_query_count_does_not_grow(
    manager_client: APIClient, manager_user: User, shop: dict[str, Product]
) -> None:
    def queries() -> int:
        with CaptureQueriesContext(connection) as captured:
            assert manager_client.get(SUMMARY).status_code == 200
        return len(captured)

    before = queries()
    for _ in range(6):
        product = ProductFactory(min_threshold=50, supplier=shop["rice"].supplier)
        receive(product, 10, manager_user)
        order(product.supplier, [(product, 5)], manager_user, expected_at=TODAY)
    assert queries() == before


# ─── Movements chart ──────────────────────────────────────────────────


def test_chart_by_day_over_7_days(manager_client: APIClient, shop: dict[str, Product]) -> None:
    body = manager_client.get(CHART, {"period": "7d"}).json()

    assert body["period"] == "7d"
    assert body["granularity"] == "day"
    assert [p["date"] for p in body["points"]] == [f"2026-12-{d}" for d in range(10, 17)]
    by_date = {p["date"]: p for p in body["points"]}
    # Riz 25 + Huile 18 (sales and internal use); the loss of the 15th is an exit too.
    assert by_date["2026-12-14"] == {
        "date": "2026-12-14",
        "in_qty": 0,
        "out_qty": 43,
        "in_value": "0.00",
        "out_value": "3400.00",
    }
    assert by_date["2026-12-15"]["out_qty"] == 3
    # The adjustment of today is a correction, not a flow.
    assert by_date["2026-12-16"]["out_qty"] == by_date["2026-12-16"]["in_qty"] == 0
    assert body["totals"] == {
        "in_qty": 0,
        "out_qty": 46,
        "in_value": "0.00",
        "out_value": "3700.00",
    }
    assert body["previous_totals"]["out_qty"] == 0


def test_chart_compares_only_with_a_period_the_history_covers(
    manager_client: APIClient, shop: dict[str, Product]
) -> None:
    # The history starts on 01/11: the 7 days before 10/12 are covered, not the 30 days
    # before 17/11 nor the 12 months before January.
    week = manager_client.get(CHART, {"period": "7d"}).json()["previous_totals"]
    assert week == {"in_qty": 0, "out_qty": 0, "in_value": "0.00", "out_value": "0.00"}
    assert manager_client.get(CHART, {"period": "30d"}).json()["previous_totals"] is None
    assert manager_client.get(CHART, {"period": "12m"}).json()["previous_totals"] is None


def test_chart_defaults_to_30_days(manager_client: APIClient, shop: dict[str, Product]) -> None:
    body = manager_client.get(CHART).json()

    assert body["period"] == "30d"
    assert len(body["points"]) == 30
    assert body["points"][0]["date"] == "2026-11-17"
    assert body["totals"]["in_qty"] == 5  # the sugar of 01/12
    assert body["totals"]["out_qty"] == 51
    # 18/10 to 16/11 started before the history (01/11): no comparison.
    assert body["previous_totals"] is None


def test_chart_by_week_and_by_month(manager_client: APIClient, shop: dict[str, Product]) -> None:
    weeks = manager_client.get(CHART, {"period": "90d"}).json()
    months = manager_client.get(CHART, {"period": "12m"}).json()

    assert weeks["granularity"] == "week"
    assert len(weeks["points"]) == 13
    assert weeks["points"][0]["date"] == "2026-09-21"  # a Monday
    by_week = {p["date"]: (p["in_qty"], p["out_qty"]) for p in weeks["points"]}
    assert by_week["2026-10-26"] == (68, 0)  # Sunday 01/11 belongs to that week
    assert by_week["2026-11-30"] == (5, 5)
    assert by_week["2026-12-14"] == (0, 46)

    assert months["granularity"] == "month"
    assert [p["date"] for p in months["points"]][::11] == ["2026-01-01", "2026-12-01"]
    by_month = {p["date"]: (p["in_qty"], p["out_qty"]) for p in months["points"]}
    assert by_month["2026-11-01"] == (68, 0)
    assert by_month["2026-12-01"] == (5, 51)


def test_chart_refuses_an_unknown_period(manager_client: APIClient) -> None:
    response = manager_client.get(CHART, {"period": "1y"})

    assert response.status_code == 400
    assert response.json()["errors"]["period"] == ["Période inconnue : 7d, 30d, 90d ou 12m."]


# ─── Top products ─────────────────────────────────────────────────────


def test_most_requested_products(manager_client: APIClient, shop: dict[str, Product]) -> None:
    body = manager_client.get(TOP, {"order": "most", "days": 7}).json()

    # Demand = sales and internal use: the loss of rice does not count; salt has none.
    assert [(row["product"]["name"], row["demand_qty"]) for row in body] == [
        ("Riz", 25),
        ("Huile", 18),
    ]
    rice = body[0]
    assert rice["demand_value"] == "2500.00"
    assert rice["product"]["stock_status"] == "ok"
    assert rice["trend"] == [0, 0, 0, 0, 25, 0, 0]  # 10/12 → 16/12


def test_least_requested_products_keep_dormant_stock(
    manager_client: APIClient, shop: dict[str, Product]
) -> None:
    body = manager_client.get(TOP, {"order": "least", "days": 30, "limit": 3}).json()

    assert [(row["product"]["name"], row["demand_qty"]) for row in body] == [
        ("Sel", 0),
        ("Sucre", 5),
        ("Huile", 18),
    ]
    assert len(body[0]["trend"]) == 30


def test_top_products_trend_by_week_and_by_month(
    manager_client: APIClient, shop: dict[str, Product]
) -> None:
    weekly = manager_client.get(TOP, {"days": 90, "limit": 1}).json()
    monthly = manager_client.get(TOP, {"days": 365, "limit": 1}).json()

    # 18/09 → 16/12: 14 weeks from Monday 14/09; the sale of 14/12 is in the last one.
    assert len(weekly[0]["trend"]) == 14
    assert weekly[0]["trend"][-1] == 25
    # 17/12/2025 → 16/12/2026: 13 months, December 2025 first.
    assert len(monthly[0]["trend"]) == 13
    assert monthly[0]["trend"][-1] == 25


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"order": "best"}, "order"),
        ({"days": 0}, "days"),
        ({"days": 366}, "days"),
        ({"limit": 21}, "limit"),
    ],
)
def test_top_products_validates_its_parameters(
    manager_client: APIClient, params: dict[str, Any], field: str
) -> None:
    response = manager_client.get(TOP, params)

    assert response.status_code == 400
    assert field in response.json()["errors"]


def test_top_products_query_count_does_not_grow(
    manager_client: APIClient, manager_user: User, shop: dict[str, Product]
) -> None:
    def queries() -> int:
        with CaptureQueriesContext(connection) as captured:
            assert manager_client.get(TOP, {"limit": 20}).status_code == 200
        return len(captured)

    before = queries()
    for _ in range(5):
        product = ProductFactory()
        receive(product, 10, manager_user)
        sell(product, 2, manager_user)
    assert queries() == before == 2
