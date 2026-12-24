"""``python manage.py run_all_analytics``: the whole chain of the modules built so far,
step after step in this process (no worker needed)."""

from datetime import date
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.analytics.management.commands._runner import run_module
from apps.analytics.models import RunModule


class Command(BaseCommand):
    help = "Lance toute la chaîne d'analyses (modules disponibles) dans ce processus."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--as-of",
            type=date.fromisoformat,
            default=None,
            help="Jour de calcul AAAA-MM-JJ (défaut : aujourd'hui) ; la période se termine le "
            "dernier mois complet avant ce jour.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        run_module(self, RunModule.ALL, options["as_of"])
