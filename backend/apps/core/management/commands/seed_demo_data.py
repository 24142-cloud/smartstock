"""``python manage.py seed_demo_data --months 18 --seed 42 [--end-date 2026-12-24] [--reset]``:
the demo company.

Builds a general-goods wholesaler in Nouakchott (categories, suppliers, products, team)
and replays its history up to now — or up to the end of the working day of
``--end-date``: sales by several people during working hours,
Ramadan, Tabaski and summer peaks, orders placed at the threshold and received after the
supplier's real delay, losses, stock counts, and about 1.5 % injected anomalies listed in
``docs/evaluation/injected_anomalies.csv``. Deterministic for a given seed and end
date: with ``--end-date`` the data no longer depends on when the command runs.
Refused under the production settings.
"""

from __future__ import annotations

import csv
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction
from django.utils import timezone

from apps.accounts.management.commands.create_demo_accounts import (
    DEMO_ACCOUNTS,
    ensure_demo_accounts,
)
from apps.accounts.models import Role, User
from apps.analytics.models import AnalyticsRun, Forecast, ProductClassification
from apps.catalog.models import Category, Product, Supplier
from apps.core.demo import business
from apps.core.demo.checks import check_demo_data
from apps.core.demo.generator import AnomalyRow, DemoHistory, Summary, historical_timestamps
from apps.core.models import AuditAction, AuditLog, SystemSettings
from apps.inventory.models import Alert, PurchaseOrder, PurchaseOrderLine, StockMovement

#: Tables emptied by ``--reset`` (users are kept: they are only reset to the demo values).
RESET_MODELS = (
    Forecast,
    ProductClassification,
    AnalyticsRun,
    AuditLog,
    Alert,
    StockMovement,
    PurchaseOrderLine,
    PurchaseOrder,
    Product,
    Supplier,
    Category,
)

#: The seed's first forecast is made this many weeks before the end of the history.
PAST_FORECAST_WEEKS = 5

DEFAULT_CSV = Path(settings.BASE_DIR).parent / "docs" / "evaluation" / "injected_anomalies.csv"

ORDER_LABELS = {
    "PENDING": "en attente",
    "PARTIALLY_RECEIVED": "partiellement reçues",
    "RECEIVED": "reçues",
    "CANCELLED": "annulées",
}
MOVEMENT_LABELS = {
    "IN": "entrées",
    "SALE": "ventes",
    "INTERNAL_USE": "usage interne",
    "LOSS": "pertes",
    "RETURN_TO_SUPPLIER": "retours fournisseur",
    "ADJUSTMENT": "ajustements",
}


def is_production() -> bool:
    return str(getattr(settings, "SETTINGS_MODULE", "")).rsplit(".", 1)[-1] == "prod"


def write_anomalies(path: Path, rows: list[AnomalyRow]) -> None:
    """The ground truth of the anomaly evaluation, one line per injected movement."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            [
                "movement_id",
                "kind",
                "group",
                "product_reference",
                "occurred_at",
                "user_email",
                "quantity",
                "description",
            ]
        )
        for row in sorted(rows, key=lambda r: r.movement_id):
            writer.writerow(
                [
                    row.movement_id,
                    row.kind,
                    row.group,
                    row.product_reference,
                    timezone.localtime(row.occurred_at).isoformat(timespec="seconds"),
                    row.user_email,
                    row.quantity,
                    row.description,
                ]
            )


def parse_end_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise CommandError("--end-date attend une date au format AAAA-MM-JJ.") from error


def history_end(end_date: date | None) -> datetime | None:
    """The last moment of the history: now by default, else the end of the working day of
    ``end_date`` — a fixed moment, so the same seed gives the same data on any day."""
    if end_date is None:
        return None
    end = timezone.make_aware(datetime.combine(end_date, SystemSettings.load().working_hours_end))
    if end > timezone.now():
        raise CommandError(
            f"--end-date : la journée du {end_date:%d/%m/%Y} n'est pas terminée (heures ouvrées "
            f"jusqu'à {end:%H:%M}) ; choisissez un jour passé ou omettez --end-date."
        )
    return end


class Command(BaseCommand):
    help = (
        "Crée l'entreprise de démonstration et rejoue son historique (mouvements, commandes, "
        "alertes, journal, anomalies injectées)."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--months", type=int, default=18, help="Mois d'historique (1 à 30).")
        parser.add_argument("--seed", type=int, default=42, help="Graine du générateur.")
        parser.add_argument(
            "--end-date",
            type=parse_end_date,
            default=None,
            help="Dernier jour de l'historique, AAAA-MM-JJ (par défaut : aujourd'hui, jusqu'à "
            "maintenant). L'historique s'arrête à la fin des heures ouvrées de ce jour : même "
            "graine et même date, mêmes données.",
        )
        parser.add_argument(
            "--reset", action="store_true", help="Vide les données existantes avant de générer."
        )
        parser.add_argument(
            "--products", type=int, default=None, help="Nombre de produits (tous par défaut)."
        )
        parser.add_argument(
            "--anomalies-csv",
            type=Path,
            default=DEFAULT_CSV,
            help="Fichier des anomalies injectées (vérité terrain de l'évaluation).",
        )
        parser.add_argument(
            "--password",
            help="Mot de passe des comptes (par défaut : variable d'environnement DEMO_PASSWORD).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if is_production():
            raise CommandError(
                "Refusé : les données de démonstration ne se génèrent pas avec les réglages "
                "de production."
            )
        months: int = options["months"]
        if not 1 <= months <= 30:
            raise CommandError("--months doit être compris entre 1 et 30.")
        products_count: int | None = options["products"]
        if products_count is not None and products_count < 1:
            raise CommandError("--products doit être au moins 1.")
        end = history_end(options["end_date"])
        password: str | None = options["password"] or os.environ.get("DEMO_PASSWORD")
        if not password:
            raise CommandError("Définissez DEMO_PASSWORD dans .env (ou passez --password).")
        try:
            password_validation.validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error

        if not options["reset"] and (
            Product.objects.exists() or StockMovement.objects.exists() or Category.objects.exists()
        ):
            raise CommandError(
                "La base contient déjà des données : relancez avec --reset pour les remplacer."
            )

        began = time.monotonic()
        with transaction.atomic(), historical_timestamps():
            if options["reset"]:
                self.reset()
            users = self.prepare_users(password)
            history = DemoHistory(
                seed=options["seed"],
                months=months,
                products=business.select_products(products_count),
                users=users,
                now=end,
            )
            self.prepare_settings(history)
            User.objects.filter(pk__in=[u.pk for u in users.values()]).update(
                date_joined=history.setup_time(4, 9)
            )
            summary = history.run()
            problems = check_demo_data()
            if problems:
                raise CommandError(
                    "Contrôle de cohérence échoué, rien n'est enregistré :\n  "
                    + "\n  ".join(problems)
                )
        write_anomalies(options["anomalies_csv"], history.anomaly_rows)
        # Every analytics page has results from the first login. A forecast made 5 weeks
        # before the end comes first: its 4 weeks are over by then, so the forecast pages
        # show « prévu / réel » and a realized accuracy from the start.
        end_date = options["end_date"] or timezone.localdate()
        call_command(
            "run_forecasts",
            as_of=end_date - timedelta(weeks=PAST_FORECAST_WEEKS),
            stdout=self.stdout,
        )
        call_command("run_all_analytics", as_of=end_date, stdout=self.stdout)
        self.report(summary, users, password, options["anomalies_csv"], time.monotonic() - began)

    def reset(self) -> None:
        """TRUNCATE: the movement and audit triggers refuse DELETE, and IDs restart at 1 so
        a seed always gives the same IDs (those of the anomaly file)."""
        tables = ", ".join(connection.ops.quote_name(m._meta.db_table) for m in RESET_MODELS)
        with connection.cursor() as cursor:
            # Deferred foreign-key checks of rows written earlier in the transaction must
            # run first: PostgreSQL refuses to truncate a table with pending trigger events.
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cursor.execute(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")
            cursor.execute("SET CONSTRAINTS ALL DEFERRED")

    def prepare_users(self, password: str) -> dict[str, User]:
        accounts = (*DEMO_ACCOUNTS, *business.TEAM_ACCOUNTS)
        users = ensure_demo_accounts(password, accounts)
        return {user.email: user for user in users}

    def prepare_settings(self, history: DemoHistory) -> None:
        """The company's name, set by the admin on the day the catalog was created."""
        instance = SystemSettings.load()
        if instance.company_name == business.COMPANY_NAME:
            return
        before = instance.company_name
        instance.company_name = business.COMPANY_NAME
        moment = history.setup_time(3, 8.75)
        instance.updated_at = moment
        instance.save(update_fields=["company_name", "updated_at"])
        AuditLog.objects.create(
            actor=history.admin,
            action=AuditAction.SETTINGS_CHANGE,
            target_type=instance._meta.label_lower,
            target_id=instance.pk,
            target_repr=str(instance)[:255],
            changes={"company_name": [before, business.COMPANY_NAME]},
            created_at=moment,
        )

    def report(
        self,
        summary: Summary,
        users: dict[str, User],
        password: str,
        csv_path: Path,
        duration: float,
    ) -> None:
        def number(value: int) -> str:
            return f"{value:,}".replace(",", " ")

        write = self.stdout.write
        write(self.style.SUCCESS(f"Données de démonstration prêtes en {duration:.1f} s."))
        write(f"  Période           du {summary.start:%d/%m/%Y} au {summary.end:%d/%m/%Y}")
        write(
            f"  Catalogue         {summary.categories} catégories, {summary.suppliers} "
            f"fournisseurs, {summary.products} produits"
        )
        write(f"  Mouvements        {number(summary.movement_total)}")
        for key, label in MOVEMENT_LABELS.items():
            if summary.movements.get(key):
                write(f"    {label:<20} {number(summary.movements[key]):>7}")
        write(f"  Commandes         {number(summary.order_total)}")
        for key, label in ORDER_LABELS.items():
            if summary.orders.get(key):
                write(f"    {label:<20} {number(summary.orders[key]):>7}")
        write(
            f"  Alertes           {number(summary.alerts_total)}, dont {summary.alerts_open} "
            "ouvertes"
        )
        write(f"  Journal d'audit   {number(summary.audit_entries)} entrées")
        injected = sum(summary.anomalies.values())
        share = injected / summary.movement_total * 100 if summary.movement_total else 0
        write(
            f"  Anomalies         {number(injected)} mouvements injectés ({share:.1f} %) "
            f"→ {csv_path}"
        )
        for kind, count in sorted(summary.anomalies.items()):
            write(f"    {kind:<20} {number(count):>7}")
        write("  Contrôle de cohérence : OK (stock = somme des mouvements, commandes, alertes).")
        write("Comptes (mot de passe commun) :")
        for user in users.values():
            write(f"  {Role(user.role).label:<22} {user.email:<28} {user.get_full_name()}")
        write(f"  Mot de passe : {password}")
