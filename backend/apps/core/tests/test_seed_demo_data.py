"""``seed_demo_data``: a small seed follows every business rule, and the seed is reproducible.

Time is frozen during Ramadan 2026 (a seasonal peak) so that runs are comparable.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import F, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory
from apps.core.demo.business import PRODUCTS, Season, select_products
from apps.core.demo.calendar import holidays, season_factor
from apps.core.demo.checks import check_demo_data
from apps.core.demo.generator import months_before
from apps.core.models import AuditAction, AuditLog, SystemSettings
from apps.inventory.models import (
    Alert,
    MovementType,
    OrderStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    StockMovement,
)
from apps.inventory.selectors import stock_inconsistencies
from apps.inventory.services import recompute_quantity

pytestmark = pytest.mark.django_db

NOUAKCHOTT = ZoneInfo("Africa/Nouakchott")
FROZEN = datetime(2026, 3, 10, 15, 30, tzinfo=NOUAKCHOTT)
PASSWORD = "Seed-Test-Password-2026"


def seed(csv_path: Path, clock: datetime = FROZEN, **options: object) -> str:
    out = io.StringIO()
    with time_machine.travel(clock, tick=False):
        call_command(
            "seed_demo_data",
            anomalies_csv=csv_path,
            password=PASSWORD,
            stdout=out,
            **{"months": 2, "products": 10, "seed": 7, **options},
        )
    return out.getvalue()


@pytest.fixture
def small_seed(tmp_path: Path) -> Path:
    csv_path = tmp_path / "injected_anomalies.csv"
    seed(csv_path)
    return csv_path


def test_small_seed_builds_the_company(small_seed: Path) -> None:
    assert Product.objects.count() == 10
    assert Product.objects.values("category").distinct().count() == 8
    assert StockMovement.objects.count() > 500
    assert PurchaseOrder.objects.filter(status=OrderStatus.RECEIVED).exists()
    assert SystemSettings.load().company_name == "Comptoir Ennour"
    authors = StockMovement.objects.values("created_by").distinct().count()
    assert authors >= 4
    for email in ("admin@smartstock.mr", "gestionnaire@smartstock.mr", "fatimetou@smartstock.mr"):
        assert User.objects.get(email=email).check_password(PASSWORD)


def test_seed_ends_with_the_analytics(small_seed: Path) -> None:
    from apps.analytics.models import (
        AnalyticsRun,
        Forecast,
        ProductClassification,
        RunModule,
        RunStatus,
    )

    run = AnalyticsRun.objects.get(module=RunModule.ALL)
    assert run.status == RunStatus.SUCCESS
    assert run.triggered_by is None
    assert ProductClassification.objects.count() == Product.objects.filter(is_active=True).count()
    # A forecast 5 weeks back, then the chain's: past weeks carry their real demand.
    forecast_runs = AnalyticsRun.objects.filter(
        module=RunModule.FORECAST, status=RunStatus.SUCCESS
    ).order_by("pk")
    assert forecast_runs.count() == 2
    past, latest = forecast_runs
    assert (
        Forecast.objects.filter(run=past, actual_qty__isnull=False).count()
        == Forecast.objects.filter(run=past).count()
    )
    assert Forecast.objects.filter(run=latest).exists()
    assert not Forecast.objects.filter(run=latest, actual_qty__isnull=False).exists()


def test_stock_is_never_negative_and_equals_the_sum_of_movements(small_seed: Path) -> None:
    assert not Product.objects.filter(quantity__lt=0).exists()
    assert not StockMovement.objects.filter(quantity_after__lt=0).exists()
    assert stock_inconsistencies() == []
    for product in Product.objects.all():
        assert product.quantity == recompute_quantity(product)
    assert check_demo_data() == []


def test_every_reception_has_its_movements(small_seed: Path) -> None:
    receptions = AuditLog.objects.filter(action=AuditAction.PO_RECEIVE)
    assert receptions.exists()
    for entry in receptions:
        for line_id, quantity in entry.changes["lines"].items():
            assert StockMovement.objects.filter(
                movement_type=MovementType.IN,
                purchase_order_line_id=int(line_id),
                quantity=quantity,
                created_by=entry.actor,
            ).exists()
    for line in PurchaseOrderLine.objects.all():
        linked = line.receptions.aggregate(total=Sum("quantity"))["total"] or 0  # pyright: ignore[reportAttributeAccessIssue]
        assert line.quantity_received == linked
    received = PurchaseOrder.objects.filter(status=OrderStatus.RECEIVED)
    assert not received.filter(received_at__isnull=True).exists()


def test_the_anomaly_file_matches_existing_movements(small_seed: Path) -> None:
    with small_seed.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows
    by_id = {m.pk: m for m in StockMovement.objects.select_related("product", "created_by")}
    for row in rows:
        movement = by_id[int(row["movement_id"])]
        assert movement.product.reference == row["product_reference"]
        assert movement.created_by.email == row["user_email"]
        assert movement.quantity == int(row["quantity"])
        assert datetime.fromisoformat(row["occurred_at"]) == movement.occurred_at.replace(
            microsecond=0
        )
    assert {row["kind"] for row in rows} <= {
        "LARGE_OUT",
        "BURST",
        "OFF_HOURS",
        "LARGE_ADJUSTMENT",
        "FREQUENT_ADJUSTMENTS",
        "LOSS_SPIKE",
        "SUDDEN_VARIATION",
    }


def test_ordinary_movements_follow_working_days_and_hours(small_seed: Path) -> None:
    with small_seed.open(encoding="utf-8") as handle:
        injected = {int(row["movement_id"]) for row in csv.DictReader(handle)}
    settings = SystemSettings.load()
    for movement in StockMovement.objects.exclude(pk__in=injected):
        local = timezone.localtime(movement.occurred_at)
        assert local.isoweekday() in settings.working_days
        assert local.date() not in holidays(local.year)
        assert settings.working_hours_start <= local.time() <= settings.working_hours_end


def test_seed_is_reproducible_and_reset_replaces_everything(tmp_path: Path) -> None:
    def snapshot() -> list[tuple[str, str, int, datetime]]:
        return list(
            StockMovement.objects.order_by("pk").values_list(
                "product__reference", "movement_type", "quantity", "occurred_at"
            )
        )

    seed(tmp_path / "first.csv", months=1, products=5, seed=3)
    first = snapshot()
    seed(tmp_path / "second.csv", months=1, products=5, seed=3, reset=True)
    assert snapshot() == first
    assert Product.objects.count() == 5
    # --reset restarts the IDs, so the anomaly file is the same from one reset to the next.
    seed(tmp_path / "third.csv", months=1, products=5, seed=3, reset=True)
    assert (tmp_path / "second.csv").read_text() == (tmp_path / "third.csv").read_text()
    seed(tmp_path / "other.csv", months=1, products=5, seed=4, reset=True)
    assert snapshot() != first


def test_an_end_date_gives_the_same_data_whenever_the_seed_runs(tmp_path: Path) -> None:
    def snapshot() -> list[tuple[str, int, datetime]]:
        return list(
            StockMovement.objects.order_by("pk").values_list(
                "product__reference", "quantity", "occurred_at"
            )
        )

    end = {"end_date": date(2026, 3, 2), "months": 1, "products": 5}
    # --reset both times: IDs restart at 1, as they do for the committed file.
    seed(tmp_path / "first.csv", clock=FROZEN, reset=True, **end)
    first = snapshot()
    later = datetime(2026, 9, 1, 7, 15, tzinfo=NOUAKCHOTT)
    seed(tmp_path / "second.csv", clock=later, reset=True, **end)
    assert snapshot() == first
    assert (tmp_path / "first.csv").read_text() == (tmp_path / "second.csv").read_text()
    # The history stops at the end of that working day.
    last = StockMovement.objects.order_by("-occurred_at").values_list("occurred_at", flat=True)[0]
    assert last <= datetime(2026, 3, 2, 18, 0, tzinfo=NOUAKCHOTT)


@pytest.mark.parametrize(
    ("end_date", "message"),
    [("2026-03-10", "pas terminée"), ("2026-04-01", "pas terminée"), ("10/03/2026", "AAAA-MM-JJ")],
)
def test_an_end_date_must_be_a_finished_day(tmp_path: Path, end_date: str, message: str) -> None:
    with pytest.raises(CommandError, match=message):
        _seed_cli(tmp_path, end_date)
    assert not Product.objects.exists()


def _seed_cli(tmp_path: Path, end_date: str) -> None:
    with time_machine.travel(FROZEN, tick=False):
        call_command(
            "seed_demo_data",
            "--end-date",
            end_date,
            anomalies_csv=tmp_path / "a.csv",
            password=PASSWORD,
            stdout=io.StringIO(),
        )


def test_existing_data_needs_reset(tmp_path: Path) -> None:
    ProductFactory()
    with pytest.raises(CommandError, match="--reset"):
        seed(tmp_path / "a.csv")


def test_refused_with_production_settings(tmp_path: Path, settings: object) -> None:
    settings.SETTINGS_MODULE = "config.settings.prod"  # pyright: ignore[reportAttributeAccessIssue]
    with pytest.raises(CommandError, match="production"):
        seed(tmp_path / "a.csv")
    assert not Product.objects.exists()


def test_summary_lists_counts_and_logins(tmp_path: Path) -> None:
    output = seed(tmp_path / "a.csv")
    assert "Contrôle de cohérence : OK" in output
    for heading in ("Mouvements", "Commandes", "Anomalies", "admin@smartstock.mr", PASSWORD):
        assert heading in output


# ─── Calendar and helpers ─────────────────────────────────────────────


def test_ramadan_and_tabaski_lift_demand() -> None:
    during_ramadan, ordinary = date(2026, 3, 1), date(2026, 11, 3)
    assert season_factor(Season.RAMADAN, during_ramadan) > 2
    assert season_factor(Season.RAMADAN, ordinary) == 1
    assert season_factor(Season.DATES, during_ramadan) > 3 * season_factor(Season.DATES, ordinary)
    assert season_factor(Season.TABASKI, date(2026, 5, 22)) > 2
    assert season_factor(Season.SUMMER, date(2026, 8, 1)) > season_factor(
        Season.SUMMER, date(2026, 2, 1)
    )


def test_holidays_close_the_warehouse() -> None:
    days = holidays(2026)
    assert {date(2026, 3, 20), date(2026, 5, 27), date(2026, 11, 28)} <= days


def test_months_before_clamps_the_day() -> None:
    assert months_before(date(2026, 12, 24), 18) == date(2025, 6, 24)
    assert months_before(date(2026, 3, 31), 1) == date(2026, 2, 28)


def test_select_products_spreads_over_categories() -> None:
    chosen = select_products(8)
    assert len({p.category for p in chosen}) == 8
    assert select_products(None) == PRODUCTS
    assert len({p.reference for p in PRODUCTS}) == len(PRODUCTS)


def test_the_check_reports_each_kind_of_inconsistency(small_seed: Path) -> None:
    product = Product.objects.order_by("pk").first()
    assert product is not None
    Product.objects.filter(pk=product.pk).update(quantity=F("quantity") + 5)
    line = PurchaseOrderLine.objects.filter(quantity_received__gt=1).order_by("pk").first()
    assert line is not None
    PurchaseOrderLine.objects.filter(pk=line.pk).update(
        quantity_received=F("quantity_received") - 1
    )
    PurchaseOrder.objects.filter(status=OrderStatus.RECEIVED).exclude(pk=line.order_id).filter(  # pyright: ignore[reportAttributeAccessIssue]
        pk=PurchaseOrder.objects.filter(status=OrderStatus.RECEIVED)
        .order_by("-pk")
        .values("pk")[:1]
    ).update(status=OrderStatus.PENDING, received_at=None)
    Alert.objects.filter(resolved_at__isnull=True).update(resolved_at=timezone.now())

    problems = "\n".join(check_demo_data())
    assert f"{product.reference} : stock" in problems
    assert "lignes de commande" in problems
    assert "commandes ont un état" in problems
    assert "Alertes ouvertes incohérentes" in problems
