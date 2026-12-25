"""``create_e2e_history``: four products with complete weeks of sales, created once."""

from __future__ import annotations

from datetime import date

import pytest
import time_machine
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Sum
from django.test import override_settings

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.analytics.services import forecasts
from apps.catalog.models import Product
from apps.core.management.commands import create_e2e_history
from apps.core.management.commands.create_e2e_history import PRODUCTS
from apps.inventory.models import MovementType, StockMovement

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 23)  # a Wednesday


@time_machine.travel("2026-12-23 12:00:00+00:00", tick=False)
def test_adds_four_products_with_a_coherent_sales_history() -> None:
    UserFactory(role=Role.ADMIN)
    call_command("create_e2e_history")

    products = Product.objects.filter(reference__startswith="E2E-HIST-")
    assert products.count() == 4
    # Two suppliers, so the replenishment E2E test can create orders for both.
    assert products.values("supplier").distinct().count() == 2
    final = {item.reference: item.final_stock for item in PRODUCTS}
    for product in products:
        movements = StockMovement.objects.filter(product=product)
        entries = movements.filter(movement_type=MovementType.IN).aggregate(s=Sum("quantity"))
        exits = movements.filter(movement_type=MovementType.OUT).aggregate(s=Sum("quantity"))
        assert product.quantity == entries["s"] - exits["s"] == final[product.reference]
        assert product.quantity > product.min_threshold  # no alert is due
        last = movements.order_by("-occurred_at").first()
        assert last is not None
        assert last.quantity_after == product.quantity
    # Every product has complete weeks before the current one: the forecasts see them.
    panel = forecasts.build_panel(TODAY)
    assert {series.product_id for series in panel} == set(products.values_list("pk", flat=True))
    assert all(len(series.y) == 26 for series in panel)


def test_is_idempotent() -> None:
    UserFactory(role=Role.ADMIN)
    call_command("create_e2e_history")
    count = StockMovement.objects.count()
    call_command("create_e2e_history")
    assert StockMovement.objects.count() == count
    assert Product.objects.filter(reference__startswith="E2E-HIST-").count() == 4


def test_adds_only_the_missing_products(monkeypatch: pytest.MonkeyPatch) -> None:
    """A database made before a product was added to the list gets that product only."""
    UserFactory(role=Role.ADMIN)
    monkeypatch.setattr(create_e2e_history, "PRODUCTS", PRODUCTS[:3])
    call_command("create_e2e_history")
    before = StockMovement.objects.count()
    monkeypatch.setattr(create_e2e_history, "PRODUCTS", PRODUCTS)
    call_command("create_e2e_history")

    added = Product.objects.get(reference="E2E-HIST-04")
    assert Product.objects.filter(reference__startswith="E2E-HIST-").count() == 4
    assert (
        StockMovement.objects.count() - before
        == StockMovement.objects.filter(product=added).count()
    )


def test_needs_the_demo_accounts() -> None:
    with pytest.raises(CommandError, match="comptes de démonstration"):
        call_command("create_e2e_history")


@override_settings(SETTINGS_MODULE="config.settings.prod")
def test_is_refused_under_the_production_settings() -> None:
    with pytest.raises(CommandError, match="production"):
        call_command("create_e2e_history")
