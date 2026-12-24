"""Filters of movements and alerts (``endpoints.md`` § 7 and 9).

Several values are separated by commas (``?movement_type=IN,ADJUSTMENT``). Dates are
calendar days in the business time zone, both ends included.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

import django_filters as filters
from django import forms
from django.db.models import QuerySet
from django.utils import timezone

from apps.inventory.models import Alert, AlertType, MovementType, OutReason, StockMovement


class NumberInFilter(filters.BaseInFilter, filters.NumberFilter):
    pass


class CharInFilter(filters.BaseInFilter, filters.CharFilter):
    pass


def _start_of(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


class DateRangeForm(forms.Form):
    """Refuses a period that ends before it starts (400 on ``date_to``)."""

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        start, end = data.get("date_from"), data.get("date_to")
        if start and end and start > end:
            self.add_error("date_to", "La date de fin doit être après la date de début.")
        return data


class DateRangeFilterSet(filters.FilterSet):
    """``date_from`` / ``date_to`` on ``date_field``, whole days in local time."""

    class Meta:
        form = DateRangeForm

    date_field = "created_at"
    date_from = filters.DateFilter(method="filter_date_from", help_text="Depuis ce jour (inclus).")
    date_to = filters.DateFilter(method="filter_date_to", help_text="Jusqu'à ce jour (inclus).")

    def filter_date_from(self, queryset: QuerySet[Any], name: str, value: date) -> QuerySet[Any]:
        return queryset.filter(**{f"{self.date_field}__gte": _start_of(value)})

    def filter_date_to(self, queryset: QuerySet[Any], name: str, value: date) -> QuerySet[Any]:
        return queryset.filter(**{f"{self.date_field}__lt": _start_of(value + timedelta(days=1))})


class MovementFilter(DateRangeFilterSet):
    date_field = "occurred_at"
    movement_type = CharInFilter(
        help_text=f"Types : {', '.join(MovementType.values)} (séparés par des virgules)."
    )
    reason = CharInFilter(help_text=f"Motifs de sortie : {', '.join(OutReason.values)}.")
    product = NumberInFilter(help_text="Identifiants de produits.")
    category = NumberInFilter(
        field_name="product__category", help_text="Identifiants de catégories."
    )
    supplier = NumberInFilter(help_text="Identifiants de fournisseurs (entrées).")
    created_by = NumberInFilter(help_text="Identifiants des utilisateurs qui ont saisi.")

    class Meta(DateRangeFilterSet.Meta):
        model = StockMovement
        fields = ["movement_type", "reason", "product", "category", "supplier", "created_by"]


class AlertFilter(DateRangeFilterSet):
    status = filters.ChoiceFilter(
        choices=[("open", "Ouvertes"), ("resolved", "Résolues")],
        method="filter_status",
        help_text="`open` : en cours ; `resolved` : historique.",
    )
    type = CharInFilter(help_text=f"Types : {', '.join(AlertType.values)}.")
    product = NumberInFilter(help_text="Identifiants de produits.")
    category = NumberInFilter(
        field_name="product__category", help_text="Identifiants de catégories."
    )

    class Meta(DateRangeFilterSet.Meta):
        model = Alert
        fields = ["status", "type", "product", "category"]

    def filter_status(self, queryset: QuerySet[Alert], name: str, value: str) -> QuerySet[Alert]:
        return queryset.filter(resolved_at__isnull=value == "open")
