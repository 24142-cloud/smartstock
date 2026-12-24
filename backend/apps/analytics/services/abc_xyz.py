"""ABC/XYZ classification and Syntetos-Boylan demand profiles: pure functions.

- **ABC** (value): consumption value = demand quantity × unit price over the period.
  Products sorted by value, descending; cumulative share ≤ 80 % → A, ≤ 95 % → B, the rest
  → C (thresholds from ``SystemSettings``). The first product with a value is always A
  (even when it alone passes 80 %); a product without consumption is always C.
- **XYZ** (regularity): coefficient of variation (population standard deviation ÷ mean)
  of the **monthly** demand: CV ≤ 0.5 → X, ≤ 1.0 → Y, > 1.0 → Z. No demand at all → Z,
  flagged « aucune demande ». Months before the product existed are left out.
- **Demand profile** (Syntetos-Boylan, on **weekly** demand, the bucket forecasting uses):
  ADI = weeks ÷ weeks with demand, CV² = (std ÷ mean)² of the non-zero weeks;
  ADI < 1.32 and CV² < 0.49 → smooth, ADI < 1.32 → erratic, CV² < 0.49 → intermittent,
  otherwise lumpy.

Inputs and output are DataFrames; no ORM here (``apps.analytics.services.data``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from apps.core import formatting as fr

ADI_CUTOFF = 1.32
CV2_CUTOFF = 0.49
#: Shares are stored with 6 decimals; comparisons use the same precision.
SHARE_DECIMALS = 6

ADVICE = {
    "AX": "Commandes régulières et fréquentes, contrôle serré, stock de sécurité réduit.",
    "AY": "Suivi rapproché des prévisions, stock de sécurité ajusté aux variations de la demande.",
    "AZ": "Stock de sécurité plus élevé, surveillance rapprochée, revue hebdomadaire.",
    "BX": "Réapprovisionnement sur point de commande, contrôle périodique.",
    "BY": "Point de commande révisé chaque mois, stock de sécurité modéré.",
    "BZ": "Commandes au cas par cas, stock de sécurité renforcé, surveillance régulière.",
    "CX": "Commandes groupées et peu fréquentes, gestion simplifiée.",
    "CY": "Commandes groupées, stock minimal, revue trimestrielle.",
    "CZ": "Commande à la demande, stock réduit au minimum, déréférencement à envisager.",
}

RESULT_COLUMNS = [
    "product_id",
    "demand_qty",
    "consumption_value",
    "value_share",
    "cumulative_share",
    "abc_class",
    "cv",
    "xyz_class",
    "adi",
    "cv2",
    "demand_profile",
    "explanation",
]


@dataclass(frozen=True)
class Thresholds:
    """Cut-offs of the classes (``SystemSettings``)."""

    a: float = 0.80
    b: float = 0.95
    x: float = 0.50
    y: float = 1.00


def _ids(products: pd.DataFrame) -> list[int]:
    return [int(value) for value in products["product_id"].tolist()]


def _buckets(
    products: pd.DataFrame,
    demand: pd.DataFrame,
    start: date,
    end: date,
    bucket: Callable[[date], int],
) -> np.ndarray:
    """Demand per product (rows) and bucket (columns) over [start, end]; NaN for the
    buckets before the one in which the product was created."""
    ids = _ids(products)
    position = {product_id: row for row, product_id in enumerate(ids)}
    table = np.zeros((len(ids), bucket(end) + 1))
    for product_id, day, qty in demand[["product_id", "day", "qty"]].itertuples(
        index=False, name=None
    ):
        row = position.get(int(product_id))
        if row is not None and start <= day <= end:
            table[row, bucket(day)] += float(qty)
    for row, created_on in enumerate(products["created_on"].tolist()):
        first = bucket(max(created_on, start)) if created_on <= end else table.shape[1]
        table[row, :first] = np.nan
    return table


def monthly_demand(
    products: pd.DataFrame, demand: pd.DataFrame, start: date, end: date
) -> pd.DataFrame:
    """Demand per product and calendar month; NaN for the months before the product
    existed, 0 for a month without demand. Columns: « 2026-03 »…"""

    def month(day: date) -> int:
        return (day.year - start.year) * 12 + day.month - start.month

    table = _buckets(products, demand, start, end, month)
    labels = [str(period) for period in pd.period_range(start, end, freq="M")]
    return pd.DataFrame(table, index=pd.Index(_ids(products)), columns=pd.Index(labels))


def weekly_demand(
    products: pd.DataFrame, demand: pd.DataFrame, start: date, end: date
) -> pd.DataFrame:
    """Demand per product and 7-day block counted from ``start`` (the last block may be
    shorter); NaN for the blocks before the product existed."""

    def week(day: date) -> int:
        return (day - start).days // 7

    table = _buckets(products, demand, start, end, week)
    return pd.DataFrame(table, index=pd.Index(_ids(products)))


def abc_classes(values: Mapping[int, float], thresholds: Thresholds) -> pd.DataFrame:
    """ABC class from the consumption value per product (index = product id), sorted by
    value descending, then id (stable ties)."""
    pairs = sorted(
        ((int(product_id), float(value)) for product_id, value in values.items()),
        key=lambda pair: (-pair[1], pair[0]),
    )
    total = sum(value for _, value in pairs)
    rows: list[tuple[int, float, float, str]] = []
    running = 0.0
    for rank, (product_id, value) in enumerate(pairs):
        share = value / total if total > 0 else 0.0
        running += share
        cumulative = min(round(running, SHARE_DECIMALS), 1.0)
        if value <= 0:
            abc = "C"
        elif rank == 0 or cumulative <= thresholds.a:
            abc = "A"
        elif cumulative <= thresholds.b:
            abc = "B"
        else:
            abc = "C"
        rows.append((product_id, round(share, SHARE_DECIMALS), cumulative, abc))
    frame = pd.DataFrame(
        rows, columns=pd.Index(["product_id", "value_share", "cumulative_share", "abc_class"])
    )
    return frame.set_index("product_id")


def coefficient_of_variation(series: np.ndarray) -> float | None:
    """std ÷ mean of the observed values (NaN ignored); ``None`` without demand."""
    observed = series[~np.isnan(series)]
    if observed.size == 0 or float(observed.mean()) <= 0:
        return None
    return float(observed.std() / observed.mean())


def xyz_class(cv: float | None, thresholds: Thresholds) -> str:
    """X, Y or Z from a coefficient of variation (``None`` = no demand → Z)."""
    if cv is None or cv > thresholds.y:
        return "Z"
    return "X" if cv <= thresholds.x else "Y"


def xyz_classes(monthly: pd.DataFrame, thresholds: Thresholds) -> pd.DataFrame:
    """XYZ class from the coefficient of variation of the monthly demand."""
    rows = []
    for product_id, series in zip(monthly.index.tolist(), monthly.to_numpy(), strict=True):
        cv = coefficient_of_variation(series)
        rows.append(
            (int(product_id), None if cv is None else round(cv, 4), xyz_class(cv, thresholds))
        )
    frame = pd.DataFrame(rows, columns=pd.Index(["product_id", "cv", "xyz_class"]))
    return frame.set_index("product_id")


def demand_profile(series: np.ndarray) -> tuple[float | None, float | None, str]:
    """(ADI, CV², profile) of one weekly series, NaN weeks ignored."""
    observed = series[~np.isnan(series)]
    positive = observed[observed > 0]
    if positive.size == 0:
        return None, None, "NO_DEMAND"
    adi = observed.size / positive.size
    cv2 = float((positive.std() / positive.mean()) ** 2)
    if adi < ADI_CUTOFF:
        profile = "SMOOTH" if cv2 < CV2_CUTOFF else "ERRATIC"
    else:
        profile = "INTERMITTENT" if cv2 < CV2_CUTOFF else "LUMPY"
    return round(adi, 4), round(cv2, 4), profile


def demand_profiles(weekly: pd.DataFrame) -> pd.DataFrame:
    """Syntetos-Boylan profile of every product from its weekly demand."""
    rows = [
        (int(product_id), *demand_profile(series))
        for product_id, series in zip(weekly.index.tolist(), weekly.to_numpy(), strict=True)
    ]
    frame = pd.DataFrame(rows, columns=pd.Index(["product_id", "adi", "cv2", "demand_profile"]))
    return frame.set_index("product_id")


def _missing(value: Any) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def explain(record: dict[str, Any], thresholds: Thresholds) -> str:
    """The French sentence shown next to a product's class."""
    share = fr.percent(record["value_share"])
    cumulative = fr.percent(record["cumulative_share"])
    a, b = fr.percent(thresholds.a, 0), fr.percent(thresholds.b, 0)
    if record["abc_class"] == "A":
        value = (
            f"Classe A : {share} de la valeur consommée ; avec les produits qui le précèdent, "
            f"{cumulative} du total (seuil {a})."
        )
    elif record["abc_class"] == "B":
        value = (
            f"Classe B : {share} de la valeur consommée ; part cumulée {cumulative} "
            f"(entre {a} et {b})."
        )
    elif record["consumption_value"] <= 0:
        value = "Classe C : aucune valeur consommée sur la période."
    else:
        value = (
            f"Classe C : {share} de la valeur consommée ; part cumulée {cumulative} "
            f"(au-delà de {b})."
        )

    cv = record["cv"]
    x, y = fr.number(thresholds.x, 2), fr.number(thresholds.y, 2)
    if _missing(cv):
        regularity = "Classe Z : aucune demande sur la période."
    elif record["xyz_class"] == "X":
        regularity = f"Classe X : demande mensuelle régulière (CV {fr.number(cv, 2)} ≤ {x})."
    elif record["xyz_class"] == "Y":
        regularity = (
            f"Classe Y : demande mensuelle variable (CV {fr.number(cv, 2)}, entre {x} et {y})."
        )
    else:
        regularity = f"Classe Z : demande mensuelle très irrégulière (CV {fr.number(cv, 2)} > {y})."
    return f"{value} {regularity}"


def classify(
    products: pd.DataFrame,
    demand: pd.DataFrame,
    start: date,
    end: date,
    thresholds: Thresholds | None = None,
) -> pd.DataFrame:
    """Classify every product of ``products`` (product_id, unit_price, created_on) from
    its ``demand`` (product_id, day, qty) between ``start`` and ``end``.

    One row per product, sorted by consumption value (descending)."""
    thresholds = thresholds or Thresholds()
    if products.empty:
        return pd.DataFrame(columns=pd.Index(RESULT_COLUMNS))

    ids = _ids(products)
    prices = dict(
        zip(ids, (float(price) for price in products["unit_price"].tolist()), strict=True)
    )
    quantities = dict.fromkeys(ids, 0)
    for product_id, day, qty in demand[["product_id", "day", "qty"]].itertuples(
        index=False, name=None
    ):
        if int(product_id) in quantities and start <= day <= end:
            quantities[int(product_id)] += int(qty)
    values = {
        product_id: round(quantities[product_id] * prices[product_id], 2) for product_id in ids
    }

    abc = abc_classes(values, thresholds)
    xyz = xyz_classes(monthly_demand(products, demand, start, end), thresholds)
    profiles = demand_profiles(weekly_demand(products, demand, start, end))

    records: list[dict[str, Any]] = []
    for product_id in abc.index.tolist():
        record: dict[str, Any] = {
            "product_id": int(product_id),
            "demand_qty": quantities[product_id],
            "consumption_value": values[product_id],
            **abc.loc[product_id].to_dict(),
            **xyz.loc[product_id].to_dict(),
            **profiles.loc[product_id].to_dict(),
        }
        for key in ("cv", "adi", "cv2"):
            if _missing(record[key]):
                record[key] = None
        record["explanation"] = explain(record, thresholds)
        records.append(record)
    return pd.DataFrame(records, columns=pd.Index(RESULT_COLUMNS))


def _products(count: int) -> str:
    noun = "produit" if count == 1 else "produits"
    return f"{fr.number(count)}{fr.NBSP}{noun}"


def class_summary(result: pd.DataFrame, thresholds: Thresholds | None = None) -> dict[str, Any]:
    """Counts per class and cell, and one French sentence per class, for the run summary:
    « Classe A : 14 produits (22,2 %) représentent 79,6 % de la valeur consommée. »"""
    thresholds = thresholds or Thresholds()
    records = result.to_dict("records")
    total = len(records)
    counts = {key: sum(1 for r in records if r["abc_class"] == key) for key in "ABC"}
    counts.update({key: sum(1 for r in records if r["xyz_class"] == key) for key in "XYZ"})
    cells = {
        f"{abc}{xyz}": sum(1 for r in records if r["abc_class"] == abc and r["xyz_class"] == xyz)
        for abc in "ABC"
        for xyz in "XYZ"
    }
    explanations: list[str] = []
    for key in "ABC":
        count = counts[key]
        value = sum(float(r["value_share"]) for r in records if r["abc_class"] == key)
        verb = "représente" if count == 1 else "représentent"
        explanations.append(
            f"Classe {key} : {_products(count)} ({fr.percent(count / total if total else 0)}) "
            f"{verb} {fr.percent(min(value, 1.0))} de la valeur consommée."
        )
    x, y = fr.number(thresholds.x, 2), fr.number(thresholds.y, 2)
    regularity = {
        "X": f"demande régulière (CV ≤ {x})",
        "Y": f"demande variable (CV entre {x} et {y})",
        "Z": f"demande très irrégulière ou nulle (CV > {y})",
    }
    explanations += [f"Classe {k} : {_products(counts[k])}, {regularity[k]}." for k in "XYZ"]
    return {
        "products": total,
        "classes": counts,
        "cells": cells,
        "no_demand": sum(1 for r in records if r["demand_profile"] == "NO_DEMAND"),
        "explanations": explanations,
    }
