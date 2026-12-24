"""PDF and Excel files of the reports: they open, hold the expected pages, sheets and
values, with French formats."""

from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pypdfium2 as pdfium
import pytest
from openpyxl import load_workbook

from apps.core import formatting as fr
from apps.reports import excel, pdf, selectors

pytestmark = pytest.mark.django_db

NBSP = "\u00a0"


def pdf_pages(content: bytes) -> list[str]:
    document = pdfium.PdfDocument(content)
    try:
        return [document[index].get_textpage().get_text_bounded() for index in range(len(document))]
    finally:
        document.close()


def compact(text: str) -> str:
    """Text extraction keeps no-break spaces and line ends: compare on plain spaces."""
    return " ".join(text.replace(NBSP, " ").split())


# ─── French formats ───────────────────────────────────────────────────


def test_french_number_formats() -> None:
    assert fr.number(1234567) == f"1{NBSP}234{NBSP}567"
    assert fr.number(Decimal("1950"), 2) == f"1{NBSP}950,00"
    assert fr.number(Decimal("2.45"), 1) == "2,5"
    assert fr.number(-3) == "\u22123"
    assert fr.signed(12) == "+12"
    assert fr.percent(Decimal("0.4250")) == f"42,5{NBSP}%"
    assert fr.money(Decimal("12345.5"), "MRU") == f"12{NBSP}345,50{NBSP}MRU"
    assert fr.period(date(2026, 12, 1), date(2026, 12, 16)) == "Du 01/12/2026 au 16/12/2026"


# ─── PDF ──────────────────────────────────────────────────────────────


def test_stock_state_pdf(shop: dict[str, Any]) -> None:
    pages = pdf_pages(pdf.render(selectors.stock_state()))

    first = compact(pages[0])
    assert len(pages) == 2
    assert first.startswith("État du stock Situation au")
    assert "SmartStock État du stock Généré le 16/12/2026 à 10:00" in first  # page header
    assert "Situation au 16/12/2026 à 10:00" in first
    assert "1 560,00 MRU" in first
    assert "Valeur du stock par catégorie" in first
    assert "Page 1 sur 2" in first
    last = compact(pages[-1])
    assert "Produits (4)" in last
    assert "ALI-001 Riz Épicerie Sahel Distribution 13 10 100,00 1 300,00 En stock" in last
    assert "Rupture" in last
    assert "Page 2 sur 2" in last


def test_performance_and_movements_pdfs(shop: dict[str, Any]) -> None:
    performance = compact(
        " ".join(
            pdf_pages(
                pdf.render(
                    selectors.product_performance(
                        date_from=date(2026, 12, 8), date_to=date(2026, 12, 16)
                    )
                )
            )
        )
    )
    history = compact(
        " ".join(
            pdf_pages(
                pdf.render(
                    selectors.movements(date_from=date(2026, 12, 1), date_to=date(2026, 12, 16))
                )
            )
        )
    )

    assert "Du 08/12/2026 au 16/12/2026" in performance
    assert "ALI-001 Riz Épicerie 25 2 500,00 31,1 0,8 13 4 0" in performance
    assert "Jours de rupture : jours où le stock a été nul" in performance
    assert "Mouvements (9)" in history
    assert "Sorties par motif" in history
    assert "16/12/2026 09:00 Ajustement — ALI-001 Riz +1 13" in history


def test_a_report_without_rows_still_prints(db: None) -> None:
    pages = pdf_pages(pdf.render(selectors.stock_state()))

    assert len(pages) == 1
    assert "Aucun produit actif pour ces filtres." in compact(pages[0])


# ─── Excel ────────────────────────────────────────────────────────────


def workbook(content: bytes) -> Any:
    return load_workbook(io.BytesIO(content))


def test_stock_state_workbook(shop: dict[str, Any]) -> None:
    book = workbook(excel.render(selectors.stock_state()))

    assert book.sheetnames == ["Synthèse", "Produits", "Par catégorie"]
    summary = book["Synthèse"]
    assert summary["A1"].value == "État du stock"
    assert summary["A2"].value == "SmartStock"
    assert summary["B5"].value == datetime(2026, 12, 16, 10, 0)
    assert summary["B5"].number_format == "dd/mm/yyyy hh:mm"

    products = book["Produits"]
    assert [cell.value for cell in products[1]] == [
        "Référence", "Produit", "Catégorie", "Fournisseur", "Quantité", "Seuil",
        "Prix unitaire (MRU)", "Valeur (MRU)", "État",
    ]  # fmt: skip
    assert products.freeze_panes == "A2"
    assert products.auto_filter.ref == "A1:I5"
    assert products["A1"].font.bold
    rice = list(products[2])
    assert [cell.value for cell in rice] == [
        "ALI-001", "Riz", "Épicerie", "Sahel Distribution", 13, 10, 100, 1300, "En stock",
    ]  # fmt: skip
    assert rice[4].number_format == "#,##0"
    assert rice[7].number_format == "#,##0.00"
    assert products["I5"].value == "Rupture"

    categories = book["Par catégorie"]
    assert categories["D2"].value == pytest.approx(0.8333)
    assert categories["D2"].number_format == "0.0%"


def test_text_typed_by_a_user_never_becomes_a_formula(
    shop: dict[str, Any], manager_user: Any
) -> None:
    from apps.inventory.tests.helpers import adjust

    adjust(shop["rice"], -1, manager_user, comment='=HYPERLINK("http://exemple.test","Voir")')
    book = workbook(
        excel.render(selectors.movements(date_from=date(2026, 12, 16), date_to=date(2026, 12, 16)))
    )

    cell = book["Mouvements"]["J3"]
    assert cell.value == '=HYPERLINK("http://exemple.test","Voir")'
    assert cell.data_type == "s"


def test_movements_workbook(shop: dict[str, Any]) -> None:
    book = workbook(
        excel.render(selectors.movements(date_from=date(2026, 12, 1), date_to=date(2026, 12, 16)))
    )

    assert book.sheetnames == ["Synthèse", "Mouvements", "Par type", "Sorties par motif"]
    history = book["Mouvements"]
    assert history.max_row == 10
    assert history["A2"].value == datetime(2026, 12, 1, 9, 0)  # Nouakchott wall-clock time
    assert history["A2"].number_format == "dd/mm/yyyy hh:mm"
    assert history["F10"].value == 1
    assert history["F10"].number_format == "+#,##0;-#,##0;0"
    assert book["Synthèse"]["B5"].value == "Du 01/12/2026 au 16/12/2026"
    totals = {row[0].value: row[1].value for row in book["Synthèse"].iter_rows(min_row=8)}
    assert totals["Valeur des sorties (MRU)"] == 3750
    assert totals["Ajustements (écart net)"] == 1


def test_many_categories_fit_the_pdf(shop: dict[str, Any]) -> None:
    """Forty categories: the summary table runs over pages, the chart keeps ten bars."""
    from apps.catalog.tests.factories import CategoryFactory, ProductFactory

    for index in range(40):
        ProductFactory(category=CategoryFactory(name=f"Rayon {index:02d}"))

    report = selectors.stock_state()
    pages = pdfium.PdfDocument(pdf.render(report))

    assert report.charts[0].title == "Les 10 catégories de plus forte valeur"
    assert len(report.charts[0].labels) == 10
    assert len(list(report.sections[0].rows)) == 42
    text = "".join(page.get_textpage().get_text_bounded() for page in pages)
    assert "Rayon 00" in text
    assert "Rayon 39" in text
