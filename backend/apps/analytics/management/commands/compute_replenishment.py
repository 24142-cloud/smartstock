"""``python manage.py compute_replenishment``: the replenishment recommendations, without
the broker."""

from datetime import date
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.analytics.management.commands._runner import run_module
from apps.analytics.models import RunModule


class Command(BaseCommand):
    help = "Calcule les recommandations de réapprovisionnement (après les prévisions)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--as-of",
            type=date.fromisoformat,
            default=None,
            help="Jour de calcul AAAA-MM-JJ (défaut : aujourd'hui) ; la position de stock "
            "est celle du moment du calcul, la simulation finit la veille.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        run_module(self, RunModule.REPLENISHMENT, options["as_of"])
