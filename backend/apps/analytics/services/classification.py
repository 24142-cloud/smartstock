"""The ABC/XYZ step of an analytics run: read the demand, classify, store, alert."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pandas as pd
from django.db import transaction

from apps.analytics.models import AnalyticsRun, ProductClassification, RunModule, RunStatus
from apps.analytics.services import abc_xyz, data
from apps.inventory.services import raise_class_change_alert


def _decimal(value: Any, places: int) -> Decimal | None:
    if value is None or pd.isna(value):
        return None
    return Decimal(str(round(float(value), places)))


def previous_classes(run: AnalyticsRun) -> dict[int, tuple[str, str]]:
    """Classes of the last successful ABC/XYZ run before ``run``: {product id: (abc, xyz)}."""
    previous = (
        AnalyticsRun.objects.filter(
            module=RunModule.ABC_XYZ, status=RunStatus.SUCCESS, pk__lt=run.pk
        )
        .order_by("-pk")
        .first()
    )
    if previous is None:
        return {}
    rows = ProductClassification.objects.filter(run=previous).values_list(
        "product_id", "abc_class", "xyz_class"
    )
    return {product_id: (abc, xyz) for product_id, abc, xyz in rows}


def run_abc_xyz(run: AnalyticsRun) -> dict[str, Any]:
    """Classify every active product for ``run`` and return the run summary.

    Idempotent: the run's own classifications are replaced, an open ``CLASS_CHANGE``
    alert is refreshed rather than duplicated.
    """
    parameters = run.parameters
    thresholds = abc_xyz.Thresholds(
        a=parameters["abc_threshold_a"],
        b=parameters["abc_threshold_b"],
        x=parameters["xyz_threshold_x"],
        y=parameters["xyz_threshold_y"],
    )
    as_of = date.fromisoformat(parameters["as_of"]) if parameters.get("as_of") else None
    start, end = data.complete_months(parameters["classification_months"], as_of)
    products = data.active_products()
    result = abc_xyz.classify(products, data.daily_demand(start, end), start, end, thresholds)
    previous = previous_classes(run)
    names = dict(zip(products["product_id"], products["name"], strict=True))

    rows: list[ProductClassification] = []
    changes: list[tuple[int, str, str]] = []
    for record in result.to_dict("records"):
        product_id = int(record["product_id"])
        before = previous.get(product_id)
        cell = f"{record['abc_class']}{record['xyz_class']}"
        if before is not None and "".join(before) != cell:
            changes.append((product_id, "".join(before), cell))
        rows.append(
            ProductClassification(
                run=run,
                product_id=product_id,
                abc_class=record["abc_class"],
                xyz_class=record["xyz_class"],
                demand_profile=record["demand_profile"],
                demand_qty=int(record["demand_qty"]),
                consumption_value=_decimal(record["consumption_value"], 2),
                value_share=_decimal(record["value_share"], 6),
                cumulative_share=_decimal(record["cumulative_share"], 6),
                cv=_decimal(record["cv"], 4),
                adi=_decimal(record["adi"], 4),
                cv2=_decimal(record["cv2"], 4),
                previous_abc_class=before[0] if before else None,
                previous_xyz_class=before[1] if before else None,
                explanation=record["explanation"],
                period_start=start,
                period_end=end,
            )
        )

    alerts = 0
    with transaction.atomic():
        ProductClassification.objects.filter(run=run).delete()
        ProductClassification.objects.bulk_create(rows, batch_size=2000)
        for product_id, before, after in changes:
            if "A" not in (before[0], after[0]):
                continue
            raise_class_change_alert(
                product_id=product_id,
                message=f"{names[product_id]} passe de la classe {before} à {after}."[:255],
                context={"run_id": run.pk, "previous": before, "current": after},
            )
            alerts += 1

    summary = abc_xyz.class_summary(result, thresholds)
    summary.update(
        {
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "changed": len(changes),
            "class_change_alerts": alerts,
        }
    )
    return summary
