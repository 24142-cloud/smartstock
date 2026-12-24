"""Query validation and the JSON shape of the reports (``endpoints.md`` § 12)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import Model
from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import User
from apps.catalog.models import Category, Product, StockStatus, Supplier
from apps.core import formatting as fr
from apps.inventory.models import MovementType, OutReason, StockMovement
from apps.reports.data import Kind, Report, Table, Value

#: Longest period a report covers (cahier §7 performance: files stay synchronous).
MAX_YEARS = 3
DEFAULT_PERFORMANCE_DAYS = 90
#: How a report value is shown (``Kind``), one enum in the schema.
KIND_CHOICES = [kind.value for kind in Kind]


# ─── Query parameters ─────────────────────────────────────────────────


class CsvField(serializers.CharField):
    """« a,b,c » → ``["a", "b", "c"]`` (blank items ignored)."""

    def to_internal_value(self, data: Any) -> list[str]:  # pyright: ignore[reportIncompatibleMethodOverride]
        text = super().to_internal_value(data)
        return [part.strip() for part in text.split(",") if part.strip()]


class IdsField(CsvField):
    def to_internal_value(self, data: Any) -> list[int]:  # pyright: ignore[reportIncompatibleMethodOverride]
        parts = super().to_internal_value(data)
        if not all(part.isdigit() for part in parts):
            raise serializers.ValidationError("Identifiants entiers séparés par des virgules.")
        return sorted({int(part) for part in parts})


class ChoicesField(CsvField):
    def __init__(self, *, choices: list[str], **kwargs: Any) -> None:
        self.allowed = choices
        super().__init__(**kwargs)

    def to_internal_value(self, data: Any) -> list[str]:  # pyright: ignore[reportIncompatibleMethodOverride]
        parts = super().to_internal_value(data)
        unknown = [part for part in parts if part not in self.allowed]
        if unknown:
            raise serializers.ValidationError(
                f"Valeurs possibles : {', '.join(self.allowed)} (séparées par des virgules)."
            )
        return list(dict.fromkeys(parts))


def _objects(model: type[Model], ids: list[int], unknown: str) -> list[Any]:
    found = {obj.pk: obj for obj in model._default_manager.filter(pk__in=ids)}
    missing = [str(pk) for pk in ids if pk not in found]
    if missing:
        raise serializers.ValidationError(f"{unknown} : {', '.join(missing)}.")
    return [found[pk] for pk in ids]


def _ids(help_text: str) -> IdsField:
    return IdsField(required=False, help_text=help_text)


class CatalogFiltersMixin(serializers.Serializer):
    category = _ids("Identifiants de catégories, séparés par des virgules.")
    supplier = _ids("Identifiants de fournisseurs, séparés par des virgules.")

    def validate_category(self, value: list[int]) -> list[Category]:
        return _objects(Category, value, "Catégorie inconnue")

    def validate_supplier(self, value: list[int]) -> list[Supplier]:
        return _objects(Supplier, value, "Fournisseur inconnu")


def _today() -> date:
    return timezone.localdate()


def check_period(date_from: date, date_to: date) -> None:
    """Refuses a period that ends before it starts, ends in the future or is too long."""
    errors: dict[str, list[str]] = {}
    if date_to < date_from:
        errors["date_to"] = ["La date de fin doit être après la date de début."]
    elif date_to > _today():
        errors["date_to"] = ["La date de fin ne peut pas être dans le futur."]
    else:
        try:
            earliest = date_to.replace(year=date_to.year - MAX_YEARS) + timedelta(days=1)
        except ValueError:  # 29 February
            earliest = date_to.replace(year=date_to.year - MAX_YEARS, day=28) + timedelta(days=2)
        if date_from < earliest:
            errors["date_from"] = [f"La période ne peut pas dépasser {MAX_YEARS} ans."]
    if errors:
        raise serializers.ValidationError(errors)


DATE_ERRORS = {"invalid": "Date au format AAAA-MM-JJ.", "required": "Choisissez une date."}


class StockStateQuerySerializer(CatalogFiltersMixin):
    stock_status = ChoicesField(
        choices=[status.value for status in StockStatus],
        required=False,
        help_text="États : ok, low, out (séparés par des virgules).",
    )


class ProductPerformanceQuerySerializer(CatalogFiltersMixin):
    abc_class = ChoicesField(
        choices=["A", "B", "C"],
        required=False,
        help_text="Classes ABC de la dernière classification (A, B, C, séparées par des virgules).",
    )
    date_from = serializers.DateField(
        required=False,
        error_messages=DATE_ERRORS,
        help_text=f"Premier jour (défaut : {DEFAULT_PERFORMANCE_DAYS} jours avant `date_to`).",
    )
    date_to = serializers.DateField(
        required=False, error_messages=DATE_ERRORS, help_text="Dernier jour (défaut : aujourd'hui)."
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        date_to = attrs.get("date_to") or _today()
        date_from = attrs.get("date_from") or date_to - timedelta(days=DEFAULT_PERFORMANCE_DAYS - 1)
        check_period(date_from, date_to)
        return attrs | {"date_from": date_from, "date_to": date_to}


class MovementsReportQuerySerializer(serializers.Serializer):
    date_from = serializers.DateField(
        error_messages=DATE_ERRORS, help_text="Premier jour (inclus)."
    )
    date_to = serializers.DateField(error_messages=DATE_ERRORS, help_text="Dernier jour (inclus).")
    movement_type = ChoicesField(
        choices=list(MovementType.values), required=False, help_text="Types : IN, OUT, ADJUSTMENT."
    )
    reason = ChoicesField(
        choices=list(OutReason.values),
        required=False,
        help_text="Motifs de sortie : SALE, INTERNAL_USE, LOSS, RETURN_TO_SUPPLIER.",
    )
    product = _ids("Identifiants de produits.")
    category = _ids("Identifiants de catégories.")
    created_by = _ids("Identifiants des utilisateurs qui ont saisi.")

    def validate_product(self, value: list[int]) -> list[Product]:
        return _objects(Product, value, "Produit inconnu")

    def validate_category(self, value: list[int]) -> list[Category]:
        return _objects(Category, value, "Catégorie inconnue")

    def validate_created_by(self, value: list[int]) -> list[User]:
        """Only people who recorded movements (the « Saisi par » list everyone sees): any
        other id gets the same answer as an unknown one, so no other name is revealed."""
        authors = User.objects.filter(pk__in=StockMovement.objects.values("created_by"))
        found = {user.pk: user for user in authors.filter(pk__in=value)}
        missing = [str(pk) for pk in value if pk not in found]
        if missing:
            raise serializers.ValidationError(f"Utilisateur inconnu : {', '.join(missing)}.")
        return [found[pk] for pk in value]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        check_period(attrs["date_from"], attrs["date_to"])
        return attrs


# ─── JSON shape ───────────────────────────────────────────────────────


def json_value(value: Value, kind: Kind) -> Any:
    """Money as « 1234.50 », a turnover as « 2.4 », a share as « 0.4250 », dates in ISO."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return fr.local(value).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if kind == Kind.MONEY:
        return f"{Decimal(value):.2f}"
    if kind == Kind.DECIMAL:
        return f"{Decimal(value):.1f}"
    if kind == Kind.PERCENT:
        return f"{Decimal(value):.4f}"
    return value


def _table(table: Table, limit: int | None = None) -> dict[str, Any]:
    rows = []
    for index, row in enumerate(table.rows):
        if limit is not None and index >= limit:
            break
        rows.append(
            {column.key: json_value(row.get(column.key), column.kind) for column in table.columns}
        )
    count = table.total_rows
    return {
        "key": table.key,
        "title": table.title,
        "columns": [
            {"key": c.key, "label": c.label, "kind": c.kind.value, "choices": c.choices}
            for c in table.columns
        ],
        "rows": rows,
        "row_count": count,
        "rows_truncated": count > len(rows),
        "empty": table.empty,
    }


def report_data(report: Report, preview_rows: int) -> dict[str, Any]:
    return {
        "slug": report.slug,
        "title": report.title,
        "description": report.description,
        "company_name": report.company_name,
        "currency": report.currency,
        "generated_at": fr.local(report.generated_at).isoformat(),
        "period": {
            "date_from": report.period[0].isoformat(),
            "date_to": report.period[1].isoformat(),
        }
        if report.period
        else None,
        "filters": [{"label": item.label, "value": item.value} for item in report.filters],
        "totals": [
            {
                "key": total.key,
                "label": total.label,
                "kind": total.kind.value,
                "value": json_value(total.value, total.kind),
            }
            for total in report.totals
        ],
        "table": _table(report.table, preview_rows),
        "sections": [_table(section) for section in report.sections],
        "notes": report.notes,
    }


# ─── Schema of the JSON response (documentation only) ─────────────────


class ReportColumnSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]
    kind = serializers.ChoiceField(choices=KIND_CHOICES)
    choices = serializers.DictField(
        child=serializers.CharField(), allow_null=True, help_text="Code → libellé (`choice`)."
    )


class ReportTableSerializer(serializers.Serializer):
    key = serializers.CharField()
    title = serializers.CharField()
    columns = ReportColumnSerializer(many=True)
    rows = serializers.ListField(
        child=serializers.DictField(),
        help_text="Une ligne par objet ; clés = `columns[].key`. Montants et décimaux en texte.",
    )
    row_count = serializers.IntegerField(help_text="Lignes du tableau complet (celles du fichier).")
    rows_truncated = serializers.BooleanField(
        help_text="Vrai quand l'aperçu ne montre que les premières lignes."
    )
    empty = serializers.CharField(help_text="Phrase à afficher quand le tableau est vide.")


class ReportPeriodSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()


class ReportFilterSerializer(serializers.Serializer):
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]
    value = serializers.CharField()


class ReportTotalSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]
    kind = serializers.ChoiceField(choices=KIND_CHOICES)
    value = serializers.JSONField(help_text="Entier, ou montant en texte (« 1234.50 »).")


class ReportSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField()
    company_name = serializers.CharField()
    currency = serializers.CharField()
    generated_at = serializers.DateTimeField()
    period = ReportPeriodSerializer(allow_null=True)
    filters = ReportFilterSerializer(many=True)
    totals = ReportTotalSerializer(many=True)
    table = ReportTableSerializer()
    sections = ReportTableSerializer(many=True)
    notes = serializers.ListField(child=serializers.CharField())
