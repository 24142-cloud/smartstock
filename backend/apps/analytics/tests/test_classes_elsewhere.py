"""The ABC/XYZ classes where they are used outside /classification: products, the
dashboard's « Produits à surveiller » and the product performance report."""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.analytics.models import AnalyticsRun, RunModule
from apps.analytics.services import runs
from apps.catalog.models import Product

pytestmark = pytest.mark.django_db


def test_products_carry_their_current_class(
    manager_client: APIClient, classified: AnalyticsRun, catalog: list[Any]
) -> None:
    body = manager_client.get("/api/v1/products/?abc_class=A&ordering=name").json()

    assert [row["id"] for row in body["results"]] == [catalog[1].pk, catalog[0].pk]
    assert {(row["abc_class"], row["xyz_class"]) for row in body["results"]} == {("A", "X")}
    zed = manager_client.get("/api/v1/products/?xyz_class=Z").json()
    assert [row["id"] for row in zed["results"]] == [catalog[4].pk]
    detail = manager_client.get(f"/api/v1/products/{catalog[2].pk}/").json()
    assert (detail["abc_class"], detail["xyz_class"]) == ("B", "Y")


def test_products_have_no_class_before_the_first_run(
    manager_client: APIClient, catalog: list[Any]
) -> None:
    row = manager_client.get("/api/v1/products/").json()["results"][0]

    assert row["abc_class"] is None
    assert row["xyz_class"] is None


def test_dashboard_lists_products_to_watch(
    manager_client: APIClient, classified: AnalyticsRun, catalog: list[Any]
) -> None:
    empty = manager_client.get("/api/v1/dashboard/summary/").json()
    assert empty["to_process"]["watch_products"] == {
        "count": 0,
        "run_id": classified.pk,
        "items": [],
    }
    Product.objects.filter(pk=catalog[4].pk).update(unit_price="1000.00")
    latest = runs.run_now(RunModule.ABC_XYZ)

    watch = manager_client.get("/api/v1/dashboard/summary/").json()["to_process"]["watch_products"]

    assert watch["run_id"] == latest.pk
    assert watch["count"] >= 1
    first = watch["items"][0]
    assert first["product"]["id"] == catalog[4].pk
    assert first["class_changed"] is True
    assert first["cell"] == "AZ"


def test_performance_report_has_the_class_column_and_filter(
    manager_client: APIClient, classified: AnalyticsRun, catalog: list[Any]
) -> None:
    query = "date_from=2026-12-01&date_to=2026-12-15"
    body = manager_client.get(f"/api/v1/reports/product-performance/?{query}").json()

    assert "abc_xyz" in [column["key"] for column in body["table"]["columns"]]
    classes = {row["reference"]: row["abc_xyz"] for row in body["table"]["rows"]}
    assert classes[catalog[2].reference] == "BY"

    filtered = manager_client.get(
        f"/api/v1/reports/product-performance/?{query}&abc_class=A"
    ).json()
    assert {row["abc_xyz"] for row in filtered["table"]["rows"]} == {"AX"}
    assert {"label": "Classes ABC", "value": "A"} in filtered["filters"]

    workbook = manager_client.get(
        f"/api/v1/reports/product-performance/?{query}&format=xlsx&abc_class=B"
    )
    sheets = load_workbook(_bytes(workbook)).worksheets
    values = [cell for sheet in sheets for row in sheet.iter_rows(values_only=True) for cell in row]
    assert "Classe" in values
    assert "BY" in values


def test_performance_report_refuses_an_unknown_class(manager_client: APIClient) -> None:
    response = manager_client.get("/api/v1/reports/product-performance/?abc_class=D")

    assert response.status_code == 400
    assert "abc_class" in response.json()["errors"]


def _bytes(response: Any) -> BytesIO:
    content = b"".join(response.streaming_content) if response.streaming else response.content
    return BytesIO(content)
