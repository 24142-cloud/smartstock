"""``python manage.py detect_anomalies``: anomaly detection on the movements entered since
the previous detection, without the broker."""

from datetime import date
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.analytics.management.commands._runner import run_module
from apps.analytics.models import RunModule


class Command(BaseCommand):
    help = "Détecte les anomalies dans les mouvements saisis depuis la dernière détection."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--as-of",
            type=date.fromisoformat,
            default=None,
            help="Jour de calcul AAAA-MM-JJ (défaut : aujourd'hui) : les mouvements saisis "
            "jusqu'à la fin de ce jour sont analysés.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        run_module(self, RunModule.ANOMALIES, options["as_of"])
