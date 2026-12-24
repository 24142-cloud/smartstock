"""``reports/*`` endpoints (``endpoints.md`` § 12): roles, formats, validation, preview."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.accounts.tests.factories import UserFactory
from apps.catalog.tests.factories import ProductFactory
from apps.inventory.tests.helpers import receive
from apps.reports import selectors

pytestmark = pytest.mark.django_db

STOCK = "/api/v1/reports/stock-state/"
PERFORMANCE = "/api/v1/reports/product-performance/"
MOVEMENTS = "/api/v1/reports/movements/"
PERIOD = {"date_from": "2026-12-01", "date_to": "2026-12-16"}
REPORTS = [(STOCK, {}), (PERFORMANCE, {}), (MOVEMENTS, PERIOD)]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def errors(response: Any) -> dict[str, list[str]]:
    assert response.status_code == 400, response.content
    assert response["Content-Type"] == "application/json"
    body = response.json()
    assert body["type"] == "validation_error"
    return body["errors"]


# ─── Permissions ──────────────────────────────────────────────────────


@pytest.mark.parametrize(("url", "query"), REPORTS)
@pytest.mark.parametrize("file_format", ["json", "pdf", "xlsx"])
def test_every_role_reads_every_report_in_every_format(
    url: str,
    query: dict[str, str],
    file_format: str,
    admin_client: APIClient,
    manager_client: APIClient,
    shop: dict[str, Any],
) -> None:
    for client in (admin_client, manager_client):
        response = client.get(url, {**query, "format": file_format})
        assert response.status_code == 200, response.content


@pytest.mark.parametrize(("url", "query"), REPORTS)
@pytest.mark.parametrize("file_format", ["json", "pdf"])
def test_anonymous_and_inactive_users_are_refused_in_json(
    url: str, query: dict[str, str], file_format: str
) -> None:
    anonymous = APIClient().get(url, {**query, "format": file_format})
    inactive = APIClient()
    inactive.force_authenticate(UserFactory(is_active=False))
    refused = inactive.get(url, {**query, "format": file_format})

    assert anonymous.status_code == 401
    assert refused.status_code == 403
    assert anonymous["Content-Type"] == refused["Content-Type"] == "application/json"


# ─── Formats ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("url", "query", "stem"),
    [
        (STOCK, {}, "etat-du-stock"),
        (PERFORMANCE, {}, "performance-des-produits"),
        (MOVEMENTS, PERIOD, "mouvements"),
    ],
)
def test_files_have_their_type_and_a_dated_name(
    url: str, query: dict[str, str], stem: str, manager_client: APIClient, shop: dict[str, Any]
) -> None:
    as_pdf = manager_client.get(url, {**query, "format": "pdf"})
    as_xlsx = manager_client.get(url, {**query, "format": "xlsx"})

    assert as_pdf["Content-Type"] == "application/pdf"
    assert as_pdf["Content-Disposition"] == f'attachment; filename="{stem}-2026-12-16.pdf"'
    assert as_pdf.content.startswith(b"%PDF-")
    assert as_xlsx["Content-Type"] == XLSX
    assert as_xlsx["Content-Disposition"] == f'attachment; filename="{stem}-2026-12-16.xlsx"'
    assert as_xlsx.content.startswith(b"PK")  # a zip, as every .xlsx


def test_an_unknown_format_is_a_400(manager_client: APIClient) -> None:
    assert errors(manager_client.get(STOCK, {"format": "docx"})) == {
        "format": ["Format inconnu : choisissez json, pdf ou xlsx."]
    }


# ─── JSON preview ─────────────────────────────────────────────────────


def test_stock_state_json(manager_client: APIClient, shop: dict[str, Any]) -> None:
    body = manager_client.get(STOCK, {"stock_status": "low,out"}).json()

    assert body["title"] == "État du stock"
    assert body["company_name"] == "SmartStock"
    assert body["currency"] == "MRU"
    assert body["generated_at"] == "2026-12-16T10:00:00+00:00"
    assert body["period"] is None
    assert body["filters"] == [{"label": "États", "value": "Stock faible, Rupture"}]
    assert body["totals"][1] == {
        "key": "stock_value",
        "label": "Valeur du stock",
        "kind": "money",
        "value": "100.00",
    }
    table = body["table"]
    assert table["columns"][-1] == {
        "key": "status",
        "label": "État",
        "kind": "choice",
        "choices": {"ok": "En stock", "low": "Stock faible", "out": "Rupture"},
    }
    assert table["rows"][0] == {
        "reference": "MEN-001",
        "name": "Huile",
        "category": "Ménage",
        "supplier": "Sahel Distribution",
        "quantity": 2,
        "min_threshold": 5,
        "unit_price": "50.00",
        "value": "100.00",
        "status": "low",
    }
    assert (table["row_count"], table["rows_truncated"]) == (2, False)
    assert body["sections"][0]["rows"][0]["share"] == "1.0000"


def test_performance_defaults_to_the_last_90_days(
    manager_client: APIClient, shop: dict[str, Any]
) -> None:
    body = manager_client.get(PERFORMANCE).json()

    assert body["period"] == {"date_from": "2026-09-18", "date_to": "2026-12-16"}
    assert body["table"]["rows"][0]["turnover"] is not None
    assert body["totals"][2]["value"] == "3450.00"


def test_movements_preview_shows_the_first_rows(
    manager_client: APIClient, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selectors, "PREVIEW_ROWS", 2)

    table = manager_client.get(MOVEMENTS, PERIOD).json()["table"]

    assert len(table["rows"]) == 2
    assert table["row_count"] == 9
    assert table["rows_truncated"] is True
    assert table["rows"][0]["occurred_at"] == "2026-12-01T09:00:00+00:00"
    assert table["rows"][0]["quantity"] == 40


def test_a_file_longer_than_allowed_is_a_400(
    manager_client: APIClient, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selectors, "MAX_ROWS", {"pdf": 5, "xlsx": 8})

    as_pdf = errors(manager_client.get(MOVEMENTS, {**PERIOD, "format": "pdf"}))
    as_xlsx = errors(manager_client.get(MOVEMENTS, {**PERIOD, "format": "xlsx"}))

    assert as_pdf == {
        "format": [
            "Trop de lignes pour un PDF : 9 lignes, 5 au plus. Réduisez la période, "
            "filtrez, ou téléchargez le fichier Excel."
        ]
    }
    assert as_xlsx["format"][0].startswith("Trop de lignes pour un fichier Excel : 9 lignes")


def test_every_report_refuses_a_file_too_long(
    manager_client: APIClient, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selectors, "MAX_ROWS", {"pdf": 3, "xlsx": 3})

    stock = errors(manager_client.get(STOCK, {"format": "pdf"}))
    performance = errors(manager_client.get(PERFORMANCE, {"format": "xlsx"}))

    assert stock["format"][0].startswith("Trop de lignes pour un PDF : 4 lignes, 3 au plus.")
    assert performance["format"][0].startswith("Trop de lignes pour un fichier Excel : 4 lignes")


def test_the_author_filter_reveals_no_one_who_never_recorded_a_movement(
    manager_client: APIClient, shop: dict[str, Any], admin_user: Any
) -> None:
    author = shop["author"].pk
    accepted = manager_client.get(MOVEMENTS, {**PERIOD, "created_by": author})
    refused = errors(manager_client.get(MOVEMENTS, {**PERIOD, "created_by": admin_user.pk}))

    assert accepted.status_code == 200
    assert accepted.json()["filters"] == [
        {"label": "Saisi par", "value": shop["author"].get_full_name()}
    ]
    assert refused == {"created_by": [f"Utilisateur inconnu : {admin_user.pk}."]}
    assert admin_user.get_full_name() not in str(refused)


# ─── Validation ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("url", "query", "expected"),
    [
        (
            STOCK,
            {"stock_status": "empty"},
            {"stock_status": ["Valeurs possibles : ok, low, out (séparées par des virgules)."]},
        ),
        (
            STOCK,
            {"category": "abc"},
            {"category": ["Identifiants entiers séparés par des virgules."]},
        ),
        (STOCK, {"category": "999"}, {"category": ["Catégorie inconnue : 999."]}),
        (PERFORMANCE, {"supplier": "1,999"}, {"supplier": ["Fournisseur inconnu : 1, 999."]}),
        (
            PERFORMANCE,
            {"date_from": "2026-12-10", "date_to": "2026-12-01"},
            {"date_to": ["La date de fin doit être après la date de début."]},
        ),
        (
            PERFORMANCE,
            {"date_to": "2026-12-17"},
            {"date_to": ["La date de fin ne peut pas être dans le futur."]},
        ),
        (
            PERFORMANCE,
            {"date_from": "2023-12-16", "date_to": "2026-12-16"},
            {"date_from": ["La période ne peut pas dépasser 3 ans."]},
        ),
        (
            MOVEMENTS,
            {},
            {"date_from": ["Choisissez une date."], "date_to": ["Choisissez une date."]},
        ),
        (
            MOVEMENTS,
            {**PERIOD, "movement_type": "IN,MOVE"},
            {
                "movement_type": [
                    "Valeurs possibles : IN, OUT, ADJUSTMENT (séparées par des virgules)."
                ]
            },
        ),
        (
            MOVEMENTS,
            {"date_from": "26/12/2026", "date_to": "2026-12-16"},
            {"date_from": ["Date au format AAAA-MM-JJ."]},
        ),
    ],
)
def test_invalid_queries_are_a_400_on_the_field(
    url: str,
    query: dict[str, str],
    expected: dict[str, list[str]],
    manager_client: APIClient,
    shop: dict[str, Any],
) -> None:
    supplier = shop["supplier"].pk
    if query.get("supplier") == "1,999":
        query = {"supplier": f"{supplier},999"}
        expected = {"supplier": ["Fournisseur inconnu : 999."]}

    assert errors(manager_client.get(url, query)) == expected
    # A file request answers the same error, as JSON.
    assert errors(manager_client.get(url, {**query, "format": "pdf"})) == expected


def test_three_years_exactly_are_accepted(manager_client: APIClient, shop: dict[str, Any]) -> None:
    response = manager_client.get(PERFORMANCE, {"date_from": "2023-12-17", "date_to": "2026-12-16"})

    assert response.status_code == 200


# ─── Queries ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(("url", "query"), REPORTS)
def test_query_count_does_not_grow_with_the_products(
    url: str, query: dict[str, str], manager_client: APIClient, shop: dict[str, Any]
) -> None:
    def count() -> int:
        with CaptureQueriesContext(connection) as queries:
            assert manager_client.get(url, query).status_code == 200
        return len(queries)

    before = count()
    for _ in range(3):
        receive(ProductFactory(supplier=shop["supplier"]), 5, shop["author"])

    assert count() == before
