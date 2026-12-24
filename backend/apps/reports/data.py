"""The plain data of a report: what the builders return and every renderer reads.

A report is a title, its period and filters, a few totals, one main table, optional
summary tables (« Par catégorie », « Par motif »…), charts (PDF only) and notes that
define the figures. The JSON preview, the PDF and the Excel file all come from the same
``Report``, so the preview shows exactly the table that goes into the file.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from apps.core.formatting import local


class Kind(StrEnum):
    """How a value is shown: alignment, number format, Excel cell format."""

    TEXT = "text"
    CODE = "code"  # references, order numbers (monospace)
    INT = "int"
    SIGNED_INT = "signed_int"  # +12 / −3
    MONEY = "money"  # in the company currency, two decimals
    DECIMAL = "decimal"  # one decimal (turnover)
    PERCENT = "percent"  # a ratio, 0.425 → 42,5 %
    DATE = "date"
    DATETIME = "datetime"
    CHOICE = "choice"  # a code shown with its label (``Column.choices``)


NUMERIC_KINDS = {Kind.INT, Kind.SIGNED_INT, Kind.MONEY, Kind.DECIMAL, Kind.PERCENT}

Value = str | int | Decimal | float | date | datetime | None


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    kind: Kind = Kind.TEXT
    #: Code → label, for ``Kind.CHOICE``.
    choices: dict[str, str] | None = None
    #: Relative width in the PDF (wrapping text columns get more).
    weight: float = 1.0


@dataclass(frozen=True)
class Total:
    key: str
    label: str
    value: Value
    kind: Kind = Kind.INT


@dataclass
class Table:
    key: str
    title: str
    columns: list[Column]
    #: A list, or a stream read once by a file renderer (a long movement history).
    rows: Iterable[dict[str, Any]]
    #: Rows of the whole table, when ``rows`` is a stream or holds only the first ones.
    row_count: int | None = None
    #: Shown instead of an empty table.
    empty: str = "Aucune donnée pour ces filtres."

    @property
    def total_rows(self) -> int:
        if self.row_count is not None:
            return self.row_count
        return len(self.rows) if isinstance(self.rows, list) else 0


@dataclass(frozen=True)
class Series:
    label: str
    values: list[float]


@dataclass(frozen=True)
class Chart:
    """A chart drawn with Matplotlib in the PDF."""

    title: str
    kind: str  # "bars" (vertical, several series) or "hbars" (one series, ranked)
    labels: list[str]
    series: list[Series]
    unit: str


@dataclass(frozen=True)
class Filter:
    label: str
    value: str


@dataclass
class Report:
    slug: str  # file name stem: « etat-du-stock »
    title: str
    description: str
    company_name: str
    currency: str
    generated_at: datetime
    period: tuple[date, date] | None
    filters: list[Filter]
    totals: list[Total]
    table: Table
    sections: list[Table] = field(default_factory=list)
    charts: list[Chart] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def filename(self, extension: str) -> str:
        return f"{self.slug}-{local(self.generated_at).date().isoformat()}.{extension}"
