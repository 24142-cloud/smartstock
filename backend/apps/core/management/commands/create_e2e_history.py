"""``python manage.py create_e2e_history``: a small sales history for the E2E tests.

The end-to-end database starts with the demo accounts only, and the tests create their
products on the day they run. A forecast needs complete weeks of history, so this
command adds four products created 26 weeks ago with a weekly sales history: a steady
one, a growing one and an intermittent one from one supplier, and a steady one with a
low stock from a second supplier (replenishment: orders for two suppliers, a high
priority). It is idempotent (a product that exists is left as it is) and refused under
the production settings.

Movements are written with ``bulk_create`` like ``seed_demo_data``: ``record_movement``
refuses dates more than 7 days back. Stock stays above the threshold, so no alert is due,
and every ``quantity_after`` follows from the movements before it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.catalog.models import Category, Product, Supplier
from apps.core.management.commands.seed_demo_data import is_production
from apps.inventory.models import MovementType, OutReason, StockMovement

WEEKS = 26

# name, phone, declared lead time (days)
SUPPLIERS: dict[str, tuple[str, str, int]] = {
    "atlantique": ("Comptoir Atlantique Import", "+222 45 25 61 30", 10),
    "smd": ("Société Mauritanienne de Distribution", "+222 45 29 18 40", 8),
}


@dataclass(frozen=True)
class HistoryProduct:
    reference: str
    name: str
    price: str
    sales: Callable[[int], int]  # weekly sales by week index 0 … WEEKS − 1
    supplier: str
    final_stock: int = 200
    min_threshold: int = 20


PRODUCTS: list[HistoryProduct] = [
    HistoryProduct(
        "E2E-HIST-01",
        "Thé vert Gunpowder, carton de 24 × 500 g",
        "1850.00",
        lambda w: 30 + w % 3,
        "atlantique",
    ),
    HistoryProduct(
        "E2E-HIST-02",
        "Sucre en morceaux, carton de 10 kg",
        "640.00",
        lambda w: 10 + w,
        "atlantique",
    ),
    HistoryProduct(
        "E2E-HIST-03",
        "Piles alcalines AA, boîte de 40",
        "720.00",
        lambda w: 12 if w % 3 == 0 else 0,
        "atlantique",
    ),
    # A few days of stock for an 8-day lead time: high priority, still above its threshold.
    HistoryProduct(
        "E2E-HIST-04",
        "Lait en poudre, boîte de 2,5 kg",
        "2450.00",
        lambda w: 28 + w % 2,
        "smd",
        final_stock=25,
        min_threshold=10,
    ),
]


def _at(day: Any, hour: int) -> datetime:
    return timezone.make_aware(datetime.combine(day, time(hour, 0)))


class Command(BaseCommand):
    help = "Ajoute quatre produits avec 26 semaines de ventes (tests de bout en bout)."

    def handle(self, *args: Any, **options: Any) -> None:
        if is_production():
            raise CommandError("Commande refusée avec les réglages de production.")
        existing = set(
            Product.objects.filter(reference__in=[p.reference for p in PRODUCTS]).values_list(
                "reference", flat=True
            )
        )
        missing = [p for p in PRODUCTS if p.reference not in existing]
        if not missing:
            self.stdout.write("Historique E2E déjà présent.")
            return
        admin = User.objects.filter(role=Role.ADMIN, is_active=True).order_by("pk").first()
        if admin is None:
            raise CommandError("Créez d'abord les comptes de démonstration.")

        today = timezone.localdate()
        monday = today - timedelta(days=today.weekday())
        first_week = monday - timedelta(weeks=WEEKS)
        created = _at(first_week, 8)
        with transaction.atomic():
            category, _ = Category.objects.get_or_create(
                name="Épicerie fine",
                defaults={"description": "Produits avec un historique de ventes (tests E2E)."},
            )
            suppliers: dict[str, Supplier] = {}
            for key, (name, phone, lead_time) in SUPPLIERS.items():
                suppliers[key], _ = Supplier.objects.get_or_create(
                    name=name, defaults={"phone": phone, "lead_time_days": lead_time}
                )
            movements: list[StockMovement] = []
            for item in missing:
                supplier = suppliers[item.supplier]
                weekly = [int(item.sales(week)) for week in range(WEEKS)]
                opening = item.final_stock + sum(weekly)
                product = Product.objects.create(
                    name=item.name,
                    reference=item.reference,
                    category=category,
                    supplier=supplier,
                    unit_price=Decimal(item.price),
                    min_threshold=item.min_threshold,
                )
                movements.append(
                    StockMovement(
                        product=product,
                        movement_type=MovementType.IN,
                        quantity=opening,
                        quantity_after=opening,
                        occurred_at=created + timedelta(minutes=30),
                        supplier=supplier,
                        created_by=admin,
                        created_at=created + timedelta(minutes=30),
                    )
                )
                stock = opening
                for week, quantity in enumerate(weekly):
                    if quantity == 0:
                        continue
                    stock -= quantity
                    when = _at(first_week + timedelta(weeks=week, days=1), 10)
                    movements.append(
                        StockMovement(
                            product=product,
                            movement_type=MovementType.OUT,
                            reason=OutReason.SALE,
                            quantity=quantity,
                            quantity_after=stock,
                            occurred_at=when,
                            created_by=admin,
                            created_at=when,
                        )
                    )
                # ``quantity`` is never edited outside the services; this is a fixture.
                Product.objects.filter(pk=product.pk).update(quantity=stock, created_at=created)
            StockMovement.objects.bulk_create(movements)
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(missing)} produits avec {WEEKS} semaines de ventes ajoutés "
                f"({len(movements)} mouvements)."
            )
        )
