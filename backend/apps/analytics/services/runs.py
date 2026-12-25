"""Analytics runs: trigger, execute and chain the steps through the ``AnalyticsRun`` record.

Task design (backend/CLAUDE.md « Analytics »): a task executes **one** step (one module, or
later one batch of products), well under a few minutes. It is idempotent — a step already
finished is skipped, a step run again replaces its own results — and resumable: Celery
acknowledges a task only once it has returned (``acks_late``), so a step interrupted by a
dying worker is delivered again. The next step is looked up in the database, not carried
by a Celery chain, so the record is the only source of truth.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any, cast

from celery import Task
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.request import Request

from apps.analytics.models import ACTIVE_STATUSES, AnalyticsRun, RunModule, RunStatus
from apps.core import formatting as fr
from apps.core.exceptions import DomainError
from apps.core.models import AuditAction, SystemSettings
from apps.core.services import record_audit

logger = logging.getLogger(__name__)

#: Modules of an ``ALL`` chain, in order (each uses the results of the previous ones).
CHAIN: tuple[str, ...] = (
    RunModule.ABC_XYZ,
    RunModule.FORECAST,
    RunModule.REPLENISHMENT,
    RunModule.ANOMALIES,
)
#: Modules an admin can launch.
AVAILABLE_MODULES: tuple[str, ...] = (*CHAIN, RunModule.ALL)
#: A run still queued or running after this long is considered lost (dead worker, broker
#: down) and marked failed, so it never blocks its module.
STALE_AFTER = timedelta(minutes=30)

STALE_MESSAGE = "Interrompue : l'exécution n'a pas abouti en 30 minutes (worker arrêté ?)."
PREVIOUS_STEP_FAILED = "Étape précédente en échec."
UNEXPECTED_ERROR = (
    "Erreur inattendue pendant le calcul ; le détail est dans le journal du serveur. "
    "Les résultats précédents restent affichés."
)


class RunAlreadyActiveError(DomainError):
    """A run of the same module, or an ``ALL`` chain, is queued or running (409)."""

    def __init__(self, run_id: int) -> None:
        super().__init__(f"Une analyse est déjà en cours (exécution n° {run_id}).")
        self.run_id = run_id


def default_parameters(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """The effective parameters of a run: a copy of ``SystemSettings`` plus overrides."""
    settings = SystemSettings.load()
    parameters: dict[str, Any] = {
        "classification_months": settings.classification_months,
        "abc_threshold_a": float(settings.abc_threshold_a),
        "abc_threshold_b": float(settings.abc_threshold_b),
        "xyz_threshold_x": float(settings.xyz_threshold_x),
        "xyz_threshold_y": float(settings.xyz_threshold_y),
        "horizon_weeks": settings.forecast_horizon_weeks,
        "service_level_a": float(settings.service_level_a),
        "service_level_b": float(settings.service_level_b),
        "service_level_c": float(settings.service_level_c),
        "ordering_cost": float(settings.ordering_cost),
        "holding_cost_rate": float(settings.holding_cost_rate),
        "purchase_budget": None
        if settings.purchase_budget is None
        else float(settings.purchase_budget),
        "simulation_months": settings.simulation_months,
        "anomaly_zscore_threshold": float(settings.anomaly_zscore_threshold),
        "anomaly_burst_count": settings.anomaly_burst_count,
        "anomaly_burst_window_minutes": settings.anomaly_burst_window_minutes,
        "working_days": list(settings.working_days),
        "working_hours_start": settings.working_hours_start.isoformat(timespec="minutes"),
        "working_hours_end": settings.working_hours_end.isoformat(timespec="minutes"),
        "anomaly_medium_threshold": float(settings.anomaly_medium_threshold),
        "anomaly_high_threshold": float(settings.anomaly_high_threshold),
        "ensemble_weight_rules": float(settings.ensemble_weight_rules),
        "ensemble_weight_iforest": float(settings.ensemble_weight_iforest),
        "ensemble_weight_lof": float(settings.ensemble_weight_lof),
        "iforest_contamination": float(settings.iforest_contamination),
    }
    parameters.update(overrides or {})
    return parameters


def expire_stale_runs() -> int:
    """Mark failed the runs queued or running for longer than ``STALE_AFTER``."""
    now = timezone.now()
    limit = now - STALE_AFTER
    stale = AnalyticsRun.objects.filter(status__in=ACTIVE_STATUSES, created_at__lt=limit)
    return stale.update(status=RunStatus.FAILED, error=STALE_MESSAGE, finished_at=now)


def _active_top_level(modules: list[str]) -> int | None:
    run = (
        AnalyticsRun.objects.filter(status__in=ACTIVE_STATUSES, module__in=modules)
        .order_by("created_at")
        .first()
    )
    if run is None:
        return None
    return run.parent_id or run.pk  # pyright: ignore[reportAttributeAccessIssue]


def trigger_run(
    *,
    module: str,
    user: Any | None = None,
    parameters: dict[str, Any] | None = None,
    request: Request | None = None,
    enqueue: bool = True,
) -> AnalyticsRun:
    """Queue a run of ``module`` (``ALL`` = the whole chain, one child run per step).

    Refused (``RunAlreadyActiveError`` → 409) when a run of the same module or an ``ALL``
    chain is queued or running; the partial unique index ``run_one_active_per_module``
    is the last guard against two simultaneous triggers. The first step is sent to Celery
    once the transaction is committed (``enqueue=False``: the caller executes it).
    """
    expire_stale_runs()
    concerned = [*CHAIN, RunModule.ALL] if module == RunModule.ALL else [module, RunModule.ALL]
    active = _active_top_level(concerned)
    if active is not None:
        raise RunAlreadyActiveError(active)

    effective = default_parameters(parameters)
    try:
        with transaction.atomic():
            run = AnalyticsRun.objects.create(
                module=module, triggered_by=user, parameters=effective
            )
            if module == RunModule.ALL:
                AnalyticsRun.objects.bulk_create(
                    AnalyticsRun(parent=run, module=step, triggered_by=user, parameters=effective)
                    for step in CHAIN
                )
            record_audit(
                actor=user,
                action=AuditAction.ANALYTICS_RUN,
                target=run,
                changes={"module": module, "parameters": effective},
                request=request,
            )
    except IntegrityError:
        raise RunAlreadyActiveError(_active_top_level(concerned) or 0) from None

    if enqueue:
        transaction.on_commit(lambda: send(first_step(run)))
    return run


def first_step(run: AnalyticsRun) -> AnalyticsRun:
    """The step to execute first: the run itself, or its first queued child."""
    if run.module != RunModule.ALL:
        return run
    step = run.steps.filter(status=RunStatus.QUEUED).order_by("pk").first()  # pyright: ignore[reportAttributeAccessIssue]
    return step or run


def send(step: AnalyticsRun) -> None:
    """Hand a step to Celery and remember its task id."""
    from apps.analytics.tasks import execute_run  # tasks import this module

    result = cast("Task", execute_run).delay(step.pk)
    AnalyticsRun.objects.filter(pk=step.pk).update(celery_task_id=result.id or "")


#: A module function returns the step summary, or ``None`` when the step is done in
#: batches and products remain: the same step is sent again (one batch per task).
ModuleFunction = Callable[[AnalyticsRun], dict[str, Any] | None]


def _module_function(module: str) -> ModuleFunction:
    from apps.analytics.services import classification, detection, forecasts, recommendations

    functions: dict[str, ModuleFunction] = {
        RunModule.ABC_XYZ: classification.run_abc_xyz,
        RunModule.FORECAST: forecasts.run_forecasts,
        RunModule.REPLENISHMENT: recommendations.run_replenishment,
        RunModule.ANOMALIES: detection.run_detection,
    }
    return functions[module]


def _start(run: AnalyticsRun) -> None:
    """Mark the step running; a later batch of the same step keeps its start time."""
    now = timezone.now()
    if run.status == RunStatus.QUEUED:
        AnalyticsRun.objects.filter(pk=run.pk).update(status=RunStatus.RUNNING, started_at=now)
        run.status, run.started_at = RunStatus.RUNNING, now
    if run.parent_id is not None:  # pyright: ignore[reportAttributeAccessIssue]
        AnalyticsRun.objects.filter(
            pk=run.parent_id,  # pyright: ignore[reportAttributeAccessIssue]
            status=RunStatus.QUEUED,
        ).update(status=RunStatus.RUNNING, started_at=now)


def _fail(run: AnalyticsRun, error: str) -> None:
    now = timezone.now()
    AnalyticsRun.objects.filter(pk=run.pk).update(
        status=RunStatus.FAILED, error=error, finished_at=now
    )
    parent_id = run.parent_id  # pyright: ignore[reportAttributeAccessIssue]
    if parent_id is None:
        return
    AnalyticsRun.objects.filter(parent_id=parent_id, status=RunStatus.QUEUED).update(
        status=RunStatus.FAILED, error=PREVIOUS_STEP_FAILED, finished_at=now
    )
    label = RunModule(run.module).label
    AnalyticsRun.objects.filter(pk=parent_id).update(
        status=RunStatus.FAILED,
        error=f"L'étape « {label} » a échoué : {error}",
        finished_at=now,
    )


def _finish_parent(parent_id: int) -> None:
    steps = AnalyticsRun.objects.filter(parent_id=parent_id).order_by("pk")
    summary = {step.module: step.summary for step in steps}
    AnalyticsRun.objects.filter(pk=parent_id).update(
        status=RunStatus.SUCCESS, summary=summary, finished_at=timezone.now()
    )


def execute(run_id: int) -> AnalyticsRun | None:
    """Execute one step (or one batch of it) and return the next one to send: the same
    step while batches remain, the next step of the chain, or ``None`` when the chain
    ends, failed, or the step was already finished (a message delivered twice)."""
    run = AnalyticsRun.objects.get(pk=run_id)
    if run.status in (RunStatus.SUCCESS, RunStatus.FAILED):
        return None
    if run.module == RunModule.ALL:
        step = first_step(run)
        return step if step.pk != run.pk else None

    _start(run)
    try:
        summary = _module_function(run.module)(run)
    except Exception:
        # The details (traceback, SQL…) go to the server log only: every role reads the run.
        logger.exception("Analytics run %s failed", run.pk)
        _fail(run, UNEXPECTED_ERROR)
        return None
    if summary is None:
        return run

    AnalyticsRun.objects.filter(pk=run.pk).update(
        status=RunStatus.SUCCESS, summary=summary, finished_at=timezone.now()
    )
    parent_id = run.parent_id  # pyright: ignore[reportAttributeAccessIssue]
    if parent_id is None:
        return None
    following = (
        AnalyticsRun.objects.filter(parent_id=parent_id, status=RunStatus.QUEUED)
        .order_by("pk")
        .first()
    )
    if following is None:
        _finish_parent(parent_id)
    return following


def run_now(
    module: str, user: Any | None = None, parameters: dict[str, Any] | None = None
) -> AnalyticsRun:
    """Trigger and execute a run in this process, step after step (management commands):
    no broker needed. Same records and rules as a run sent to Celery. ``parameters`` may
    hold ``as_of`` (ISO date, default today): the day the analysis is computed for."""
    run = trigger_run(module=module, user=user, parameters=parameters, enqueue=False)
    step: AnalyticsRun | None = first_step(run)
    while step is not None:
        step = execute(step.pk)
    run.refresh_from_db()
    return run


def _plural(count: int, noun: str) -> str:
    return f"{fr.number(count)}{fr.NBSP}{noun}{'' if count == 1 else 's'}"


def step_summary_text(module: str, summary: dict[str, Any]) -> str:
    """One French line for a finished step (« 63 produits classés : 14 A, 17 B, 32 C ;
    2 changements de classe »)."""
    if module == RunModule.ABC_XYZ and "classes" in summary:
        classes = summary["classes"]
        changed = summary.get("changed", 0)
        text = (
            f"{_plural(summary.get('products', 0), 'produit')} "
            f"classé{'' if summary.get('products', 0) == 1 else 's'} : "
            f"{classes['A']} A, {classes['B']} B, {classes['C']} C"
        )
        if changed:
            text += f" ; {_plural(changed, 'changement')} de classe"
        return f"{text}."
    if module == RunModule.FORECAST and "products" in summary:
        count = summary["products"]
        text = f"{_plural(count, 'produit')} prévu{'' if count == 1 else 's'}"
        if summary.get("beats_naive_share") is not None:
            text += (
                f" : un modèle fait mieux que la référence naïve pour "
                f"{fr.percent(summary['beats_naive_share'], 0)} d'entre eux"
            )
        return f"{text}."
    if module == RunModule.REPLENISHMENT and "priorities" in summary:
        priorities = summary["priorities"]
        count = summary["products"]
        return (
            f"{_plural(count, 'recommandation')} ({fr.number(priorities['HIGH'])} en priorité "
            f"haute) ; {_plural(summary['to_order'], 'commande')} à passer."
        )
    if module == RunModule.ANOMALIES and "risks" in summary:
        risks = summary["risks"]
        created = summary["created"]
        return (
            f"{_plural(summary['movements'], 'mouvement')} analysé"
            f"{'' if summary['movements'] == 1 else 's'} : "
            f"{fr.number(created)}{fr.NBSP}anomalie{'' if created == 1 else 's'} "
            f"({fr.number(risks['HIGH'])} à risque élevé)."
        )
    return ""


def summary_text(run: AnalyticsRun) -> str:
    """The « Résumé » of a run in the history: its result, or why it failed."""
    if run.status == RunStatus.FAILED:
        return run.error
    if run.status != RunStatus.SUCCESS:
        return ""
    if run.module == RunModule.ALL:
        parts = [step_summary_text(module, summary) for module, summary in run.summary.items()]
        return " ".join(part for part in parts if part)
    return step_summary_text(run.module, run.summary)


def explanations(run: AnalyticsRun) -> list[str]:
    """The French sentences of the run's results (one module or every step of a chain)."""
    if run.status != RunStatus.SUCCESS:
        return []
    summaries = run.summary.values() if run.module == RunModule.ALL else [run.summary]
    return [line for summary in summaries for line in summary.get("explanations", [])]


def nightly() -> str:
    """The 02:00 run (Celery beat): the whole chain when enabled in ``SystemSettings``."""
    if not SystemSettings.load().nightly_analytics_enabled:
        return "Analyse nocturne désactivée."
    try:
        run = trigger_run(module=RunModule.ALL)
    except RunAlreadyActiveError as error:
        return error.message
    return f"Exécution n° {run.pk} mise en file."
