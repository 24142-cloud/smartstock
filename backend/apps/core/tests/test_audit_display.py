"""``apps.core.audit``: every shape of ``AuditLog.changes`` read in French."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from apps.accounts.models import User
from apps.catalog.tests.factories import ProductFactory, SupplierFactory
from apps.core import audit
from apps.core.models import AuditAction, AuditLog, SystemSettings
from apps.core.services import record_audit
from apps.inventory.services import cancel_purchase_order, receive_purchase_order
from apps.inventory.tests.helpers import order

pytestmark = pytest.mark.django_db


def rows(entry: AuditLog) -> dict[str, tuple[str | None, str]]:
    return {row["label"]: (row["before"], row["after"]) for row in audit.change_rows(entry)}


def latest(action: AuditAction) -> AuditLog:
    return AuditLog.objects.filter(action=action).latest("id")


def test_order_creation_reception_and_cancellation(manager_user: User) -> None:
    supplier = SupplierFactory()
    rice = ProductFactory(name="Riz", supplier=supplier)
    oil = ProductFactory(name="Huile", supplier=supplier)
    purchase = order(supplier, [(rice, 10), (oil, 1)], manager_user, expected_at=date(2027, 1, 5))
    lines = {line.product.name: line.pk for line in purchase.lines.all()}  # pyright: ignore[reportAttributeAccessIssue]

    receive_purchase_order(
        order_id=purchase.pk, lines=[(lines["Riz"], 4)], user=manager_user, request=None
    )
    cancel_purchase_order(order_id=purchase.pk, reason="Doublon", user=manager_user)

    created = rows(latest(AuditAction.CREATE))
    assert created["Livraison prévue"] == ("—", "05/01/2027")
    assert created["Fournisseur"] == ("—", str(supplier))
    assert created["Lignes"][1].splitlines()[0].startswith("Riz : 10 unités à ")
    assert "Huile : 1 unité à " in created["Lignes"][1]
    received = rows(latest(AuditAction.PO_RECEIVE))
    assert received["Lignes"] == (None, "Riz : 4 unités")
    assert received["Statut"] == ("En attente", "Partiellement reçue")
    cancelled = rows(latest(AuditAction.PO_CANCEL))
    assert cancelled["Motif"] == (None, "Doublon")
    assert cancelled["Quantités annulées"] == (None, "Riz : 6 unités\nHuile : 1 unité")


def test_settings_archiving_and_flags(admin_user: User) -> None:
    settings = SystemSettings.load()
    record_audit(
        actor=admin_user,
        action=AuditAction.SETTINGS_CHANGE,
        target=settings,
        changes={
            "working_days": [[0, 1, 2, 3, 4], [0, 1, 2, 3]],
            "nightly_analytics_enabled": [True, False],
            "ordering_cost": ["500.00", "750.50"],
        },
    )
    record_audit(
        actor=admin_user,
        action=AuditAction.PASSWORD_CHANGE,
        target=admin_user,
        changes={"by_admin": True, "working_days": [0, 4]},
    )

    changed = rows(latest(AuditAction.SETTINGS_CHANGE))
    by_admin = rows(latest(AuditAction.PASSWORD_CHANGE))

    days = next(row for row in audit.change_rows(latest(AuditAction.SETTINGS_CHANGE)))
    assert (days["before"], days["after"]) == (
        "lundi, mardi, mercredi, jeudi, vendredi",
        "lundi, mardi, mercredi, jeudi",
    )
    assert ("Oui", "Non") in changed.values()
    assert ("500,00", "750,50") in changed.values()
    assert by_admin["Par un administrateur"] == (None, "Oui")
    # Two working days are a value, not a change.
    assert (None, "lundi, vendredi") in by_admin.values()


def test_unknown_targets_and_values_stay_readable(admin_user: User) -> None:
    entry = AuditLog.objects.create(
        actor=admin_user,
        action=AuditAction.UPDATE,
        target_type="inventory.stockmovement",
        changes={
            "product": [999_999, None],
            "occurred_at": "pas une date",
            "custom_note": {"a": 1},
            "tags": ["x", "y", "z"],
            "count": 1200,
        },
    )
    orphan = AuditLog.objects.create(action=AuditAction.LOGIN_FAILED, target_type="app.unknown")

    changes: dict[str, Any] = {row["field"]: row for row in audit.change_rows(entry)}
    assert changes["product"]["before"] == "#999999 (supprimé)"
    assert changes["product"]["after"] == "—"
    assert changes["occurred_at"]["after"] == "pas une date"
    assert changes["custom_note"]["label"] == "Custom note"
    assert changes["custom_note"]["after"] == "{'a': 1}"
    assert changes["tags"]["after"] == "x, y, z"
    assert changes["count"]["after"] == "1\u00a0200"
    assert audit.target_type_label("app.unknown") == "app.unknown"
    assert audit.target_type_label("") == ""
    assert audit.change_rows(orphan) == []
