"""French (fr-FR) display formats for documents the API writes itself (PDF reports, audit
details): « 12 345,50 », « 24/12/2026 14:05 », in the business time zone.

Thousands are separated by U+00A0 (no-break space), like the frontend's ``lib/format.ts``.
"""

from __future__ import annotations

import unicodedata
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

NBSP = "\u00a0"
MINUS = "\u2212"


def local(moment: datetime) -> datetime:
    """``moment`` in the business time zone (``Africa/Nouakchott``)."""
    return timezone.localtime(moment) if timezone.is_aware(moment) else moment


def number(value: int | float | Decimal, decimals: int = 0) -> str:
    """« 12 345 », « 1 950,00 », « −3 » (true minus sign, no-break thousands)."""
    quantum = Decimal(1).scaleb(-decimals)
    rounded = Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)
    sign = MINUS if rounded < 0 else ""
    whole, _, fraction = f"{abs(rounded):.{decimals}f}".partition(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    text = NBSP.join(groups)
    return f"{sign}{text},{fraction}" if decimals else f"{sign}{text}"


def signed(value: int) -> str:
    """« +12 », « −3 », « 0 »."""
    return f"+{number(value)}" if value > 0 else number(value)


def money(value: Decimal | int | float, currency: str | None = None) -> str:
    """« 12 345,50 » or, with a currency, « 12 345,50 MRU »."""
    text = number(value, 2)
    return f"{text}{NBSP}{currency}" if currency else text


def percent(ratio: float | Decimal, decimals: int = 1) -> str:
    """« 42,5 % » from 0.425."""
    return f"{number(Decimal(str(ratio)) * 100, decimals)}{NBSP}%"


def day(value: date) -> str:
    """« 24/12/2026 »."""
    return value.strftime("%d/%m/%Y")


def moment(value: datetime) -> str:
    """« 24/12/2026 14:05 » in the business time zone."""
    return local(value).strftime("%d/%m/%Y %H:%M")


def moment_at(value: datetime) -> str:
    """« 24/12/2026 à 14:05 » in the business time zone."""
    return local(value).strftime("%d/%m/%Y à %H:%M")


def period(start: date, end: date) -> str:
    """« Du 01/12/2026 au 24/12/2026 », or « Le 24/12/2026 » for one day."""
    return f"Le {day(start)}" if start == end else f"Du {day(start)} au {day(end)}"


def sort_key(text: str) -> str:
    """Alphabetical order a French reader expects: « Électronique » between « Boissons »
    and « Hygiène » (the database's byte order would put it after « Ménage »)."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
