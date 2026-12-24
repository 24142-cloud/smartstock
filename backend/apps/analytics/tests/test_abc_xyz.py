"""ABC/XYZ math on hand-made DataFrames with known answers (no database)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from apps.analytics.services import abc_xyz
from apps.analytics.services.abc_xyz import Thresholds

START, END = date(2025, 12, 1), date(2026, 11, 30)  # 12 complete months
MONTHS = [date(2025 + (11 + i) // 12, (11 + i) % 12 + 1, 10) for i in range(12)]


def products(*rows: tuple[int, float], created_on: date = date(2024, 1, 1)) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "product_id": pid,
                "reference": f"REF-{pid}",
                "name": f"Produit {pid}",
                "unit_price": price,
                "created_on": created_on,
            }
            for pid, price in rows
        ]
    )


def demand(rows: list[tuple[int, date, int]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=pd.Index(["product_id", "day", "qty"]))


def monthly(product_id: int, quantities: list[int]) -> list[tuple[int, date, int]]:
    return [(product_id, day, qty) for day, qty in zip(MONTHS, quantities, strict=True) if qty]


# ─── ABC ──────────────────────────────────────────────────────────────


def test_abc_on_five_products() -> None:
    """Values 500, 300, 100, 60, 40 (total 1 000): cumulative 50 %, 80 %, 90 %, 96 %, 100 %."""
    values = {1: 300.0, 2: 500.0, 3: 60.0, 4: 100.0, 5: 40.0}

    result = abc_xyz.abc_classes(values, Thresholds())

    assert result.index.tolist() == [2, 1, 4, 3, 5]
    assert result["cumulative_share"].tolist() == [0.5, 0.8, 0.9, 0.96, 1.0]
    assert result["value_share"].tolist() == [0.5, 0.3, 0.1, 0.06, 0.04]
    # ≤ 80 % → A (80 % exactly included), ≤ 95 % → B, the rest → C.
    assert result["abc_class"].tolist() == ["A", "A", "B", "C", "C"]


def test_abc_first_product_is_a_even_above_the_threshold() -> None:
    # 85 % alone is above 80 %, the largest product stays A; then 94 % → B, 100 % → C.
    result = abc_xyz.abc_classes({1: 850.0, 2: 90.0, 3: 60.0}, Thresholds())

    assert result["abc_class"].tolist() == ["A", "B", "C"]


def test_abc_without_value_is_c_and_ties_are_stable() -> None:
    result = abc_xyz.abc_classes({3: 0.0, 2: 100.0, 1: 100.0}, Thresholds())

    assert result.index.tolist() == [1, 2, 3]
    assert result.loc[3, "abc_class"] == "C"
    assert result.loc[3, "value_share"] == 0


def test_abc_with_no_consumption_at_all() -> None:
    result = abc_xyz.abc_classes({1: 0.0, 2: 0.0}, Thresholds())

    assert result["abc_class"].tolist() == ["C", "C"]
    assert result["cumulative_share"].tolist() == [0, 0]


def test_abc_thresholds_are_configurable() -> None:
    values = {1: 500.0, 2: 300.0, 3: 100.0, 4: 60.0, 5: 40.0}

    result = abc_xyz.abc_classes(values, Thresholds(a=0.5, b=0.9))

    assert result["abc_class"].tolist() == ["A", "B", "B", "C", "C"]


# ─── XYZ and the coefficient of variation ─────────────────────────────


@pytest.mark.parametrize(
    ("series", "cv", "expected"),
    [
        ([10] * 12, 0.0, "X"),
        # mean 10, std 5 → CV 0.5 exactly: still X.
        ([5, 15] * 6, 0.5, "X"),
        ([4, 16] * 6, 0.6, "Y"),
        # mean 10, std 10 → CV 1.0 exactly: still Y.
        ([0, 20] * 6, 1.0, "Y"),
        ([0, 0, 30] * 4, 1.4142, "Z"),
    ],
)
def test_xyz_thresholds(series: list[int], cv: float, expected: str) -> None:
    table = abc_xyz.monthly_demand(products((1, 1.0)), demand(monthly(1, series)), START, END)

    result = abc_xyz.xyz_classes(table, Thresholds())

    assert result.loc[1, "cv"] == pytest.approx(cv, abs=1e-4)
    assert result.loc[1, "xyz_class"] == expected


def test_product_without_demand_is_z_and_flagged() -> None:
    frame = abc_xyz.classify(
        products((1, 50.0), (2, 10.0)), demand(monthly(1, [5] * 12)), START, END
    )
    silent = frame.set_index("product_id").loc[2]

    assert silent["abc_class"] == "C"
    assert silent["xyz_class"] == "Z"
    assert pd.isna(silent["cv"])
    assert silent["demand_profile"] == "NO_DEMAND"
    assert "aucune demande" in silent["explanation"]


def test_months_before_creation_are_ignored() -> None:
    """Created in September: 3 months of 10 units → regular (X), not 9 empty months (Z)."""
    catalog = products((1, 1.0), created_on=date(2026, 9, 15))
    rows = monthly(1, [0] * 9 + [10, 10, 10])

    table = abc_xyz.monthly_demand(catalog, demand(rows), START, END)

    assert int(np.isnan(table.loc[1].to_numpy()).sum()) == 9
    assert abc_xyz.xyz_classes(table, Thresholds()).loc[1, "xyz_class"] == "X"


def test_demand_outside_the_period_is_ignored() -> None:
    rows = [(1, date(2025, 11, 30), 1000), (1, date(2026, 12, 1), 1000), (1, MONTHS[0], 7)]

    frame = abc_xyz.classify(products((1, 2.0)), demand(rows), START, END)

    assert frame.loc[0, "demand_qty"] == 7
    assert frame.loc[0, "consumption_value"] == 14.0


# ─── Syntetos-Boylan demand profiles ─────────────────────────────────


@pytest.mark.parametrize(
    ("weeks", "adi", "cv2", "profile"),
    [
        # Every week, same size: ADI 1, CV² 0.
        ([10, 10, 10, 10], 1.0, 0.0, "SMOOTH"),
        # Every week, sizes 1 and 9: CV² = (4 / 5)² = 0.64 ≥ 0.49.
        ([1, 9, 1, 9], 1.0, 0.64, "ERRATIC"),
        # One week in two (ADI 2 ≥ 1.32), same size.
        ([10, 0, 10, 0], 2.0, 0.0, "INTERMITTENT"),
        # One week in two, sizes 1 and 9.
        ([1, 0, 9, 0], 2.0, 0.64, "LUMPY"),
        ([0, 0, 0, 0], None, None, "NO_DEMAND"),
    ],
)
def test_demand_profiles(
    weeks: list[int], adi: float | None, cv2: float | None, profile: str
) -> None:
    assert abc_xyz.demand_profile(np.array(weeks, dtype=float)) == (adi, cv2, profile)


def test_adi_cutoff_is_strict() -> None:
    """ADI = 4 / 3 ≈ 1.333 is above the 1.32 cut-off: intermittent, not smooth."""
    assert abc_xyz.demand_profile(np.array([5, 5, 5, 0], dtype=float))[2] == "INTERMITTENT"


def test_weekly_buckets_start_with_the_period() -> None:
    rows = [(1, date(2025, 12, 1), 3), (1, date(2025, 12, 7), 2), (1, date(2025, 12, 8), 4)]

    table = abc_xyz.weekly_demand(products((1, 1.0)), demand(rows), START, END)

    assert table.loc[1, 0] == 5
    assert table.loc[1, 1] == 4
    assert table.shape[1] == 53  # 365 days: 52 blocks of 7 days and a last one of 1 day


# ─── Whole classification and summary ────────────────────────────────


def test_classify_returns_every_column_with_explanations() -> None:
    catalog = products((1, 100.0), (2, 10.0), (3, 1.0))
    rows = monthly(1, [10] * 12) + monthly(2, [0, 30] * 6) + monthly(3, [1] * 12)

    frame = abc_xyz.classify(catalog, demand(rows), START, END)

    assert frame.columns.tolist() == abc_xyz.RESULT_COLUMNS
    assert frame["product_id"].tolist() == [1, 2, 3]
    first = frame.iloc[0]
    assert first["abc_class"] == "A"
    assert first["xyz_class"] == "X"
    assert first["demand_profile"] == "INTERMITTENT"  # one week in about four
    assert first["explanation"].startswith("Classe A : ")
    assert "Classe X : demande mensuelle régulière" in first["explanation"]
    assert frame.iloc[1]["xyz_class"] == "Y"


def test_class_summary_sentences() -> None:
    """Values 8 400, 1 800, 600, 0 (total 10 800): cumulative 77,8 %, 94,4 %, 100 %."""
    catalog = products((1, 70.0), (2, 10.0), (3, 50.0), (4, 1.0))
    rows = monthly(1, [10] * 12) + monthly(2, [0, 30] * 6) + monthly(3, [1] * 12)
    frame = abc_xyz.classify(catalog, demand(rows), START, END)

    summary = abc_xyz.class_summary(frame)

    assert summary["products"] == 4
    assert summary["classes"] == {"A": 1, "B": 1, "C": 2, "X": 2, "Y": 1, "Z": 1}
    assert summary["cells"]["AX"] == 1
    assert summary["no_demand"] == 1
    assert summary["explanations"][0] == (
        "Classe A : 1\u00a0produit (25,0\u00a0%) représente 77,8\u00a0% de la valeur consommée."
    )


def test_classify_without_products() -> None:
    frame = abc_xyz.classify(products(), demand([]), START, END)

    assert frame.empty
    assert frame.columns.tolist() == abc_xyz.RESULT_COLUMNS
