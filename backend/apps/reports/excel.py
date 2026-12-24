"""Excel renderer of the reports (openpyxl): a ``Report`` → an ``.xlsx`` workbook.

Sheets: « Synthèse » (title, period, filters, totals, definitions), the main table, then
one sheet per summary table. Data sheets have a styled header row, a frozen header and
an auto-filter; numbers and dates are real cells with formats (Excel shows them with the
reader's French separators). The workbook is written in streaming mode, so a long
movement history never sits in memory.
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.core import formatting as fr
from apps.reports.data import Column, Kind, Report, Table, Value

HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="2B2140")
HEADER_ALIGNMENT = Alignment(vertical="center", wrap_text=True)
TITLE_FONT = Font(name="Calibri", bold=True, size=16, color="2B2140")
LABEL_FONT = Font(name="Calibri", bold=True, color="2B2140")
MUTED_FONT = Font(name="Calibri", italic=True, color="4B4462")

FORMATS = {
    Kind.INT: "#,##0",
    Kind.SIGNED_INT: "+#,##0;-#,##0;0",
    Kind.MONEY: "#,##0.00",
    Kind.DECIMAL: "0.0",
    Kind.PERCENT: "0.0%",
    Kind.DATE: "dd/mm/yyyy",
    Kind.DATETIME: "dd/mm/yyyy hh:mm",
}
WIDTHS = {
    Kind.CODE: 15,
    Kind.INT: 13,
    Kind.SIGNED_INT: 12,
    Kind.MONEY: 17,
    Kind.DECIMAL: 12,
    Kind.PERCENT: 13,
    Kind.DATE: 12,
    Kind.DATETIME: 17,
    Kind.CHOICE: 18,
}


def _naive(value: datetime) -> datetime:
    """Excel has no time zones: the local (Nouakchott) wall-clock time."""
    return fr.local(value).replace(tzinfo=None)


def _value(value: Value, column: Column) -> Any:
    if value is None or value == "":
        return None
    if column.kind == Kind.CHOICE:
        return (column.choices or {}).get(str(value), str(value))
    if isinstance(value, datetime):
        return _naive(value)
    return value


def _cell(sheet: Any, value: Any, number_format: str | None = None) -> Any:
    """A cell; text is always stored as text, so a value typed by a user (a comment
    beginning with « = ») can never become a formula in the reader's spreadsheet."""
    cell = WriteOnlyCell(sheet, value=value)
    if isinstance(value, str):
        cell.data_type = "s"
    if number_format is not None:
        cell.number_format = number_format
    return cell


def _sheet_name(title: str) -> str:
    for character in "[]:*?/\\":
        title = title.replace(character, " ")
    return title[:31]


def _header(column: Column, currency: str) -> str:
    return f"{column.label} ({currency})" if column.kind == Kind.MONEY else column.label


def _data_sheet(workbook: Workbook, table: Table, currency: str) -> None:
    # The openpyxl stubs lack the write-only sheet's dimensions and filter.
    sheet: Any = workbook.create_sheet(_sheet_name(table.title))
    columns = table.columns
    for index, column in enumerate(columns, start=1):
        width = WIDTHS.get(column.kind) or min(60, max(14, round(column.weight * 14)))
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"

    header = []
    for column in columns:
        cell = WriteOnlyCell(sheet, value=_header(column, currency))
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = HEADER_ALIGNMENT
        header.append(cell)
    sheet.append(header)

    formats = [FORMATS.get(column.kind) for column in columns]
    count = 0
    for row in table.rows:
        cells: list[Any] = []
        for column, number_format in zip(columns, formats, strict=True):
            value = _value(row.get(column.key), column)
            if isinstance(value, str) or (number_format and value is not None):
                cells.append(_cell(sheet, value, number_format))
            else:
                cells.append(value)
        sheet.append(cells)
        count += 1
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{count + 1}"


def _summary_sheet(workbook: Workbook, report: Report) -> None:
    # The openpyxl stubs lack the write-only sheet's dimensions and filter.
    sheet: Any = workbook.create_sheet("Synthèse")
    sheet.column_dimensions["A"].width = 40
    sheet.column_dimensions["B"].width = 34

    def styled(value: Any, font: Font | None = None, number_format: str | None = None) -> Any:
        cell = _cell(sheet, value, number_format)
        if font is not None:
            cell.font = font
        return cell

    sheet.append([styled(report.title, TITLE_FONT)])
    sheet.append([styled(report.company_name)])
    sheet.append([styled(report.description, MUTED_FONT)])
    sheet.append([])
    if report.period is not None:
        sheet.append([styled("Période", LABEL_FONT), styled(fr.period(*report.period))])
    sheet.append(
        [
            styled("Généré le", LABEL_FONT),
            styled(_naive(report.generated_at), number_format=FORMATS[Kind.DATETIME]),
        ]
    )
    if report.filters:
        for item in report.filters:
            sheet.append([styled(item.label, LABEL_FONT), styled(item.value)])
    else:
        sheet.append([styled("Filtres", LABEL_FONT), "aucun"])
    sheet.append([])
    sheet.append([styled("Indicateurs", LABEL_FONT)])
    for total in report.totals:
        label = f"{total.label} ({report.currency})" if total.kind == Kind.MONEY else total.label
        sheet.append([styled(label), styled(total.value, number_format=FORMATS.get(total.kind))])
    if report.notes:
        sheet.append([])
        sheet.append([styled("Définitions", LABEL_FONT)])
        for note in report.notes:
            sheet.append([styled(note, MUTED_FONT)])


def render(report: Report) -> bytes:
    workbook = Workbook(write_only=True)
    workbook.properties.title = report.title
    workbook.properties.creator = report.company_name
    _summary_sheet(workbook, report)
    _data_sheet(workbook, report.table, report.currency)
    for section in report.sections:
        _data_sheet(workbook, section, report.currency)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
