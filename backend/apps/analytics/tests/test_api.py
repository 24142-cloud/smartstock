"""``analytics/runs/`` and ``analytics/classifications/`` (``endpoints.md`` § 11.1, 11.5)."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.analytics.models import AnalyticsRun, ProductClassification, RunModule, RunStatus
from apps.analytics.services import runs
from apps.analytics.tests.helpers import TODAY, at
from apps.catalog.models import Product

pytestmark = pytest.mark.django_db

RUNS = "/api/v1/analytics/runs/"
CLASSIFICATIONS = "/api/v1/analytics/classifications/"


# ─── Runs ─────────────────────────────────────────────────────────────


def test_admin_triggers_a_run_and_gets_202(
    admin_client: APIClient, catalog: list[Any], django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        response = admin_client.post(RUNS, {"module": "ABC_XYZ"}, format="json")

    assert response.status_code == 202, response.content
    body = response.json()
    assert body["status"] == "QUEUED"
    assert body["module_display"] == "Classification ABC/XYZ"
    assert body["triggered_by"]["full_name"]
    # The eager worker has finished it once the transaction committed.
    detail = admin_client.get(f"{RUNS}{body['id']}/").json()
    assert detail["status"] == "SUCCESS"
    assert detail["status_display"] == "Terminée"
    assert detail["summary"]["classes"]["A"] == 2
    assert detail["summary_text"] == "5\u00a0produits classés : 2 A, 1 B, 2 C."
    assert detail["explanations"][0].startswith("Classe A : 2\u00a0produits")
    assert detail["duration_seconds"] is not None


def test_trigger_all_lists_its_steps(
    admin_client: APIClient, catalog: list[Any], django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        response = admin_client.post(RUNS, {"module": "ALL"}, format="json")

    detail = admin_client.get(f"{RUNS}{response.json()['id']}/").json()
    assert detail["status"] == "SUCCESS"
    assert [step["module"] for step in detail["steps"]] == [
        "ABC_XYZ",
        "FORECAST",
        "REPLENISHMENT",
        "ANOMALIES",
    ]
    assert detail["steps"][0]["status"] == "SUCCESS"
    # Steps are not listed on their own.
    listed = admin_client.get(RUNS).json()
    assert [run["id"] for run in listed["results"]] == [detail["id"]]


def test_trigger_while_one_is_active_is_409(admin_client: APIClient) -> None:
    active = AnalyticsRun.objects.create(module=RunModule.ABC_XYZ, status=RunStatus.RUNNING)

    response = admin_client.post(RUNS, {"module": "ABC_XYZ"}, format="json")

    assert response.status_code == 409
    listed = admin_client.get(RUNS).json()["results"][0]
    assert listed["summary_text"] == ""
    assert listed["explanations"] == []
    assert response.json() == {
        "type": "conflict",
        "detail": f"Une analyse est déjà en cours (exécution n° {active.pk}).",
        "errors": {},
    }


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"module": "NOPE"}, "module"),
        ({}, "module"),
        ({"module": "ABC_XYZ", "parameters": {"classification_months": 2}}, "parameters"),
        ({"module": "ABC_XYZ", "parameters": {"classification_months": 37}}, "parameters"),
    ],
)
def test_invalid_trigger_is_400(admin_client: APIClient, body: dict[str, Any], field: str) -> None:
    response = admin_client.post(RUNS, body, format="json")

    assert response.status_code == 400
    assert response.json()["type"] == "validation_error"
    assert any(key.startswith(field) for key in response.json()["errors"])
    assert not AnalyticsRun.objects.exists()


def test_parameters_override_is_used(
    admin_client: APIClient, catalog: list[Any], django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        response = admin_client.post(
            RUNS,
            {"module": "ABC_XYZ", "parameters": {"classification_months": 6}},
            format="json",
        )

    run = AnalyticsRun.objects.get(pk=response.json()["id"])
    assert run.parameters["classification_months"] == 6
    assert run.summary["period_start"] == "2026-06-01"


def test_manager_cannot_trigger(manager_client: APIClient) -> None:
    response = manager_client.post(RUNS, {"module": "ABC_XYZ"}, format="json")

    assert response.status_code == 403
    assert not AnalyticsRun.objects.exists()


def test_run_list_filters(manager_client: APIClient, admin_user: Any) -> None:
    scheduled = runs.trigger_run(module=RunModule.ALL, enqueue=False)
    AnalyticsRun.objects.filter(pk=scheduled.pk).update(
        status=RunStatus.FAILED, finished_at=at(TODAY)
    )
    AnalyticsRun.objects.filter(parent=scheduled).update(
        status=RunStatus.FAILED, finished_at=at(TODAY)
    )
    manual = runs.trigger_run(module=RunModule.ABC_XYZ, user=admin_user, enqueue=False)

    def ids(query: str) -> list[int]:
        return [run["id"] for run in manager_client.get(f"{RUNS}?{query}").json()["results"]]

    assert ids("") == [manual.pk, scheduled.pk]
    assert ids("module=ALL") == [scheduled.pk]
    assert ids("status=QUEUED,RUNNING") == [manual.pk]
    assert ids(f"triggered_by={admin_user.pk}") == [manual.pk]
    assert ids("scheduled=true") == [scheduled.pk]
    assert ids("ordering=created_at") == [scheduled.pk, manual.pk]


def test_run_list_query_count(
    manager_client: APIClient, django_assert_num_queries: Any, admin_user: Any
) -> None:
    for _ in range(3):
        run = runs.trigger_run(module=RunModule.ALL, user=admin_user, enqueue=False)
        AnalyticsRun.objects.filter(parent=run).update(
            status=RunStatus.SUCCESS, finished_at=at(TODAY)
        )
        AnalyticsRun.objects.filter(pk=run.pk).update(
            status=RunStatus.SUCCESS, finished_at=at(TODAY)
        )

    # count, runs with triggered_by, steps
    with django_assert_num_queries(3):
        response = manager_client.get(RUNS)
    assert response.json()["count"] == 3


# ─── Classifications ──────────────────────────────────────────────────


def test_classifications_default_to_the_latest_run(
    manager_client: APIClient, classified: AnalyticsRun, catalog: list[Any]
) -> None:
    newer = runs.run_now(RunModule.ABC_XYZ)

    body = manager_client.get(CLASSIFICATIONS).json()

    assert body["count"] == 5
    first = body["results"][0]
    assert first["run_id"] == newer.pk
    assert first["product"]["name"] == "Riz parfumé 5 kg"
    assert first["cell"] == "AX"
    assert first["previous_cell"] == "AX"
    assert first["class_changed"] is False
    assert first["advice"].startswith("Commandes régulières")
    assert first["explanation"].startswith("Classe A : ")
    assert first["demand_profile_display"]
    assert [row["consumption_value"] for row in body["results"]] == [
        "6000.00",
        "3600.00",
        "1200.00",
        "720.00",
        "480.00",
    ]
    older = manager_client.get(f"{CLASSIFICATIONS}?run={classified.pk}").json()
    assert {row["run_id"] for row in older["results"]} == {classified.pk}
    assert older["results"][0]["previous_cell"] is None


def test_classifications_are_empty_before_the_first_run(manager_client: APIClient) -> None:
    assert manager_client.get(CLASSIFICATIONS).json()["count"] == 0


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("abc_class=A", [0, 1]),
        ("xyz_class=Y,Z", [2, 4]),
        ("cell=BY", [2]),
        ("cell=ax,cz", [0, 1, 4]),
        ("cell=QQ", []),
        ("needs_attention=false", [0, 1, 2, 3, 4]),
        ("search=sucre", [2]),
        ("ordering=name", [1, 3, 0, 2, 4]),
        ("ordering=-consumption_value", [0, 1, 2, 3, 4]),
        ("ordering=consumption_value", [4, 3, 2, 1, 0]),
    ],
)
def test_classification_filters(
    manager_client: APIClient,
    classified: AnalyticsRun,
    catalog: list[Any],
    query: str,
    expected: list[int],
) -> None:
    body = manager_client.get(f"{CLASSIFICATIONS}?{query}").json()

    assert [row["product"]["id"] for row in body["results"]] == [catalog[i].pk for i in expected]


def test_needs_attention_and_changed(
    manager_client: APIClient, classified: AnalyticsRun, catalog: list[Any]
) -> None:
    # The C product with a single month of demand becomes AZ: high value, unpredictable.
    Product.objects.filter(pk=catalog[4].pk).update(unit_price="1000.00")
    runs.run_now(RunModule.ABC_XYZ)

    attention = manager_client.get(f"{CLASSIFICATIONS}?needs_attention=true").json()
    changed = manager_client.get(f"{CLASSIFICATIONS}?changed=true").json()

    assert [row["cell"] for row in attention["results"]] == ["AZ"]
    assert attention["results"][0]["needs_attention"] is True
    assert {row["product"]["id"] for row in changed["results"]} >= {catalog[4].pk}
    assert all(row["class_changed"] for row in changed["results"])


def test_class_history_of_a_product(
    manager_client: APIClient, classified: AnalyticsRun, catalog: list[Any]
) -> None:
    second = runs.run_now(RunModule.ABC_XYZ)

    body = manager_client.get(f"{CLASSIFICATIONS}?product={catalog[0].pk}&all_runs=true").json()

    assert [row["run_id"] for row in body["results"]] == [second.pk, classified.pk]
    refused = manager_client.get(f"{CLASSIFICATIONS}?all_runs=true")
    assert refused.status_code == 400
    assert "all_runs" in refused.json()["errors"]


def test_classification_list_query_count(
    manager_client: APIClient, classified: AnalyticsRun, django_assert_num_queries: Any
) -> None:
    # latest run, count, rows with product, category and run
    with django_assert_num_queries(3):
        response = manager_client.get(CLASSIFICATIONS)
    assert response.json()["count"] == 5


def test_matrix_has_nine_cells(manager_client: APIClient, classified: AnalyticsRun) -> None:
    body = manager_client.get(f"{CLASSIFICATIONS}matrix/").json()

    assert body["run_id"] == classified.pk
    assert body["period_start"] == "2025-12-01"
    assert body["period_end"] == "2026-11-30"
    assert body["total_value"] == "12000.00"
    assert body["product_count"] == 5
    assert body["explanations"][0].startswith("Classe A : 2\u00a0produits (40,0\u00a0%)")
    cells = {f"{cell['abc_class']}{cell['xyz_class']}": cell for cell in body["cells"]}
    assert list(cells) == ["AX", "AY", "AZ", "BX", "BY", "BZ", "CX", "CY", "CZ"]
    assert cells["AX"]["product_count"] == 2
    assert cells["AX"]["value_share"] == "0.800000"
    assert cells["BY"]["value_share"] == "0.100000"
    assert cells["AY"]["product_count"] == 0
    assert [key for key, cell in cells.items() if cell["needs_attention"]] == ["AY", "AZ", "BZ"]
    assert all(cell["advice"] for cell in body["cells"])


def test_matrix_before_any_run(manager_client: APIClient) -> None:
    body = manager_client.get(f"{CLASSIFICATIONS}matrix/").json()

    assert body["run_id"] is None
    assert body["product_count"] == 0
    assert len(body["cells"]) == 9


def test_matrix_of_an_unknown_run_is_400(manager_client: APIClient) -> None:
    response = manager_client.get(f"{CLASSIFICATIONS}matrix/?run=999")

    assert response.status_code == 400
    assert "run" in response.json()["errors"]


def test_pareto_points(manager_client: APIClient, classified: AnalyticsRun) -> None:
    body = manager_client.get(f"{CLASSIFICATIONS}pareto/").json()

    assert body["run_id"] == classified.pk
    assert body["threshold_a"] == 0.8
    assert body["threshold_b"] == 0.95
    assert [point["cumulative_share"] for point in body["points"]] == [
        "0.500000",
        "0.800000",
        "0.900000",
        "0.960000",
        "1.000000",
    ]
    assert [point["abc_class"] for point in body["points"]] == ["A", "A", "B", "C", "C"]
    assert body["points"][0]["product"]["name"] == "Riz parfumé 5 kg"


def test_classification_results_belong_to_the_run(classified: AnalyticsRun) -> None:
    assert ProductClassification.objects.filter(run=classified).count() == 5
