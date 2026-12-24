"""PDF renderer of the reports (ReportLab): a ``Report`` → a printable A4 landscape file.

Every page has the company name and report title at the top, the generation date and
« Page 2 sur 5 » at the bottom. The first page holds the title, period, filters, totals,
charts and summary tables; the main table follows, its header repeated on every page.
"""

from __future__ import annotations

import io
from functools import cache
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    CondPageBreak,
    Flowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)
from reportlab.platypus import Table as Grid

from apps.core import formatting as fr
from apps.reports import charts
from apps.reports.data import NUMERIC_KINDS, Chart, Column, Kind, Report, Table, Value

PAGE = landscape(A4)
MARGIN_X = 14 * mm
MARGIN_TOP = 20 * mm
MARGIN_BOTTOM = 16 * mm
#: The frame keeps 6 pt of padding on each side.
CONTENT_WIDTH = PAGE[0] - 2 * MARGIN_X - 12

PLUM = colors.HexColor("#2b2140")
MUTED = colors.HexColor("#4b4462")
PALE = colors.HexColor("#f1f0fb")
HAIRLINE = colors.HexColor("#e3e1ef")
WHITE = colors.white
#: Text color of a status (the tinted-badge text colors of the app).
STATUS_TEXT = {"ok": "#11633f", "low": "#854600", "out": "#ae2a22"}


@cache
def _fonts() -> None:
    """DejaVu Sans (shipped with Matplotlib): every French character, −, « », NBSP."""
    for name, file in [
        ("Sans", "DejaVuSans.ttf"),
        ("Sans-Bold", "DejaVuSans-Bold.ttf"),
        ("Mono", "DejaVuSansMono.ttf"),
    ]:
        pdfmetrics.registerFont(TTFont(name, str(charts.FONT_DIR / file)))
    pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-Bold")


def _style(name: str, **values: Any) -> ParagraphStyle:
    base = {"fontName": "Sans", "fontSize": 8, "leading": 10, "textColor": PLUM}
    return ParagraphStyle(name, **(base | values))


TITLE = _style("title", fontName="Sans-Bold", fontSize=20, leading=24)
SUBTITLE = _style("subtitle", fontSize=10, leading=13, textColor=MUTED)
BODY = _style("body", fontSize=8.5, leading=11, textColor=MUTED)
HEADING = _style("heading", fontName="Sans-Bold", fontSize=11, leading=14, spaceAfter=4)
NOTE = _style("note", fontSize=7.5, leading=10, textColor=MUTED)
KPI_LABEL = _style("kpi-label", fontSize=7.5, leading=9.5, textColor=MUTED)
KPI_VALUE = _style("kpi-value", fontName="Sans-Bold", fontSize=15, leading=18)
KPI_VALUE_LONG = _style("kpi-value-long", fontName="Sans-Bold", fontSize=11.5, leading=18)
CELL = _style("cell", fontSize=7.5, leading=9.5)
CELL_RIGHT = _style("cell-right", fontSize=7.5, leading=9.5, alignment=TA_RIGHT)
CELL_MONO = _style("cell-mono", fontName="Mono", fontSize=7, leading=9.5)
HEAD = _style("head", fontName="Sans-Bold", fontSize=7.5, leading=9.5, textColor=WHITE)
HEAD_RIGHT = _style(
    "head-right", fontName="Sans-Bold", fontSize=7.5, leading=9.5, textColor=WHITE,
    alignment=TA_RIGHT,
)  # fmt: skip


def display(value: Value, column: Column) -> str:
    """A cell value as printed (fr-FR)."""
    if value is None or value == "":
        return "—"
    kind = column.kind
    if kind == Kind.CHOICE:
        return (column.choices or {}).get(str(value), str(value))
    if kind == Kind.INT:
        return fr.number(value)  # pyright: ignore[reportArgumentType]
    if kind == Kind.SIGNED_INT:
        return fr.signed(int(value))  # pyright: ignore[reportArgumentType]
    if kind == Kind.MONEY:
        return fr.money(value)  # pyright: ignore[reportArgumentType]
    if kind == Kind.DECIMAL:
        return fr.number(value, 1)  # pyright: ignore[reportArgumentType]
    if kind == Kind.PERCENT:
        return fr.percent(value)  # pyright: ignore[reportArgumentType]
    if kind == Kind.DATE:
        return fr.day(value)  # pyright: ignore[reportArgumentType]
    if kind == Kind.DATETIME:
        return fr.moment(value)  # pyright: ignore[reportArgumentType]
    return str(value)


def header_label(column: Column, currency: str) -> str:
    return f"{column.label} ({currency})" if column.kind == Kind.MONEY else column.label


def _cell(value: Value, column: Column) -> Paragraph:
    text = escape(display(value, column))
    if column.kind == Kind.CHOICE and column.key == "status" and value in STATUS_TEXT:
        text = f'<font color="{STATUS_TEXT[str(value)]}">{text}</font>'
    if value is None or value == "":
        text = f'<font color="#8a8499">{text}</font>'
    if column.kind in NUMERIC_KINDS:
        return Paragraph(text, CELL_RIGHT)
    if column.kind == Kind.CODE:
        return Paragraph(text, CELL_MONO)
    return Paragraph(text, CELL)


def _grid(table: Table, currency: str, width: float) -> Flowable:
    """A data table: plum header (repeated on each page), hairlines between rows."""
    columns = table.columns
    total_weight = sum(column.weight for column in columns)
    widths = [width * column.weight / total_weight for column in columns]
    head = [
        Paragraph(
            escape(header_label(column, currency)),
            HEAD_RIGHT if column.kind in NUMERIC_KINDS else HEAD,
        )
        for column in columns
    ]
    body = [[_cell(row.get(column.key), column) for column in columns] for row in table.rows]
    if not body:
        return Paragraph(escape(table.empty), BODY)
    grid = Grid([head, *body], colWidths=widths, repeatRows=1)
    grid.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PLUM),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, HAIRLINE),
            ]
        )
    )
    return grid


def _kpis(report: Report) -> Flowable:
    cells = []
    for total in report.totals:
        column = Column(total.key, total.label, total.kind)
        value = display(total.value, column)
        if total.kind == Kind.MONEY:
            value = f"{value}{fr.NBSP}{report.currency}"
        style = KPI_VALUE if len(value) <= 12 else KPI_VALUE_LONG
        cells.append([Paragraph(escape(total.label), KPI_LABEL), Paragraph(escape(value), style)])
    grid = Grid([cells], colWidths=[CONTENT_WIDTH / len(cells)] * len(cells))
    grid.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PALE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("LINEAFTER", (0, 0), (-2, -1), 6, WHITE),
            ]
        )
    )
    return grid


#: Longest summary table placed beside a chart; a longer one takes the whole width and
#: may run over several pages (a side-by-side pair cannot be split).
SIDE_BY_SIDE_ROWS = 14


def _side_by_side(blocks: list[list[Flowable]], gap: float = 8 * mm) -> Flowable:
    width = (CONTENT_WIDTH - gap * (len(blocks) - 1)) / len(blocks)
    columns: list[float] = []
    for index in range(len(blocks)):
        columns.append(width)
        if index < len(blocks) - 1:
            columns.append(gap)
    row: list[Any] = []
    for index, block in enumerate(blocks):
        row.append(block)
        if index < len(blocks) - 1:
            row.append("")
    grid = Grid([row], colWidths=columns)
    grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return grid


def _block_width(count: int, gap: float = 8 * mm) -> float:
    return (CONTENT_WIDTH - gap * (count - 1)) / count


def _chart_image(chart: Chart, width: float, height_inches: float) -> Image:
    return Image(
        io.BytesIO(charts.png(chart, width / 72, height_inches)),
        width=width,
        height=height_inches * 72,
    )


def _story(report: Report) -> list[Flowable]:
    story: list[Flowable] = [Paragraph(escape(report.title), TITLE), Spacer(0, 2 * mm)]
    if report.period is not None:
        situation = fr.period(*report.period)
    else:
        situation = f"Situation au {fr.moment_at(report.generated_at)}"
    story.append(Paragraph(escape(situation), SUBTITLE))
    story.append(Spacer(0, 1.5 * mm))
    story.append(Paragraph(escape(report.description), BODY))
    filters = (
        " ; ".join(f"{item.label} : {item.value}" for item in report.filters)
        if report.filters
        else "aucun"
    )
    story.append(Paragraph(escape(f"Filtres : {filters}"), BODY))
    story += [Spacer(0, 5 * mm), _kpis(report), Spacer(0, 6 * mm)]

    # Time series take the whole width; ranked charts and summary tables go two by two.
    for chart in (chart for chart in report.charts if chart.kind == "bars"):
        story += [
            Paragraph(escape(chart.title), HEADING),
            _chart_image(chart, CONTENT_WIDTH, 1.6),
            Spacer(0, 5 * mm),
        ]
    half = _block_width(2)
    blocks: list[list[Flowable]] = [
        [Paragraph(escape(chart.title), HEADING), _chart_image(chart, half, 2.0)]
        for chart in report.charts
        if chart.kind == "hbars"
    ]
    listed = [
        (section, section.rows)
        for section in report.sections
        if isinstance(section.rows, list) and section.rows
    ]
    sections = [section for section, _ in listed]
    # A pair is one unbreakable row: only a short table may sit beside a chart.
    short = [section for section, rows in listed if len(rows) <= SIDE_BY_SIDE_ROWS]
    blocks += [
        [Paragraph(escape(section.title), HEADING), _grid(section, report.currency, half)]
        for section in short
    ]
    for start in range(0, len(blocks), 2):
        pair = blocks[start : start + 2]
        if len(pair) == 1:
            pair.append([Spacer(0, 0)])
        story += [_side_by_side(pair), Spacer(0, 5 * mm)]
    for section in sections:
        if section not in short:
            story += [
                CondPageBreak(45 * mm),
                Paragraph(escape(section.title), HEADING),
                _grid(section, report.currency, CONTENT_WIDTH),
                Spacer(0, 5 * mm),
            ]

    story += [Paragraph(escape(note), NOTE) for note in report.notes]
    count = fr.number(report.table.total_rows)
    story += [
        Spacer(0, 6 * mm),
        CondPageBreak(45 * mm),
        Paragraph(escape(f"{report.table.title} ({count})"), HEADING),
        _grid(report.table, report.currency, CONTENT_WIDTH),
    ]
    return story


def _canvas_class(report: Report) -> type[canvas.Canvas]:
    """A canvas that draws the header and « Page n sur N » once every page is known."""
    generated = f"Généré le {fr.moment_at(report.generated_at)}"

    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._pages: list[dict[str, Any]] = []

        def showPage(self) -> None:  # noqa: N802 (ReportLab API)
            self._pages.append(dict(self.__dict__))
            self._startPage()  # pyright: ignore[reportAttributeAccessIssue] (ReportLab internal)

        def save(self) -> None:
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self._decorate(total)
                super().showPage()
            super().save()

        def _decorate(self, total: int) -> None:
            width, height = PAGE
            top = height - 11 * mm
            self.setFont("Sans-Bold", 9)
            self.setFillColor(PLUM)
            self.drawString(MARGIN_X, top, report.company_name)
            self.setFont("Sans", 8.5)
            self.setFillColor(MUTED)
            self.drawRightString(width - MARGIN_X, top, report.title)
            self.setStrokeColor(HAIRLINE)
            self.setLineWidth(0.6)
            self.line(MARGIN_X, top - 3 * mm, width - MARGIN_X, top - 3 * mm)
            bottom = 9 * mm
            self.setFont("Sans", 7.5)
            self.drawString(MARGIN_X, bottom, generated)
            self.drawRightString(
                width - MARGIN_X, bottom, f"Page {self.getPageNumber()} sur {total}"
            )

    return NumberedCanvas


def render(report: Report) -> bytes:
    _fonts()
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=PAGE,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP,
        bottomMargin=MARGIN_BOTTOM,
        title=f"{report.title} — {report.company_name}",
        author=report.company_name,
        creator="SmartStock",
    )
    document.build(_story(report), canvasmaker=_canvas_class(report))
    return buffer.getvalue()
