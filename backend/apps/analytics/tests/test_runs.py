"""Run lifecycle, chaining, failures, the one-active-run rule, idempotence, class changes
and the nightly trigger (Celery runs eagerly in tests)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
import time_machine
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.analytics.models import AnalyticsRun, ProductClassification, RunModule, RunStatus
from apps.analytics.services import classification, runs
from apps.analytics.tasks import execute_run, nightly_analytics
from apps.analytics.tests.helpers import TODAY, at, demand_product
from apps.core.models import AuditAction, AuditLog, SystemSettings
from apps.inventory.models import Alert, AlertType

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen() -> Iterator[None]:
    with time_machine.travel(at(TODAY, 12), tick=True):
        yield


@pytest.fixture
def user() -> Any:
    return UserFactory(role=Role.MANAGER)


@pytest.fixture
def catalog(user: Any) -> list[Any]:
    """Five products; values 6 000, 3 600, 1 200, 720, 480 → A, A, B, C, C."""
    return [
        demand_product([50] * 12, price="10.00", user=user),
        demand_product([30] * 12, price="10.00", user=user),
        demand_product([0, 20] * 6, price="10.00", user=user),
        demand_product([6] * 12, price="10.00", user=user),
        demand_product([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 48], price="10.00", user=user),
    ]


def _classes(run: AnalyticsRun) -> dict[int, str]:
    rows = ProductClassification.objects.filter(run=run)
    return {row.product_id: row.cell for row in rows}  # pyright: ignore[reportAttributeAccessIssue]


# ─── Lifecycle ────────────────────────────────────────────────────────


def test_triggered_run_goes_queued_running_success(
    catalog: list[Any], admin_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    seen: list[str] = []
    original = classification.run_abc_xyz

    def spy(run: AnalyticsRun) -> dict[str, Any]:
        seen.append(AnalyticsRun.objects.get(pk=run.pk).status)
        return original(run)

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        run = runs.trigger_run(module=RunModule.ABC_XYZ, user=admin_user)
    assert run.status == RunStatus.QUEUED
    assert run.parameters["classification_months"] == 12

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(classification, "run_abc_xyz", spy)
        for callback in callbacks:
            callback()

    run.refresh_from_db()
    assert seen == [RunStatus.RUNNING]
    assert run.status == RunStatus.SUCCESS
    assert run.started_at is not None
    assert run.finished_at is not None
    assert run.celery_task_id
    assert run.duration_seconds is not None
    assert run.summary["classes"] == {"A": 2, "B": 1, "C": 2, "X": 3, "Y": 1, "Z": 1}
    assert run.summary["period_start"] == "2025-12-01"
    assert run.summary["period_end"] == "2026-11-30"
    assert _classes(run) == {
        catalog[0].pk: "AX",
        catalog[1].pk: "AX",
        catalog[2].pk: "BY",
        catalog[3].pk: "CX",
        catalog[4].pk: "CZ",
    }
    audit = AuditLog.objects.get(action=AuditAction.ANALYTICS_RUN)
    assert audit.actor == admin_user
    assert audit.target_id == run.pk


def test_all_chain_runs_its_steps_and_aggregates(catalog: list[Any]) -> None:
    run = runs.run_now(RunModule.ALL)

    assert run.status == RunStatus.SUCCESS
    steps = list(run.steps.order_by("pk"))  # pyright: ignore[reportAttributeAccessIssue]
    assert [step.module for step in steps] == list(runs.CHAIN)
    assert all(step.status == RunStatus.SUCCESS for step in steps)
    assert run.summary[RunModule.ABC_XYZ]["products"] == 5
    assert runs.summary_text(run).startswith(
        "5\u00a0produits classés : 2 A, 1 B, 2 C. 5\u00a0produits prévus"
    )
    # The classification's sentences, then the forecasts'.
    explanations = runs.explanations(run)
    assert len(explanations) > 6
    assert explanations[6].startswith("Demande prévue")
    # Results belong to the step, which is what « the latest ABC/XYZ run » finds.
    assert ProductClassification.objects.filter(run=steps[0]).count() == 5


def test_failure_is_recorded_and_fails_the_chain(
    catalog: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(run: AnalyticsRun) -> dict[str, Any]:
        raise ValueError("données illisibles")

    monkeypatch.setattr(classification, "run_abc_xyz", broken)
    monkeypatch.setattr(runs, "CHAIN", (RunModule.ABC_XYZ, RunModule.ABC_XYZ))
    parent = AnalyticsRun.objects.create(module=RunModule.ALL, parameters={})
    first = AnalyticsRun.objects.create(parent=parent, module=RunModule.ABC_XYZ, parameters={})
    # A second queued step (another module in real chains): it must not run.
    second = AnalyticsRun.objects.create(parent=parent, module=RunModule.FORECAST, parameters={})

    assert runs.execute(first.pk) is None

    first.refresh_from_db()
    second.refresh_from_db()
    parent.refresh_from_db()
    assert first.status == RunStatus.FAILED
    # The exception text stays in the server log: every role reads the run.
    assert first.error == runs.UNEXPECTED_ERROR
    assert "illisibles" not in first.error
    assert second.status == RunStatus.FAILED
    assert second.error == runs.PREVIOUS_STEP_FAILED
    assert parent.status == RunStatus.FAILED
    assert "Classification ABC/XYZ" in parent.error
    assert parent.finished_at is not None
    assert runs.summary_text(parent).startswith("L'étape « Classification ABC/XYZ » a échoué")
    assert runs.explanations(parent) == []


def test_failed_run_frees_the_module(catalog: list[Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        classification, "run_abc_xyz", lambda run: (_ for _ in ()).throw(RuntimeError("x"))
    )
    failed = runs.run_now(RunModule.ABC_XYZ)
    monkeypatch.undo()

    assert failed.status == RunStatus.FAILED
    assert runs.run_now(RunModule.ABC_XYZ).status == RunStatus.SUCCESS


def test_command_fails_loudly_on_a_failed_run(
    catalog: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from django.core.management.base import CommandError

    monkeypatch.setattr(
        classification, "run_abc_xyz", lambda run: (_ for _ in ()).throw(RuntimeError("panne"))
    )

    with pytest.raises(CommandError, match="Erreur inattendue"):
        call_command("compute_abc_xyz")


# ─── One active run per module ────────────────────────────────────────


def test_second_trigger_while_active_is_refused(admin_user: Any) -> None:
    active = runs.trigger_run(module=RunModule.ABC_XYZ, user=admin_user, enqueue=False)

    with pytest.raises(runs.RunAlreadyActiveError) as error:
        runs.trigger_run(module=RunModule.ABC_XYZ, user=admin_user, enqueue=False)
    assert error.value.message == f"Une analyse est déjà en cours (exécution n° {active.pk})."
    with pytest.raises(runs.RunAlreadyActiveError):
        runs.trigger_run(module=RunModule.ALL, user=admin_user, enqueue=False)


def test_module_is_refused_while_a_chain_is_active(admin_user: Any) -> None:
    chain = runs.trigger_run(module=RunModule.ALL, user=admin_user, enqueue=False)

    with pytest.raises(runs.RunAlreadyActiveError) as error:
        runs.trigger_run(module=RunModule.ABC_XYZ, user=admin_user, enqueue=False)
    assert error.value.run_id == chain.pk


def test_database_refuses_two_active_runs_of_a_module() -> None:
    AnalyticsRun.objects.create(module=RunModule.ABC_XYZ)

    with pytest.raises(IntegrityError), transaction.atomic():
        AnalyticsRun.objects.create(module=RunModule.ABC_XYZ, status=RunStatus.RUNNING)


def test_stale_run_is_expired_before_a_new_trigger(admin_user: Any) -> None:
    stale = AnalyticsRun.objects.create(module=RunModule.ABC_XYZ, status=RunStatus.RUNNING)
    AnalyticsRun.objects.filter(pk=stale.pk).update(
        created_at=timezone.now() - timedelta(minutes=31)
    )

    fresh = runs.trigger_run(module=RunModule.ABC_XYZ, user=admin_user, enqueue=False)

    stale.refresh_from_db()
    assert stale.status == RunStatus.FAILED
    assert stale.error == runs.STALE_MESSAGE
    assert fresh.status == RunStatus.QUEUED


# ─── Idempotence ──────────────────────────────────────────────────────


def test_step_run_twice_does_not_duplicate_results(catalog: list[Any]) -> None:
    run = runs.trigger_run(module=RunModule.ABC_XYZ, enqueue=False)
    classification.run_abc_xyz(run)

    classification.run_abc_xyz(run)

    assert ProductClassification.objects.filter(run=run).count() == 5


def test_finished_step_delivered_again_is_skipped(catalog: list[Any]) -> None:
    run = runs.run_now(RunModule.ABC_XYZ)
    finished_at = run.finished_at

    assert execute_run(run.pk) is None

    run.refresh_from_db()
    assert run.finished_at == finished_at
    assert ProductClassification.objects.filter(run=run).count() == 5


# ─── Transitions and the CLASS_CHANGE alert ──────────────────────────


def test_transitions_compare_with_the_previous_run(catalog: list[Any], user: Any) -> None:
    first = runs.run_now(RunModule.ABC_XYZ)
    assert not ProductClassification.objects.filter(
        run=first, previous_abc_class__isnull=False
    ).exists()
    # The top product loses most of its value: it becomes a C product.
    from apps.catalog.models import Product

    Product.objects.filter(pk=catalog[0].pk).update(unit_price="0.10")

    second = runs.run_now(RunModule.ABC_XYZ)

    moved = ProductClassification.objects.get(run=second, product=catalog[0])
    assert (moved.previous_abc_class, moved.previous_xyz_class) == ("A", "X")
    assert moved.cell == "CX"
    assert moved.class_changed
    assert second.summary["changed"] >= 1
    assert "de classe." in runs.summary_text(second)
    alert = Alert.objects.get(product=catalog[0], type=AlertType.CLASS_CHANGE)
    assert alert.message.endswith("passe de la classe AX à CX.")
    assert alert.context == {"run_id": second.pk, "previous": "AX", "current": "CX"}
    # A C product whose cell does not change raises nothing.
    assert not Alert.objects.filter(product=catalog[4], type=AlertType.CLASS_CHANGE).exists()


def test_class_change_alert_is_refreshed_not_duplicated(catalog: list[Any]) -> None:
    from apps.catalog.models import Product

    runs.run_now(RunModule.ABC_XYZ)
    Product.objects.filter(pk=catalog[0].pk).update(unit_price="0.10")
    runs.run_now(RunModule.ABC_XYZ)
    Product.objects.filter(pk=catalog[0].pk).update(unit_price="10.00")

    third = runs.run_now(RunModule.ABC_XYZ)

    alerts = Alert.objects.filter(product=catalog[0], type=AlertType.CLASS_CHANGE)
    assert alerts.count() == 1
    assert alerts.get().context["run_id"] == third.pk
    assert alerts.get().context["current"] == "AX"


# ─── Parameters, commands and the nightly run ────────────────────────


def test_parameters_copy_settings_and_accept_overrides(catalog: list[Any]) -> None:
    settings = SystemSettings.load()
    settings.abc_threshold_a = "0.500"
    settings.save()

    run = runs.run_now(RunModule.ABC_XYZ, parameters={"classification_months": 3})

    assert run.parameters["abc_threshold_a"] == 0.5
    assert run.summary["period_start"] == "2026-09-01"
    assert run.summary["classes"]["A"] == 1


def test_as_of_sets_the_period(catalog: list[Any]) -> None:
    run = runs.run_now(RunModule.ABC_XYZ, parameters={"as_of": "2026-07-03"})

    assert (run.summary["period_start"], run.summary["period_end"]) == ("2025-07-01", "2026-06-30")


def test_commands_print_the_explanations(catalog: list[Any], capsys: Any) -> None:
    call_command("compute_abc_xyz")
    call_command("run_all_analytics", as_of=TODAY)

    output = capsys.readouterr().out
    assert output.count("terminée.") == 2
    assert "Classe A : 2\u00a0produits (40,0\u00a0%) représentent" in output
    assert AnalyticsRun.objects.filter(triggered_by__isnull=True, parent__isnull=True).count() == 2


def test_nightly_run_follows_the_settings_switch(catalog: list[Any]) -> None:
    settings = SystemSettings.load()
    settings.nightly_analytics_enabled = False
    settings.save()
    assert nightly_analytics() == "Analyse nocturne désactivée."
    assert not AnalyticsRun.objects.exists()

    settings.nightly_analytics_enabled = True
    settings.save()
    message = nightly_analytics()

    run = AnalyticsRun.objects.get(module=RunModule.ALL)
    assert message == f"Exécution n° {run.pk} mise en file."
    assert run.triggered_by is None


def test_nightly_run_skips_when_one_is_active() -> None:
    settings = SystemSettings.load()
    settings.nightly_analytics_enabled = True
    settings.save()
    active = AnalyticsRun.objects.create(module=RunModule.ABC_XYZ)

    assert nightly_analytics() == f"Une analyse est déjà en cours (exécution n° {active.pk})."


def test_beat_schedules_the_nightly_run() -> None:
    from django.conf import settings

    entry = settings.CELERY_BEAT_SCHEDULE["nightly-analytics"]
    assert entry["task"] == "analytics.nightly"
    schedule = entry["schedule"]
    assert schedule.hour == {2}  # pyright: ignore[reportAttributeAccessIssue]
    assert schedule.minute == {0}  # pyright: ignore[reportAttributeAccessIssue]
