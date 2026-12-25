"""The detection step and ``analytics/anomalies/`` (``endpoints.md`` § 11.4): what a run
stores, no duplicates on rerun, the review flow, every endpoint × every role, the bell
and the dashboard."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

import pytest
import time_machine
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.analytics.models import (
    AnalyticsRun,
    Anomaly,
    AnomalyStatus,
    RiskLevel,
    RunModule,
    RunStatus,
)
from apps.analytics.services import data, detection, runs
from apps.analytics.services.anomalies import ensemble
from apps.analytics.tests.helpers import TODAY
from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory
from apps.core.models import AuditAction, AuditLog
from apps.inventory.models import MovementType, OutReason, StockMovement

pytestmark = pytest.mark.django_db

URL = "/api/v1/analytics/anomalies/"
ROLES = [("admin_client", 200), ("manager_client", 200), ("api_client", 401)]
HISTORY_DAYS = 160
REQUIRED = "Le commentaire est obligatoire pour"


def moment(day: date, hour: int, minute: int = 0) -> datetime:
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


class History:
    """Movements written with their real entry time (``created_at`` = when they happened):
    detection reads what was entered, when."""

    def __init__(self, product: Product, user: Any) -> None:
        self.product, self.user, self.stock = product, user, 0
        self.rows: list[StockMovement] = []

    def add(
        self,
        when: datetime,
        quantity: int,
        kind: str = MovementType.OUT,
        reason: str | None = OutReason.SALE,
        user: Any = None,
        entered: datetime | None = None,
    ) -> None:
        delta = quantity if kind == MovementType.IN else -quantity
        self.stock += delta
        self.rows.append(
            StockMovement(
                product=self.product,
                movement_type=kind,
                reason=reason if kind == MovementType.OUT else None,
                supplier=self.product.supplier if kind == MovementType.IN else None,
                quantity=quantity,
                quantity_after=self.stock,
                occurred_at=when,
                created_at=entered or when + timedelta(seconds=30),
                created_by=user or self.user,
            )
        )

    def save(self) -> None:
        StockMovement.objects.bulk_create(self.rows)
        Product.objects.filter(pk=self.product.pk).update(quantity=self.stock)


@pytest.fixture
def staff() -> list[Any]:
    return [UserFactory(role=Role.MANAGER) for _ in range(3)]


@pytest.fixture
def history(staff: list[Any]) -> dict[str, Any]:
    """160 days of three sales of 3 units a working day, then a night exit 10 days ago
    and a burst of 6 exits 5 days ago."""
    product = ProductFactory(name="Riz parfumé 5 kg")
    first = TODAY - timedelta(days=HISTORY_DAYS)
    Product.objects.filter(pk=product.pk).update(created_at=moment(first, 8))
    book = History(product, staff[0])
    book.add(moment(first, 8, 30), 5000, MovementType.IN)
    for offset in range(HISTORY_DAYS):
        day = first + timedelta(days=offset)
        if day.weekday() < 5 and day < TODAY:
            for index, hour in enumerate((9, 12, 15)):
                book.add(moment(day, hour, 10 * index), 3, user=staff[index])
    night_day = TODAY - timedelta(days=10)
    while night_day.weekday() >= 5:
        night_day -= timedelta(days=1)
    book.add(moment(night_day, 23, 15), 3, user=staff[1])
    burst_day = TODAY - timedelta(days=5)
    while burst_day.weekday() >= 5:
        burst_day -= timedelta(days=1)
    for index in range(6):
        book.add(moment(burst_day, 10, 40 + 3 * index), 1, user=staff[2])
    book.save()
    return {"product": product, "night_day": night_day, "burst_day": burst_day}


@pytest.fixture
def detected(history: dict[str, Any]) -> AnalyticsRun:
    return runs.run_now(RunModule.ANOMALIES)


def anomaly(kind: str) -> Anomaly:
    return Anomaly.objects.get(kind=kind)


# ─── The step ─────────────────────────────────────────────────────────


def test_a_run_stores_the_anomalies_with_their_explanation(
    detected: AnalyticsRun, history: dict[str, Any], staff: list[Any]
) -> None:
    assert detected.status == RunStatus.SUCCESS
    night = anomaly("OFF_HOURS")
    assert night.movement is not None
    assert night.user == staff[1]
    assert "à 23:15, hors des heures ouvrées" in night.explanation
    assert night.risk_level in RiskLevel.values
    assert night.contributing_factors[0]["source"] == "rule"
    burst = anomaly("BURST")
    assert burst.related_movements.count() == 6
    assert burst.user == staff[2]
    assert burst.risk_level != RiskLevel.LOW
    summary = detected.summary
    assert summary["created"] == Anomaly.objects.count()
    assert summary["kinds"]["BURST"] == 1
    assert summary["ml_used"] is True
    assert summary["scored_until"]
    assert summary["explanations"][0].endswith("faible).")
    assert runs.step_summary_text(RunModule.ANOMALIES, summary).startswith(
        f"{summary['movements']:,}".replace(",", "\u00a0")
    )


def test_a_rerun_never_creates_duplicates(detected: AnalyticsRun) -> None:
    created = Anomaly.objects.count()
    # A second run only scores what was entered since: nothing.
    again = runs.run_now(RunModule.ANOMALIES)
    assert again.summary["movements"] == 0
    assert Anomaly.objects.count() == created
    # Even rescanning the whole history (no previous high-water mark) adds nothing.
    AnalyticsRun.objects.filter(module=RunModule.ANOMALIES).update(summary={})
    rescan = runs.run_now(RunModule.ANOMALIES)
    assert rescan.summary["created"] == 0
    assert rescan.summary["skipped_duplicates"] == created
    assert Anomaly.objects.count() == created


def test_the_next_run_scores_only_the_new_movements(
    detected: AnalyticsRun, history: dict[str, Any], staff: list[Any]
) -> None:
    book = History(history["product"], staff[0])
    book.stock = Product.objects.get(pk=history["product"].pk).quantity
    book.add(timezone.now(), 2)  # entered 30 s after the first run
    book.save()
    with time_machine.travel(timezone.now() + timedelta(minutes=2), tick=True):
        again = runs.run_now(RunModule.ANOMALIES)
    assert again.summary["movements"] == 1


def test_a_stock_that_differs_from_its_movements_is_flagged_once(
    detected: AnalyticsRun, history: dict[str, Any]
) -> None:
    Product.objects.filter(pk=history["product"].pk).update(quantity=F("quantity") + 5)
    runs.run_now(RunModule.ANOMALIES)
    found = anomaly("STOCK_INCONSISTENCY")
    assert found.movement is None
    assert found.risk_level == RiskLevel.HIGH
    assert "écart de +5" in found.explanation
    runs.run_now(RunModule.ANOMALIES)
    assert Anomaly.objects.filter(kind="STOCK_INCONSISTENCY").count() == 1


def test_all_runs_anomaly_detection_last(history: dict[str, Any]) -> None:
    run = runs.run_now(RunModule.ALL)
    assert run.status == RunStatus.SUCCESS
    steps = list(
        run.steps.order_by("finished_at").values_list(  # pyright: ignore[reportAttributeAccessIssue]
            "module", flat=True
        )
    )
    assert steps == ["ABC_XYZ", "FORECAST", "REPLENISHMENT", "ANOMALIES"]
    assert Anomaly.objects.filter(run__parent=run).exists()


def test_without_movements_the_step_has_nothing_to_score() -> None:
    run = runs.run_now(RunModule.ANOMALIES)
    assert run.status == RunStatus.SUCCESS
    assert run.summary["movements"] == 0
    assert run.summary["created"] == 0


def test_a_cleared_reason_is_not_flagged_again(detected: AnalyticsRun, admin_user: Any) -> None:
    night = anomaly("OFF_HOURS")
    detection.review(
        anomaly_id=night.pk, status=AnomalyStatus.JUSTIFIED, comment="Livraison", user=admin_user
    )
    excluded, cleared = data.cleared_reviews()
    movement_id = night.movement.pk  # pyright: ignore[reportOptionalMemberAccess]
    assert movement_id in excluded
    assert ("OFF_HOURS", movement_id) in cleared
    # The same reason under another fingerprint (another window) is still skipped.
    candidate = ensemble.Candidate(
        kind="OFF_HOURS",
        product_id=night.product_id,  # pyright: ignore[reportAttributeAccessIssue]
        movement_id=movement_id,
        related_ids=(),
        user_id=None,
        occurred_at=night.occurred_at,
        score=0.9,
        risk_level="HIGH",
        explanation="",
        factors=[],
        fingerprint="0" * 64,
    )
    kept, skipped = detection._new_candidates([candidate], cleared)
    assert (kept, skipped) == ([], 1)


def test_a_burst_that_grows_after_its_justification_is_reported_again(
    detected: AnalyticsRun, history: dict[str, Any], staff: list[Any], admin_user: Any
) -> None:
    burst = anomaly("BURST")
    detection.review(
        anomaly_id=burst.pk, status=AnomalyStatus.JUSTIFIED, comment="Inventaire", user=admin_user
    )
    book = History(history["product"], staff[2])
    book.stock = Product.objects.get(pk=history["product"].pk).quantity
    now = timezone.now()
    for minute in (58, 59):  # two more exits in the same hour, typed now
        book.add(moment(history["burst_day"], 10, minute), 1, entered=now)
    book.save()
    with time_machine.travel(now + timedelta(minutes=2), tick=True):
        again = runs.run_now(RunModule.ANOMALIES)
    risk_before = burst.risk_level
    burst.refresh_from_db()
    assert again.summary["updated"] == 1
    assert detection.RISK_RANK[burst.risk_level] >= detection.RISK_RANK[risk_before]
    assert burst.status == AnomalyStatus.NEW
    assert burst.related_movements.count() == 8
    assert burst.explanation.startswith("8 ")
    assert Anomaly.objects.filter(kind="BURST").count() == 1


def test_a_grown_group_never_loses_risk(
    detected: AnalyticsRun, history: dict[str, Any], staff: list[Any]
) -> None:
    burst = anomaly("BURST")
    Anomaly.objects.filter(pk=burst.pk).update(risk_level="HIGH", score="0.9900")
    book = History(history["product"], staff[2])
    book.stock = Product.objects.get(pk=history["product"].pk).quantity
    now = timezone.now()
    book.add(moment(history["burst_day"], 10, 58), 1, entered=now)
    book.save()
    with time_machine.travel(now + timedelta(minutes=2), tick=True):
        runs.run_now(RunModule.ANOMALIES)
    burst.refresh_from_db()
    assert (burst.risk_level, str(burst.score)) == ("HIGH", "0.9900")
    assert burst.related_movements.count() == 7


def test_a_group_is_cleared_only_if_all_its_movements_were() -> None:
    candidate = ensemble.Candidate(
        kind="BURST",
        product_id=1,
        movement_id=None,
        related_ids=(10, 11, 12),
        user_id=None,
        occurred_at=timezone.now(),
        score=0.9,
        risk_level="HIGH",
        explanation="",
        factors=[],
        fingerprint="1" * 64,
    )
    partly = {("BURST", 10), ("BURST", 11)}
    assert detection._new_candidates([candidate], partly) == ([candidate], 0)
    every = {*partly, ("BURST", 12)}
    assert detection._new_candidates([candidate], every) == ([], 1)


def test_a_manager_cannot_clear_an_anomaly_on_their_own_movements(
    detected: AnalyticsRun, staff: list[Any]
) -> None:
    burst = anomaly("BURST")  # six exits by staff[2]
    client = APIClient()
    client.force_authenticate(staff[2])
    response = client.post(
        f"{URL}{burst.pk}/review/", {"status": "JUSTIFIED", "comment": "C'était moi."}
    )
    assert response.status_code == 403
    assert response.json()["type"] == "permission_denied"
    assert "vos propres mouvements" in response.json()["detail"]
    burst.refresh_from_db()
    assert burst.status == AnomalyStatus.NEW
    # Confirming is always allowed, and a colleague may clear it.
    assert client.post(f"{URL}{burst.pk}/review/", {"status": "CONFIRMED"}).status_code == 200
    colleague = APIClient()
    colleague.force_authenticate(staff[0])
    cleared = colleague.post(
        f"{URL}{burst.pk}/review/", {"status": "FALSE_POSITIVE", "comment": "Inventaire."}
    )
    assert cleared.status_code == 200


def test_only_an_admin_changes_an_admin_verdict(
    detected: AnalyticsRun, admin_client: APIClient, manager_client: APIClient
) -> None:
    night = anomaly("OFF_HOURS")
    admin_client.post(f"{URL}{night.pk}/review/", {"status": "CONFIRMED"})
    response = manager_client.post(
        f"{URL}{night.pk}/review/", {"status": "JUSTIFIED", "comment": "Livraison tardive."}
    )
    assert response.status_code == 403
    assert "administrateur" in response.json()["detail"]
    again = admin_client.post(
        f"{URL}{night.pk}/review/", {"status": "JUSTIFIED", "comment": "Livraison tardive."}
    )
    assert again.status_code == 200


def test_the_labels_are_never_read_by_detection() -> None:
    """The ground truth of the evaluation is read by ``evaluate_models`` only."""
    import inspect

    from apps.analytics.services.anomalies import base, ml, rules

    for module in (detection, base, ml, rules, ensemble):
        assert "injected_anomalies" not in inspect.getsource(module)


# ─── Endpoints × roles ────────────────────────────────────────────────


@pytest.mark.parametrize(("client_name", "status"), ROLES)
def test_every_role_reads_the_anomalies(
    request: pytest.FixtureRequest, detected: AnalyticsRun, client_name: str, status: int
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    assert client.get(URL).status_code == status
    assert client.get(f"{URL}{anomaly('BURST').pk}/").status_code == status


@pytest.mark.parametrize(("client_name", "status"), ROLES)
def test_every_role_reviews_an_anomaly(
    request: pytest.FixtureRequest, detected: AnalyticsRun, client_name: str, status: int
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    response = client.post(f"{URL}{anomaly('BURST').pk}/review/", {"status": "CONFIRMED"})
    assert response.status_code == status


def test_the_list_and_the_detail(admin_client: APIClient, detected: AnalyticsRun) -> None:
    body = admin_client.get(URL).json()
    assert body["count"] == Anomaly.objects.count()
    first = body["results"][0]
    assert {"kind_display", "risk_level_display", "status_display", "contributing_factors"} <= set(
        first
    )
    occurred = [row["occurred_at"] for row in body["results"]]
    assert occurred == sorted(occurred, reverse=True)
    burst = admin_client.get(f"{URL}{anomaly('BURST').pk}/").json()
    assert len(burst["related_movements"]) == 6
    assert burst["related_movements"][0]["created_by"]["full_name"]
    assert burst["status"] == "NEW"
    assert burst["product"]["name"] == "Riz parfumé 5 kg"


def test_the_filters(
    admin_client: APIClient, detected: AnalyticsRun, history: dict[str, Any]
) -> None:
    total = Anomaly.objects.count()
    assert admin_client.get(URL, {"kind": "BURST"}).json()["count"] == 1
    assert admin_client.get(URL, {"kind": "BURST,OFF_HOURS"}).json()["count"] == 2
    assert admin_client.get(URL, {"status": "NEW"}).json()["count"] == total
    assert admin_client.get(URL, {"status": "CONFIRMED"}).json()["count"] == 0
    high = Anomaly.objects.filter(risk_level=RiskLevel.HIGH).count()
    assert admin_client.get(URL, {"risk_level": "HIGH"}).json()["count"] == high
    assert admin_client.get(URL, {"product": history["product"].pk}).json()["count"] == total
    day = history["burst_day"].isoformat()
    burst_day = admin_client.get(URL, {"date_from": day, "date_to": day}).json()
    assert [row["kind"] for row in burst_day["results"]] == ["BURST"]
    assert admin_client.get(URL, {"run": detected.pk}).json()["count"] == total
    scores = [
        row["score"] for row in admin_client.get(URL, {"ordering": "-score"}).json()["results"]
    ]
    assert scores == sorted(scores, key=float, reverse=True)
    wrong = admin_client.get(URL, {"date_from": "2026-12-10", "date_to": "2026-12-01"})
    assert wrong.status_code == 400


def test_the_list_has_no_n_plus_one(
    admin_client: APIClient, detected: AnalyticsRun, django_assert_max_num_queries: Any
) -> None:
    with django_assert_max_num_queries(6):
        admin_client.get(URL, {"page_size": 100})


# ─── Review ───────────────────────────────────────────────────────────


def test_a_review_is_recorded_and_audited(
    manager_client: APIClient, manager_user: Any, detected: AnalyticsRun
) -> None:
    target = anomaly("BURST")
    response = manager_client.post(
        f"{URL}{target.pk}/review/",
        {"status": "JUSTIFIED", "comment": "Inventaire tournant du rayon."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "JUSTIFIED"
    assert body["status_display"] == "Justifiée"
    assert body["reviewed_by"]["id"] == manager_user.pk
    assert body["review_comment"] == "Inventaire tournant du rayon."
    entry = AuditLog.objects.get(action=AuditAction.ANOMALY_REVIEW)
    assert entry.actor == manager_user
    assert entry.changes["status"] == ["NEW", "JUSTIFIED"]
    # It may be reviewed again.
    again = manager_client.post(f"{URL}{target.pk}/review/", {"status": "CONFIRMED"})
    assert again.json()["status"] == "CONFIRMED"
    assert AuditLog.objects.filter(action=AuditAction.ANOMALY_REVIEW).count() == 2


@pytest.mark.parametrize(
    ("payload", "field", "message"),
    [
        ({"status": "JUSTIFIED"}, "comment", f"{REQUIRED} une anomalie justifiée."),
        ({"status": "FALSE_POSITIVE", "comment": " "}, "comment", f"{REQUIRED} une fausse alerte."),
        ({"status": "NEW"}, "status", "Choisissez Confirmée, Justifiée ou Fausse alerte."),
        ({}, "status", "Choisissez le résultat de la vérification."),
    ],
    ids=["justified-without-comment", "blank-comment", "new", "missing"],
)  # fmt: skip
def test_a_review_needs_a_status_and_sometimes_a_comment(
    admin_client: APIClient, detected: AnalyticsRun, payload: dict, field: str, message: str
) -> None:
    response = admin_client.post(f"{URL}{anomaly('BURST').pk}/review/", payload)
    assert response.status_code == 400
    body = response.json()
    assert body["type"] == "validation_error"
    assert body["errors"][field] == [message]
    assert anomaly("BURST").status == AnomalyStatus.NEW


def test_an_unknown_anomaly_is_404(admin_client: APIClient) -> None:
    assert admin_client.get(f"{URL}999/").status_code == 404
    assert admin_client.post(f"{URL}999/review/", {"status": "CONFIRMED"}).status_code == 404


def test_the_database_refuses_a_justification_without_comment(detected: AnalyticsRun) -> None:
    target = anomaly("BURST")
    with pytest.raises(IntegrityError), transaction.atomic():
        Anomaly.objects.filter(pk=target.pk).update(
            status=AnomalyStatus.JUSTIFIED, reviewed_at=timezone.now()
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Anomaly.objects.filter(pk=target.pk).update(status=AnomalyStatus.CONFIRMED)


# ─── Bell and dashboard ───────────────────────────────────────────────


def _make_high(kind: str) -> Anomaly:
    target = anomaly(kind)
    Anomaly.objects.filter(pk=target.pk).update(risk_level=RiskLevel.HIGH, score="0.9000")
    return target


def test_new_high_risk_anomalies_ring_the_bell(
    admin_client: APIClient, detected: AnalyticsRun
) -> None:
    Anomaly.objects.update(risk_level=RiskLevel.MEDIUM)
    target = _make_high("BURST")
    body = admin_client.get("/api/v1/notifications/summary/").json()
    assert body["new_high_risk_anomalies_count"] == 1
    item = next(item for item in body["items"] if item["kind"] == "ANOMALY")
    assert item == {
        "kind": "ANOMALY",
        "id": target.pk,
        "severity": "danger",
        "title": "Anomalie à risque élevé",
        "message": f"Riz parfumé 5 kg : {target.explanation}",
        "created_at": item["created_at"],
        "link": f"/anomalies/{target.pk}",
    }
    admin_client.post(f"{URL}{target.pk}/review/", {"status": "CONFIRMED"})
    after = admin_client.get("/api/v1/notifications/summary/").json()
    assert after["new_high_risk_anomalies_count"] == 0


def test_the_dashboard_lists_the_new_high_risk_anomalies(
    admin_client: APIClient, detected: AnalyticsRun
) -> None:
    Anomaly.objects.update(risk_level=RiskLevel.MEDIUM)
    target = _make_high("OFF_HOURS")
    group = admin_client.get("/api/v1/dashboard/summary/").json()["to_process"][
        "high_risk_anomalies"
    ]
    assert group["count"] == 1
    assert group["run_id"] == detected.pk
    assert group["items"][0]["id"] == target.pk


def test_before_any_detection_the_dashboard_group_is_empty(admin_client: APIClient) -> None:
    group = admin_client.get("/api/v1/dashboard/summary/").json()["to_process"][
        "high_risk_anomalies"
    ]
    assert group == {"count": 0, "run_id": None, "items": []}


# ─── Evaluation ───────────────────────────────────────────────────────


def test_the_evaluation_scores_the_history_against_the_labels(
    history: dict[str, Any], tmp_path: Any
) -> None:
    from django.core.management import call_command

    from apps.analytics.services import evaluation

    burst = list(
        StockMovement.objects.filter(
            occurred_at__date=history["burst_day"], quantity=1
        ).values_list("pk", flat=True)
    )
    labels = tmp_path / "labels.csv"
    labels.write_text(
        "movement_id,kind\n" + "".join(f"{pk},BURST\n" for pk in burst), encoding="utf-8"
    )
    assert evaluation.load_labels(labels) == dict.fromkeys(burst, "BURST")
    call_command(
        "evaluate_models",
        f"--as-of={TODAY.isoformat()}",
        f"--labels={labels}",
        f"--output={tmp_path}",
    )
    import json

    metrics = json.loads((tmp_path / "anomalies_metrics.json").read_text(encoding="utf-8"))
    rules = metrics["methods"]["rules"]
    assert metrics["anomalies"] == 6
    assert rules["default"]["recall"] == 1.0
    assert rules["recall_by_kind"] == {"BURST": 1.0}
    assert metrics["methods"]["ensemble"]["best"]["f1"] > 0
    assert (tmp_path / "img" / "anomalies_pr_curve.png").stat().st_size > 1000
    report = (tmp_path / "anomalies.md").read_text(encoding="utf-8")
    assert "| Règles seules |" in report
    # Evaluating writes nothing in the database.
    assert not Anomaly.objects.exists()


def test_the_command_runs_the_detection(history: dict[str, Any]) -> None:
    from io import StringIO

    from django.core.management import call_command

    out = StringIO()
    call_command("detect_anomalies", stdout=out)
    assert Anomaly.objects.filter(kind="BURST").exists()
    assert "anomalie" in out.getvalue()
