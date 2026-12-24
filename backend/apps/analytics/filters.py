"""Filters of analytics runs and classifications (``endpoints.md`` § 11.1 and 11.5)."""

from __future__ import annotations

from typing import Any

import django_filters as filters
from django.db.models import Q, QuerySet

from apps.analytics.models import (
    ATTENTION_CELLS,
    AbcClass,
    AnalyticsRun,
    DemandProfile,
    ProductClassification,
    RunModule,
    RunStatus,
    XyzClass,
)
from apps.analytics.selectors import changed_q
from apps.inventory.filters import CharInFilter, DateRangeFilterSet, NumberInFilter

CELLS = [f"{abc}{xyz}" for abc in AbcClass.values for xyz in XyzClass.values]


class RunFilter(DateRangeFilterSet):
    date_field = "created_at"
    module = CharInFilter(help_text=f"Modules : {', '.join(RunModule.values)}.")
    status = CharInFilter(help_text=f"Statuts : {', '.join(RunStatus.values)}.")
    triggered_by = NumberInFilter(help_text="Identifiants des utilisateurs qui ont lancé.")
    scheduled = filters.BooleanFilter(
        field_name="triggered_by",
        lookup_expr="isnull",
        help_text="`true` : exécutions planifiées ou en ligne de commande (sans auteur).",
    )

    class Meta(DateRangeFilterSet.Meta):
        model = AnalyticsRun
        fields = ["module", "status", "triggered_by"]


class ClassificationFilter(filters.FilterSet):
    """``run`` is handled by the view (default: the latest successful run)."""

    abc_class = CharInFilter(help_text="Classes ABC : A, B, C.")
    xyz_class = CharInFilter(help_text="Classes XYZ : X, Y, Z.")
    cell = CharInFilter(method="filter_cell", help_text="Cellules, ex. `AZ,BZ`.")
    demand_profile = CharInFilter(help_text=f"Profils : {', '.join(DemandProfile.values)}.")
    needs_attention = filters.BooleanFilter(
        method="filter_needs_attention", help_text="`true` : cellules AY, AZ et BZ."
    )
    changed = filters.BooleanFilter(
        method="filter_changed", help_text="`true` : classe différente de l'exécution précédente."
    )
    category = NumberInFilter(field_name="product__category", help_text="Catégories.")
    product = NumberInFilter(help_text="Produits.")

    class Meta:
        model = ProductClassification
        fields = ["abc_class", "xyz_class", "demand_profile", "product"]

    def filter_cell(self, queryset: QuerySet[Any], name: str, value: list[str]) -> QuerySet[Any]:
        cells = [cell.upper() for cell in value if cell.upper() in CELLS]
        query = Q()
        for cell in cells:
            query |= Q(abc_class=cell[0], xyz_class=cell[1])
        return queryset.filter(query) if cells else queryset.none()

    def filter_needs_attention(
        self, queryset: QuerySet[Any], name: str, value: bool
    ) -> QuerySet[Any]:
        query = Q()
        for cell in ATTENTION_CELLS:
            query |= Q(abc_class=cell[0], xyz_class=cell[1])
        return queryset.filter(query) if value else queryset.exclude(query)

    def filter_changed(self, queryset: QuerySet[Any], name: str, value: bool) -> QuerySet[Any]:
        return queryset.filter(changed_q()) if value else queryset.exclude(changed_q())
