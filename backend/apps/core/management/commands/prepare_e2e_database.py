"""``python manage.py prepare_e2e_database``: the database of the end-to-end tests.

The Playwright suite writes products, movements and alerts. It runs against its own API
(compose service ``backend-e2e``) on its own database, so it never writes into the
development data. This command creates that database when it does not exist, migrates
it, creates the demo accounts and a small sales history (``create_e2e_history``, so
forecasts have complete weeks to learn from). It refuses any database whose name does not end with
``_e2e``.
"""

from __future__ import annotations

from typing import Any

import psycopg
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from psycopg import sql

E2E_SUFFIX = "_e2e"


class Command(BaseCommand):
    help = "Crée (si besoin) et migre la base des tests de bout en bout, avec les comptes de démo."

    def handle(self, *args: Any, **options: Any) -> None:
        database = settings.DATABASES["default"]
        name = str(database["NAME"])
        if not name.endswith(E2E_SUFFIX):
            raise CommandError(
                f"Base « {name} » refusée : seule une base dont le nom finit par "
                f"« {E2E_SUFFIX} » peut servir aux tests de bout en bout."
            )
        # The maintenance database: the E2E one may not exist yet.
        with psycopg.connect(
            dbname="postgres",
            user=database["USER"],
            password=database["PASSWORD"],
            host=database["HOST"],
            port=database["PORT"] or 5432,
            autocommit=True,
        ) as connection:
            exists = connection.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", [name]
            ).fetchone()
            if not exists:
                connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
                self.stdout.write(f"Base « {name} » créée.")
        call_command("migrate", interactive=False, verbosity=0)
        call_command("create_demo_accounts")
        call_command("create_e2e_history")
        self.stdout.write(self.style.SUCCESS(f"Base « {name} » prête pour les tests E2E."))
