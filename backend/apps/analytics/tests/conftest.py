"""Fixtures of the analytics tests: a frozen clock, small catalogs and their runs."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import time_machine

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.analytics.models import AnalyticsRun, RunModule
from apps.analytics.services import runs
from apps.analytics.tests.helpers import TODAY, at, demand_product, weekly_product
from apps.catalog.models import Product
from apps.catalog.tests.factories import SupplierFactory


@pytest.fixture(autouse=True)
def frozen() -> Iterator[None]:
    with time_machine.travel(at(TODAY, 12), tick=True):
        yield


@pytest.fixture
def catalog() -> list[Any]:
    """Values 6 000, 3 600, 1 200, 720, 480: AX, AX, BY, CX, CZ."""
    user = UserFactory(role=Role.MANAGER)
    return [
        demand_product([50] * 12, user=user, name="Riz parfumé 5 kg"),
        demand_product([30] * 12, user=user, name="Huile végétale 1 L"),
        demand_product([0, 20] * 6, user=user, name="Sucre en morceaux 1 kg"),
        demand_product([6] * 12, user=user, name="Lait en poudre 400 g"),
        demand_product([0] * 11 + [48], user=user, name="Thé vert 200 g"),
    ]


@pytest.fixture
def classified(catalog: list[Any]) -> AnalyticsRun:
    return runs.run_now(RunModule.ABC_XYZ)


@pytest.fixture
def weekly_catalog() -> list[Any]:
    """Five products with 30 weeks of weekly demand (constant, trend, intermittent, none)
    and one created three weeks ago."""
    user = UserFactory(role=Role.MANAGER)
    return [
        weekly_product([20] * 30, user=user, name="Riz parfumé 5 kg"),
        weekly_product([5 + 2 * week for week in range(30)], user=user, name="Huile 1 L"),
        weekly_product(
            [12 if week % 4 == 3 else 0 for week in range(30)], user=user, name="Thé vert"
        ),
        weekly_product([0] * 30, user=user, name="Lait en poudre 400 g"),
        weekly_product([4, 6, 5], user=user, name="Dattes Deglet Nour 5 kg"),
    ]


@pytest.fixture
def suppliers() -> list[Any]:
    return [
        SupplierFactory(name="Comptoir Atlantique Import", lead_time_days=7),
        SupplierFactory(name="Société Mauritanienne de Distribution", lead_time_days=10),
    ]


@pytest.fixture
def stocked_catalog(suppliers: list[Any]) -> list[Product]:
    """Three products sold every week (two from the first supplier) and one never sold."""
    user = UserFactory(role=Role.MANAGER)
    first, second = suppliers
    return [
        weekly_product([20] * 30, user=user, name="Riz parfumé 5 kg", supplier=first),
        weekly_product([10] * 30, user=user, name="Huile végétale 1 L", supplier=first),
        weekly_product([14] * 30, user=user, name="Thé vert 200 g", supplier=second),
        weekly_product([0] * 30, user=user, name="Lait en poudre 400 g", supplier=second),
    ]


@pytest.fixture
def replenished(stocked_catalog: list[Product]) -> AnalyticsRun:
    runs.run_now(RunModule.ABC_XYZ)
    runs.run_now(RunModule.FORECAST)
    return runs.run_now(RunModule.REPLENISHMENT)
