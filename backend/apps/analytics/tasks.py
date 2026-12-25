"""Celery tasks of the analytics modules.

Each task executes one step of a run (``services.runs.execute``) and sends the next one:
the chain lives in the ``AnalyticsRun`` records. ``acks_late`` redelivers a step whose
worker died; the step is idempotent, so running it again is safe.
"""

from __future__ import annotations

from celery import shared_task

from apps.analytics.services import runs

#: One step stays well under a few minutes; the limits stop a runaway computation.
SOFT_TIME_LIMIT = 4 * 60
TIME_LIMIT = 5 * 60


@shared_task(
    name="analytics.execute_run",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=SOFT_TIME_LIMIT,
    time_limit=TIME_LIMIT,
)
def execute_run(run_id: int) -> int | None:
    """Execute one step, then send the next one. Returns the id of the step sent."""
    following = runs.execute(run_id)
    if following is None:
        return None
    runs.send(following)
    return following.pk


@shared_task(name="analytics.nightly")
def nightly_analytics() -> str:
    """Every night (Celery beat, ``ANALYTICS_NIGHTLY_CRON``): the whole chain, when the
    switch of ``SystemSettings`` is on."""
    return runs.nightly()


@shared_task(name="analytics.fill_forecast_actuals")
def fill_forecast_actuals() -> int:
    """Every morning (Celery beat): the real demand of the forecast weeks that are over,
    even when the nightly analytics are switched off."""
    from apps.analytics.services.forecasts import fill_actuals

    return fill_actuals()
