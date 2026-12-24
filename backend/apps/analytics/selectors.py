"""Reads of the analytics results (``endpoints.md`` § 11.1 and 11.5)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Count, F, Prefetch, Q, QuerySet, Sum

from apps.analytics.models import (
    ATTENTION_CELLS,
    AnalyticsRun,
    ProductClassification,
    RunModule,
    RunStatus,
)
from apps.analytics.services.abc_xyz import ADVICE


def run_list() -> QuerySet[AnalyticsRun]:
    """Top-level runs with who triggered them and their steps."""
    return (
        AnalyticsRun.objects.filter(parent__isnull=True)
        .select_related("triggered_by")
        .prefetch_related(Prefetch("steps", queryset=AnalyticsRun.objects.order_by("pk")))
    )


def latest_run(module: str = RunModule.ABC_XYZ) -> AnalyticsRun | None:
    """The last successful run of ``module`` (a step of an ``ALL`` chain counts)."""
    return (
        AnalyticsRun.objects.filter(module=module, status=RunStatus.SUCCESS)
        .order_by("-finished_at", "-pk")
        .first()
    )


def classification_run(run_id: int | None) -> AnalyticsRun | None:
    """The ABC/XYZ run asked for (``?run=``), or the latest successful one."""
    if run_id is None:
        return latest_run()
    return AnalyticsRun.objects.filter(
        pk=run_id, module=RunModule.ABC_XYZ, status=RunStatus.SUCCESS
    ).first()


def classification_list() -> QuerySet[ProductClassification]:
    return ProductClassification.objects.select_related(
        "product", "product__category", "run"
    ).order_by("-consumption_value", "product__name")


def matrix(run: AnalyticsRun | None) -> dict[str, Any]:
    """The 9 cells of the matrix (always all of them), with count and share of value."""
    rows = {}
    total = Decimal("0")
    if run is not None:
        grouped = (
            ProductClassification.objects.filter(run=run)
            .values("abc_class", "xyz_class")
            .annotate(count=Count("pk"), value=Sum("consumption_value"))
        )
        rows = {(row["abc_class"], row["xyz_class"]): row for row in grouped}
        total = sum((row["value"] or Decimal("0") for row in rows.values()), Decimal("0"))
    cells = []
    for abc in "ABC":
        for xyz in "XYZ":
            row = rows.get((abc, xyz))
            value = (row["value"] or Decimal("0")) if row else Decimal("0")
            share = (value / total).quantize(Decimal("0.000001")) if total else Decimal("0")
            cells.append(
                {
                    "abc_class": abc,
                    "xyz_class": xyz,
                    "product_count": row["count"] if row else 0,
                    "consumption_value": value,
                    "value_share": share,
                    "needs_attention": f"{abc}{xyz}" in ATTENTION_CELLS,
                    "advice": ADVICE[f"{abc}{xyz}"],
                }
            )
    summary = run.summary if run is not None else {}
    return {
        "run_id": run.pk if run else None,
        "finished_at": run.finished_at if run else None,
        "period_start": summary.get("period_start"),
        "period_end": summary.get("period_end"),
        "total_value": total,
        "product_count": sum(cell["product_count"] for cell in cells),
        "explanations": summary.get("explanations", []),
        "cells": cells,
    }


def pareto(run: AnalyticsRun | None) -> dict[str, Any]:
    """Every product of the run, by consumption value (descending), with its share."""
    points: list[ProductClassification] = []
    total = Decimal("0")
    if run is not None:
        points = list(
            ProductClassification.objects.filter(run=run)
            .select_related("product")
            .order_by("-consumption_value", "product__name")
        )
        total = sum((point.consumption_value for point in points), Decimal("0"))
    parameters = run.parameters if run else {}
    return {
        "run_id": run.pk if run else None,
        "total_value": total,
        "threshold_a": parameters.get("abc_threshold_a"),
        "threshold_b": parameters.get("abc_threshold_b"),
        "points": points,
    }


def changed_q() -> Q:
    """Classifications whose cell differs from the previous run's (first runs excluded)."""
    return Q(previous_abc_class__isnull=False) & (
        ~Q(abc_class=F("previous_abc_class")) | ~Q(xyz_class=F("previous_xyz_class"))
    )
