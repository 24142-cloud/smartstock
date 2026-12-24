"""Filters of the catalog lists (``endpoints.md`` § 4 to 6).

Lists show active objects unless ``is_active`` is given (``false`` = archived ones).
Several values are separated by commas (``?category=1,4``).
"""

from __future__ import annotations

from typing import Any

import django_filters as filters
from django.db.models import Q, QuerySet
from rest_framework.exceptions import ValidationError

from apps.catalog.models import Category, Product, StockStatus, Supplier
from apps.catalog.selectors import STOCK_STATUS_Q


class NumberInFilter(filters.BaseInFilter, filters.NumberFilter):
    pass


class CharInFilter(filters.BaseInFilter, filters.CharFilter):
    pass


class ActiveByDefaultFilterSet(filters.FilterSet):
    is_active = filters.BooleanFilter(
        help_text="`true` (par défaut) : objets actifs ; `false` : objets archivés."
    )

    def __init__(self, data: Any = None, *args: Any, **kwargs: Any) -> None:
        if data is not None and "is_active" not in data:
            data = data.copy()
            data["is_active"] = "true"
        super().__init__(data, *args, **kwargs)


class CategoryFilter(ActiveByDefaultFilterSet):
    class Meta:
        model = Category
        fields = ["is_active"]


class SupplierFilter(ActiveByDefaultFilterSet):
    class Meta:
        model = Supplier
        fields = ["is_active"]


class ProductFilter(ActiveByDefaultFilterSet):
    category = NumberInFilter(help_text="Identifiants de catégories, séparés par des virgules.")
    supplier = NumberInFilter(help_text="Identifiants de fournisseurs, séparés par des virgules.")
    stock_status = filters.CharFilter(
        method="filter_stock_status",
        help_text="État du stock : `ok`, `low`, `out` (plusieurs séparés par des virgules).",
    )
    abc_class = CharInFilter(
        help_text="Classe ABC de la dernière classification : A, B, C (séparées par des virgules)."
    )
    xyz_class = CharInFilter(
        help_text="Classe XYZ de la dernière classification : X, Y, Z (séparées par des virgules)."
    )

    class Meta:
        model = Product
        fields = ["category", "supplier", "stock_status", "is_active"]

    def filter_stock_status(
        self, queryset: QuerySet[Product], name: str, value: str
    ) -> QuerySet[Product]:
        statuses = {part.strip() for part in value.split(",") if part.strip()}
        unknown = statuses - set(StockStatus.values)
        if unknown:
            raise ValidationError(
                {"stock_status": ["Valeurs possibles : ok, low, out (séparées par des virgules)."]}
            )
        condition = Q()
        for status in statuses:
            condition |= STOCK_STATUS_Q[status]
        return queryset.filter(condition)
