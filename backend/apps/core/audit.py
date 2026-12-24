"""Readable details of an audit entry: ``changes`` → French rows (label, before, after).

``AuditLog.changes`` is either ``{"field": [before, after]}`` (creation, modification,
settings…) or the data of an operation (``{"quantity": 12, …}`` for a movement). The
values are what the database held: ids, codes, ISO dates. Here they become what a person
reads: the product's name, « Sortie », « 24/12/2026 14:05 », « 1 950,00 ».
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, TypedDict

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist
from django.db import models

from apps.core import formatting as fr
from apps.core.models import AuditLog

WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

#: French labels of the keys found in ``changes`` (fields without a French verbose name,
#: and keys that are not fields of the target model).
LABELS = {
    "address": "Adresse",
    "by_admin": "Par un administrateur",
    "cancelled_at": "Annulée le",
    "cancelled_quantities": "Quantités annulées",
    "category": "Catégorie",
    "comment": "Commentaire",
    "contact_name": "Contact",
    "contact_person": "Contact",
    "description": "Description",
    "email": "E-mail",
    "expected_at": "Livraison prévue",
    "first_name": "Prénom",
    "is_active": "Actif",
    "last_name": "Nom",
    "lead_time_days": "Délai de livraison (jours)",
    "lines": "Lignes",
    "min_threshold": "Seuil minimal",
    "movement_type": "Type de mouvement",
    "name": "Nom",
    "notes": "Notes",
    "number": "Numéro",
    "occurred_at": "Date du mouvement",
    "ordered_at": "Commandée le",
    "phone": "Téléphone",
    "product": "Produit",
    "purchase_order_line": "Ligne de commande",
    "quantity": "Quantité",
    "quantity_after": "Stock après",
    "quantity_before": "Stock avant",
    "reason": "Motif",
    "received_at": "Reçue le",
    "reference": "Référence",
    "resolved_at": "Résolue le",
    "role": "Rôle",
    "status": "Statut",
    "supplier": "Fournisseur",
    "unit_price": "Prix unitaire",
}


class ChangeRow(TypedDict):
    field: str
    label: str
    #: ``None`` when the entry records a value, not a change.
    before: str | None
    after: str


def target_model(target_type: str) -> type[models.Model] | None:
    if not target_type:
        return None
    try:
        return apps.get_model(target_type)
    except (LookupError, ValueError):
        return None


def target_type_label(target_type: str) -> str:
    """« Produit », « Commande fournisseur »… (the model's verbose name)."""
    model = target_model(target_type)
    if model is None:
        return target_type
    return str(model._meta.verbose_name).capitalize()


def _field(model: type[models.Model] | None, name: str) -> models.Field[Any, Any] | None:
    if model is None:
        return None
    try:
        field = model._meta.get_field(name)
    except FieldDoesNotExist:
        return None
    return field if isinstance(field, models.Field) else None


def _label(model: type[models.Model] | None, key: str) -> str:
    """The field's French verbose name, else ``LABELS`` (Django's default is English)."""
    field = _field(model, key)
    default = key.replace("_", " ")
    if field is not None and str(field.verbose_name) != default:
        return str(field.verbose_name).capitalize()
    return LABELS.get(key, default.capitalize())


def _order_lines(ids: list[Any]) -> dict[str, str]:
    from apps.inventory.models import PurchaseOrderLine

    lines = PurchaseOrderLine.objects.select_related("product").filter(
        pk__in=[int(pk) for pk in ids if str(pk).isdigit()]
    )
    return {str(line.pk): line.product.name for line in lines}


def _products(ids: list[Any]) -> dict[str, str]:
    from apps.catalog.models import Product

    products = Product.objects.filter(pk__in=[int(pk) for pk in ids if str(pk).isdigit()])
    return {str(product.pk): product.name for product in products}


def _units(quantity: Any) -> str:
    unit = "unité" if quantity in (0, 1) else "unités"
    return f"{fr.number(quantity)} {unit}"


def _lines(value: Any) -> str:
    """An order's lines: a snapshot (list) or quantities per line id (dict)."""
    if isinstance(value, dict):
        names = _order_lines(list(value))
        return "\n".join(
            f"{names.get(str(pk), f'Ligne {pk}')} : {_units(quantity)}"
            for pk, quantity in value.items()
        )
    if isinstance(value, list):
        names = _products([line.get("product") for line in value if isinstance(line, dict)])
        texts = []
        for line in value:
            if not isinstance(line, dict):
                continue
            name = names.get(str(line.get("product")), f"Produit {line.get('product')}")
            text = f"{name} : {_units(line.get('quantity', 0))}"
            if line.get("unit_cost") is not None:
                text += f" à {fr.money(Decimal(str(line['unit_cost'])))}"
            texts.append(text)
        return "\n".join(texts)
    return str(value)


def display(model: type[models.Model] | None, key: str, value: Any) -> str:
    """One stored value as a person reads it."""
    if value is None or value == "":
        return "—"
    if key in {"lines", "cancelled_quantities"}:
        return _lines(value)
    if isinstance(value, bool):
        return "Oui" if value else "Non"
    if key == "working_days" and isinstance(value, list):
        return ", ".join(WEEKDAYS[day] for day in value if isinstance(day, int) and 0 <= day < 7)

    field = _field(model, key)
    if field is not None and field.choices:
        return str(dict(field.flatchoices).get(value, value))  # pyright: ignore[reportArgumentType]
    # A related object is stored as its id (operations) or already as its name (edits).
    is_id = isinstance(value, int) or (isinstance(value, str) and value.isdigit())
    if field is not None and field.is_relation and field.related_model is not None and is_id:
        related = field.related_model
        obj = related._default_manager.filter(pk=value).first()  # pyright: ignore[reportAttributeAccessIssue,reportOptionalMemberAccess]
        return str(obj) if obj is not None else f"#{value} (supprimé)"
    if isinstance(field, models.DateTimeField) or (field is None and key.endswith("_at")):
        try:
            return fr.moment(datetime.fromisoformat(str(value)))
        except ValueError:
            return str(value)
    if isinstance(field, models.DateField):
        try:
            return fr.day(date.fromisoformat(str(value)[:10]))
        except ValueError:
            return str(value)
    if isinstance(field, models.DecimalField):
        try:
            return fr.number(Decimal(str(value)), field.decimal_places or 0)
        except InvalidOperation:
            return str(value)
    if isinstance(value, int | float):
        return fr.number(value)
    if isinstance(value, list | dict):
        return ", ".join(map(str, value)) if isinstance(value, list) else str(value)
    return str(value)


def change_rows(entry: AuditLog) -> list[ChangeRow]:
    """The entry's ``changes`` in reading order, with French labels and display values."""
    model = target_model(entry.target_type)
    rows: list[ChangeRow] = []
    for key, value in (entry.changes or {}).items():
        label = _label(model, key)
        # Two working days ([0, 4]) are a value; two lists of days are a change.
        days = key == "working_days" and all(isinstance(item, int) for item in value or [])
        if isinstance(value, list) and len(value) == 2 and not days:
            before, after = value
            rows.append(
                {
                    "field": key,
                    "label": label,
                    "before": display(model, key, before),
                    "after": display(model, key, after),
                }
            )
        else:
            rows.append(
                {"field": key, "label": label, "before": None, "after": display(model, key, value)}
            )
    return rows
