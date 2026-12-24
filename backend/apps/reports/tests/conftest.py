"""A small shop whose every report number is known by hand, seen on Wednesday 16/12/2026
at 10:00 (Nouakchott).

========  =====  =====  =========  ===================================================
Product   Price  Seuil  Catégorie  History
========  =====  =====  =========  ===================================================
Riz       100    10     Épicerie   created 01/12: +40; sold 25 (14/12), lost 3 (15/12),
                                   +1 adjustment (16/12 09:00) → 13
Huile     50     5      Ménage     created 01/12: +20; internal use 18 (14/12) → 2, low
Sel       20     2      Ménage     created 01/12: +8; never requested → 8
Sucre     10     3      Ménage     created 10/12: +5 and sold 5 the same day → rupture
Archivé   450    20     Ménage     archived, in no report
========  =====  =====  =========  ===================================================
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest
import time_machine
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Product
from apps.catalog.tests.factories import CategoryFactory, ProductFactory, SupplierFactory
from apps.inventory.tests.helpers import adjust, receive, sell

TODAY = date(2026, 12, 16)


def at(day: date, hour: int = 10) -> Any:
    tz = timezone.get_current_timezone()
    return time_machine.travel(
        datetime(day.year, day.month, day.day, hour, 0, tzinfo=tz), tick=False
    )


@pytest.fixture
def shop(manager_user: User) -> Iterator[dict[str, Any]]:
    supplier = SupplierFactory(name="Sahel Distribution")
    grocery = CategoryFactory(name="Épicerie")
    household = CategoryFactory(name="Ménage")

    def product(name: str, reference: str, price: str, threshold: int, category: Any) -> Product:
        return ProductFactory(
            name=name,
            reference=reference,
            unit_price=Decimal(price),
            min_threshold=threshold,
            category=category,
            supplier=supplier,
        )

    with at(date(2026, 12, 1), 9):
        rice = product("Riz", "ALI-001", "100", 10, grocery)
        oil = product("Huile", "MEN-001", "50", 5, household)
        salt = product("Sel", "MEN-002", "20", 2, household)
        ProductFactory(name="Archivé", is_active=False, category=household, supplier=supplier)
        receive(rice, 40, manager_user)
        receive(oil, 20, manager_user)
        receive(salt, 8, manager_user)
    with at(date(2026, 12, 10), 10):
        sugar = product("Sucre", "MEN-003", "10", 3, household)
        receive(sugar, 5, manager_user)
    with at(date(2026, 12, 10), 11):
        sell(sugar, 5, manager_user)
    with at(date(2026, 12, 14), 11):
        sell(rice, 25, manager_user)
        sell(oil, 18, manager_user, reason="INTERNAL_USE")
    with at(date(2026, 12, 15), 11):
        sell(rice, 3, manager_user, reason="LOSS")
    with at(TODAY, 9):
        adjust(rice, 1, manager_user)
    with at(TODAY):
        yield {
            "rice": rice,
            "oil": oil,
            "salt": salt,
            "sugar": sugar,
            "grocery": grocery,
            "household": household,
            "supplier": supplier,
            "author": manager_user,
        }
