"""Shared body of the analytics commands: run in this process, print the outcome."""

from __future__ import annotations

from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.analytics.models import RunStatus
from apps.analytics.services import runs


def run_module(command: BaseCommand, module: str, as_of: date | None = None) -> None:
    parameters = {"as_of": as_of.isoformat()} if as_of else None
    try:
        run = runs.run_now(module, parameters=parameters)
    except runs.RunAlreadyActiveError as error:
        raise CommandError(error.message) from error
    if run.status != RunStatus.SUCCESS:
        raise CommandError(f"Exécution n° {run.pk} échouée : {run.error}")
    command.stdout.write(command.style.SUCCESS(f"Exécution n° {run.pk} terminée."))
    summaries = run.summary.values() if module == "ALL" else [run.summary]
    for summary in summaries:
        for line in summary.get("explanations", []):
            command.stdout.write(f"  {line}")
