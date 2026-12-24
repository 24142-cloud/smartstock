"""Report builders on the hand-made shop of ``conftest.py``: every number is known."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from apps.reports import selectors
from apps.reports.data import Report

pytestmark = pytest.mark.django_db


def totals(report: Report) -> dict[str, Any]:
    return {total.key: total.value for total in report.totals}


def rows(report: Report, *keys: str) -> list[tuple[Any, ...]]:
    return [tuple(row[key] for key in keys) for row in report.table.rows]


# ─── État du stock ────────────────────────────────────────────────────


def test_stock_state_rows_and_totals(shop: dict[str, Any]) -> None:
    report = selectors.stock_state()

    assert report.period is None
    assert report.filters == []
    assert rows(report, "reference", "category", "quantity", "value", "status") == [
        ("ALI-001", "Épicerie", 13, Decimal("1300.00"), "ok"),
        ("MEN-001", "Ménage", 2, Decimal("100.00"), "low"),
        ("MEN-002", "Ménage", 8, Decimal("160.00"), "ok"),
        ("MEN-003", "Ménage", 0, Decimal("0.00"), "out"),
    ]
    assert totals(report) == {
        "products": 4,
        "stock_value": Decimal("1560.00"),
        "out_of_stock": 1,
        "low_stock": 1,
    }
    categories = report.sections[0].rows
    assert [
        (g["category"], g["products"], g["value"], g["share"], g["out"], g["low"])
        for g in categories
    ] == [
        ("Épicerie", 1, Decimal("1300.00"), Decimal("0.8333"), 0, 0),
        ("Ménage", 3, Decimal("260.00"), Decimal("0.1667"), 1, 1),
    ]
    assert report.charts[0].labels == ["Épicerie", "Ménage"]


def test_stock_state_filters(shop: dict[str, Any]) -> None:
    by_status = selectors.stock_state(statuses=["low", "out"])
    by_category = selectors.stock_state(categories=[shop["grocery"]])

    assert rows(by_status, "reference") == [("MEN-001",), ("MEN-003",)]
    assert [(f.label, f.value) for f in by_status.filters] == [("États", "Stock faible, Rupture")]
    assert rows(by_category, "reference") == [("ALI-001",)]
    assert by_category.filters[0].value == "Épicerie"


def test_stock_state_of_an_empty_shop(db: None) -> None:
    report = selectors.stock_state()

    assert report.table.rows == []
    assert totals(report)["stock_value"] == Decimal("0.00")
    assert report.charts == []


# ─── Performance des produits ─────────────────────────────────────────


def test_product_performance(shop: dict[str, Any]) -> None:
    report = selectors.product_performance(date_from=date(2026, 12, 8), date_to=date(2026, 12, 16))

    assert report.period == (date(2026, 12, 8), date(2026, 12, 16))
    keys = ("reference", "demand_qty", "demand_value", "average_stock", "turnover", "quantity",
            "cover_days", "stockout_days")  # fmt: skip
    assert rows(report, *keys) == [
        # 40 for six days, then 15, 12, 13: 280 / 9 days; demand 25 (the loss is not demand).
        ("ALI-001", 25, Decimal("2500.00"), Decimal("31.1"), Decimal("0.8"), 13, 4, 0),
        # 20 for six days, then 2: 126 / 9; 18 used, 2 a day → 1 day of cover.
        ("MEN-001", 18, Decimal("900.00"), Decimal("14.0"), Decimal("1.3"), 2, 1, 0),
        # Created on 10/12: 7 days, all at zero at some point.
        ("MEN-003", 5, Decimal("50.00"), Decimal("0.0"), None, 0, 0, 7),
        ("MEN-002", 0, Decimal("0.00"), Decimal("8.0"), Decimal("0.0"), 8, None, 0),
    ]
    assert totals(report) == {
        "products": 4,
        "demand_qty": 48,
        "demand_value": Decimal("3450.00"),
        "products_with_stockouts": 1,
        "products_without_demand": 1,
    }
    assert [(g["category"], g["demand_value"], g["share"]) for g in report.sections[0].rows] == [
        ("Épicerie", Decimal("2500.00"), Decimal("0.7246")),
        ("Ménage", Decimal("950.00"), Decimal("0.2754")),
    ]
    weekly, top = report.charts
    assert weekly.title == "Demande par jour (valeur)"
    assert weekly.labels[0] == "08/12"
    assert dict(zip(weekly.labels, weekly.series[0].values, strict=True))["14/12"] == 3400.0
    assert top.labels == ["Riz", "Huile", "Sucre"]


def test_product_performance_by_category(shop: dict[str, Any]) -> None:
    report = selectors.product_performance(
        date_from=date(2026, 12, 8), date_to=date(2026, 12, 16), categories=[shop["grocery"]]
    )

    assert rows(report, "reference") == [("ALI-001",)]


def test_performance_buckets_follow_the_period_length() -> None:
    assert selectors.buckets(date(2026, 12, 1), date(2026, 12, 31)).granularity == "day"
    weeks = selectors.buckets(date(2026, 9, 1), date(2026, 12, 16))
    months = selectors.buckets(date(2025, 12, 17), date(2026, 12, 16))
    assert weeks.granularity == "week"
    assert weeks.starts[0] == date(2026, 8, 31)  # the Monday of the first week
    assert months.granularity == "month"
    assert [months.label(start) for start in months.starts[:2]] == ["déc. 25", "janv. 26"]


# ─── Historique des mouvements ────────────────────────────────────────


def test_movements_rows_and_totals(shop: dict[str, Any]) -> None:
    report = selectors.movements(date_from=date(2026, 12, 1), date_to=date(2026, 12, 16))

    assert report.table.total_rows == 9
    history = list(report.table.rows)
    assert [(r["reference"], r["movement_type"], r["quantity"]) for r in history][:3] == [
        ("ALI-001", "IN", 40),
        ("MEN-001", "IN", 20),
        ("MEN-002", "IN", 8),
    ]
    assert history[-1] | {"occurred_at": None} == {
        "occurred_at": None,
        "movement_type": "ADJUSTMENT",
        "reason": None,
        "reference": "ALI-001",
        "product": "Riz",
        "quantity": 1,
        "quantity_after": 13,
        "source": None,
        "created_by": shop["author"].get_full_name(),
        "comment": "Inventaire",
    }
    assert history[3]["source"] == "Sahel Distribution"
    assert totals(report) == {
        "movements": 9,
        "in_units": 73,
        "out_units": 51,
        "adjustment_units": 1,
        "out_value": Decimal("3750.00"),
    }
    by_type, by_reason = report.sections
    assert [(r["movement_type"], r["movements"], r["units"], r["value"]) for r in by_type.rows] == [
        ("IN", 3 + 1, 73, Decimal("5210.00")),
        ("OUT", 4, -51, Decimal("-3750.00")),
        ("ADJUSTMENT", 1, 1, Decimal("100.00")),
    ]
    assert [(r["reason"], r["units"], r["share"]) for r in by_reason.rows] == [
        ("SALE", 30, Decimal("0.5882")),
        ("INTERNAL_USE", 18, Decimal("0.3529")),
        ("LOSS", 3, Decimal("0.0588")),
    ]
    chart = report.charts[0]
    flows = dict(
        zip(chart.labels, zip(*(s.values for s in chart.series), strict=True), strict=True)
    )
    assert flows["01/12"] == (68, 0)
    assert flows["14/12"] == (0, 43)


def test_movements_filters(shop: dict[str, Any]) -> None:
    exits = selectors.movements(
        date_from=date(2026, 12, 1), date_to=date(2026, 12, 16), types=["OUT"], reasons=["SALE"]
    )
    rice = selectors.movements(
        date_from=date(2026, 12, 14), date_to=date(2026, 12, 16), products=[shop["rice"]]
    )

    assert [(r["reference"], r["quantity"]) for r in exits.table.rows] == [
        ("MEN-003", -5),
        ("ALI-001", -25),
    ]
    assert [(f.label, f.value) for f in exits.filters] == [("Types", "Sortie"), ("Motifs", "Vente")]
    assert [r["quantity"] for r in rice.table.rows] == [-25, -3, 1]


def test_movements_preview_keeps_the_first_rows(shop: dict[str, Any]) -> None:
    report = selectors.movements(date_from=date(2026, 12, 1), date_to=date(2026, 12, 16), limit=2)

    assert len(list(report.table.rows)) == 2
    assert report.table.total_rows == 9


def test_a_file_longer_than_allowed_is_refused_before_loading(shop: dict[str, Any]) -> None:
    with pytest.raises(selectors.TooManyRowsError) as error:
        selectors.movements(date_from=date(2026, 12, 1), date_to=date(2026, 12, 16), max_rows=8)

    assert (error.value.count, error.value.limit) == (9, 8)
