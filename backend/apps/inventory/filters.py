"""Filters of movements, purchase orders, supply history and alerts (``endpoints.md``
§ 5, 7, 8 and 9).

Several values are separated by commas (``?movement_type=IN,ADJUSTMENT``). Dates are
calendar days in the business time zone, both ends included.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

import django_filters as filters
from django import forms
from django.db.models import Exists, OuterRef, QuerySet
from django.utils import timezone

from apps.inventory.models import (
    OPEN_ORDER_STATUSES,
    Alert,
    AlertType,
    MovementType,
    OrderStatus,
    OutReason,
    PurchaseOrder,
    PurchaseOrderLine,
    StockMovement,
)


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
    purchase_order = NumberInFilter(
        field_name="purchase_order_line__order",
        help_text="Identifiants de commandes (entrées de leurs réceptions).",
    )

    class Meta(DateRangeFilterSet.Meta):
        model = StockMovement
        fields = [
            "movement_type",
            "reason",
            "product",
            "category",
            "supplier",
            "created_by",
            "purchase_order",
        ]


class PurchaseOrderFilter(DateRangeFilterSet):
    date_field = "ordered_at"
    status = CharInFilter(help_text=f"Statuts : {', '.join(OrderStatus.values)}.")
    supplier = NumberInFilter(help_text="Identifiants de fournisseurs.")
    product = NumberInFilter(
        method="filter_product", help_text="Commandes contenant l'un de ces produits."
    )
    overdue = filters.BooleanFilter(
        method="filter_overdue",
        help_text="`true` : en cours et livraison prévue dépassée ; `false` : les autres.",
    )

    class Meta(DateRangeFilterSet.Meta):
        model = PurchaseOrder
        fields = ["status", "supplier", "product", "overdue"]

    def filter_product(
        self, queryset: QuerySet[PurchaseOrder], name: str, value: list[int]
    ) -> QuerySet[PurchaseOrder]:
        lines = PurchaseOrderLine.objects.filter(order=OuterRef("pk"), product__in=value)
        return queryset.filter(Exists(lines))

    def filter_overdue(
        self, queryset: QuerySet[PurchaseOrder], name: str, value: bool
    ) -> QuerySet[PurchaseOrder]:
        late = {"status__in": OPEN_ORDER_STATUSES, "expected_at__lt": timezone.localdate()}
        return queryset.filter(**late) if value else queryset.exclude(**late)


class SupplyHistoryFilter(DateRangeFilterSet):
    date_field = "occurred_at"
    product = NumberInFilter(help_text="Identifiants de produits.")

    class Meta(DateRangeFilterSet.Meta):
        model = StockMovement
        fields = ["product"]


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
