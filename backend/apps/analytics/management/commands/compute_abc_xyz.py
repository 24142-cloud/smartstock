"""``python manage.py compute_abc_xyz``: the ABC/XYZ classification, without the broker."""

from datetime import date
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.analytics.management.commands._runner import run_module
from apps.analytics.models import RunModule


class Command(BaseCommand):
    help = "Calcule la classification ABC/XYZ de tous les produits actifs."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--as-of",
            type=date.fromisoformat,
            default=None,
            help="Jour de calcul AAAA-MM-JJ (défaut : aujourd'hui) ; la période se termine le "
            "dernier mois complet avant ce jour.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        run_module(self, RunModule.ABC_XYZ, options["as_of"])
