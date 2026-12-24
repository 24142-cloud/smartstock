"""Stock alerts: opened and resolved by the stock services, history kept."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIRequestFactory

from apps.accounts.models import User
from apps.catalog import services as catalog
from apps.catalog.tests.factories import CategoryFactory, SupplierFactory
from apps.core.exceptions import DomainError
from apps.core.models import AuditAction, AuditLog
from apps.inventory.models import Alert, AlertType
from apps.inventory.services import evaluate_stock_alerts, resolve_alert
from apps.inventory.tests.helpers import adjust, receive, sell, stocked

pytestmark = pytest.mark.django_db


def _open(product: object) -> list[str]:
    return sorted(
        Alert.objects.filter(product=product, resolved_at__isnull=True).values_list(
            "type", flat=True
        )
    )


def test_quantity_equal_threshold_opens_low_stock(manager_user: User) -> None:
    product = stocked(60, manager_user, min_threshold=50)

    sell(product, 10, manager_user)

    alert = Alert.objects.get(product=product)
    assert alert.type == AlertType.LOW_STOCK
    assert alert.message == "Stock faible : 50 unités pour un seuil de 50."
    assert alert.context == {"quantity": 50, "min_threshold": 50}
    assert alert.is_open


def test_quantity_above_threshold_no_alert(manager_user: User) -> None:
    product = stocked(60, manager_user, min_threshold=50)

    sell(product, 9, manager_user)

    assert not Alert.objects.filter(product=product).exists()


def test_zero_opens_out_of_stock_and_resolves_low_stock(manager_user: User) -> None:
    product = stocked(30, manager_user, min_threshold=50)
    low = Alert.objects.get(product=product, type=AlertType.LOW_STOCK)

    sell(product, 30, manager_user)

    low.refresh_from_db()
    assert low.resolved_at is not None
    assert low.resolved_by is None
    assert _open(product) == [AlertType.OUT_OF_STOCK]
    assert Alert.objects.get(type=AlertType.OUT_OF_STOCK).message == (
        "Rupture de stock : plus aucune unité disponible."
    )


def test_alert_resolved_when_stock_rises(manager_user: User) -> None:
    product = stocked(10, manager_user, min_threshold=20)
    sell(product, 10, manager_user)
    assert _open(product) == [AlertType.OUT_OF_STOCK]

    receive(product, 15, manager_user)  # 15 ≤ 20: still low
    assert _open(product) == [AlertType.LOW_STOCK]

    receive(product, 6, manager_user)  # 21 > 20: every stock alert closes
    assert _open(product) == []
    history = Alert.objects.filter(product=product)
    assert history.count() == 3  # low (first entry), out, low: all kept
    assert all(alert.resolved_by is None for alert in history)


def test_single_open_alert_per_type(manager_user: User) -> None:
    product = stocked(20, manager_user, min_threshold=20)

    sell(product, 2, manager_user)
    adjust(product, -3, manager_user)
    evaluate_stock_alerts(product)

    assert Alert.objects.filter(product=product, type=AlertType.LOW_STOCK).count() == 1
    with pytest.raises(IntegrityError), transaction.atomic():
        Alert.objects.create(product=product, type=AlertType.LOW_STOCK, message="doublon")


def test_a_low_stock_alert_reopens_after_a_resolution(manager_user: User) -> None:
    product = stocked(10, manager_user, min_threshold=10)
    receive(product, 5, manager_user)
    sell(product, 5, manager_user)

    assert Alert.objects.filter(product=product, type=AlertType.LOW_STOCK).count() == 2
    assert _open(product) == [AlertType.LOW_STOCK]


def _request() -> Any:
    return APIRequestFactory().patch("/")


def test_new_threshold_reevaluates_alerts(admin_user: User) -> None:
    product = stocked(30, admin_user, min_threshold=20)

    catalog.update_product(
        actor=admin_user, product=product, data={"min_threshold": 40}, request=_request()
    )
    assert _open(product) == [AlertType.LOW_STOCK]

    catalog.update_product(
        actor=admin_user, product=product, data={"min_threshold": 10}, request=_request()
    )
    assert _open(product) == []


def test_archiving_closes_stock_alerts_and_restoring_reopens_them(admin_user: User) -> None:
    product = stocked(0, admin_user)
    evaluate_stock_alerts(product)
    assert _open(product) == [AlertType.OUT_OF_STOCK]

    catalog.update_product(
        actor=admin_user, product=product, data={"is_active": False}, request=_request()
    )
    assert _open(product) == []

    catalog.update_product(
        actor=admin_user, product=product, data={"is_active": True}, request=_request()
    )
    assert _open(product) == [AlertType.OUT_OF_STOCK]


def test_new_product_without_stock_is_out_of_stock(admin_user: User) -> None:
    product = catalog.create_product(
        actor=admin_user,
        data={
            "name": "Thé vert Chinois 250 g",
            "reference": "THE-00250",
            "category": CategoryFactory(),
            "supplier": SupplierFactory(),
            "unit_price": "150.00",
            "min_threshold": 10,
        },
        request=_request(),
    )

    assert _open(product) == [AlertType.OUT_OF_STOCK]


def test_resolve_class_change_alert_by_hand(manager_user: User) -> None:
    product = stocked(100, manager_user)
    alert = Alert.objects.create(
        product=product, type=AlertType.CLASS_CHANGE, message="Passé de A à B."
    )

    resolve_alert(alert_id=alert.pk, user=manager_user)

    alert.refresh_from_db()
    assert alert.resolved_by == manager_user
    assert alert.resolved_at is not None
    assert AuditLog.objects.filter(action=AuditAction.ALERT_RESOLVE, target_id=alert.pk).exists()
    with pytest.raises(DomainError, match="déjà résolue"):
        resolve_alert(alert_id=alert.pk, user=manager_user)


def test_stock_alert_cannot_be_resolved_by_hand(manager_user: User) -> None:
    product = stocked(5, manager_user, min_threshold=10)
    alert = Alert.objects.get(product=product)

    with pytest.raises(DomainError, match="enregistrez une entrée"):
        resolve_alert(alert_id=alert.pk, user=manager_user)
    alert.refresh_from_db()
    assert alert.is_open
