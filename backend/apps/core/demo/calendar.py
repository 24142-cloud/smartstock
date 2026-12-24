"""The demo company's year: holidays and the seasons that move demand in Mauritania.

Ramadan and Eid dates follow the lunar calendar as observed in Mauritania (± 1 day with
the moon sighting). Tabaski is Eid al-Adha.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

from .business import Season

#: (first day, last day) of Ramadan.
RAMADAN = (
    (date(2024, 3, 11), date(2024, 4, 9)),
    (date(2025, 3, 1), date(2025, 3, 29)),
    (date(2026, 2, 18), date(2026, 3, 19)),
    (date(2027, 2, 8), date(2027, 3, 9)),
)
#: Eid al-Fitr, the day after Ramadan.
EID_AL_FITR = tuple(end + timedelta(days=1) for _, end in RAMADAN)
#: Tabaski (Eid al-Adha).
TABASKI = (date(2024, 6, 16), date(2025, 6, 6), date(2026, 5, 27), date(2027, 5, 16))
#: Mawlid (Prophet's birthday).
MAWLID = (date(2024, 9, 15), date(2025, 9, 4), date(2026, 8, 25))


def holidays(year: int) -> set[date]:
    """Days the warehouse is closed: public holidays of Mauritania."""
    days = {
        date(year, 1, 1),  # Nouvel an
        date(year, 5, 1),  # Fête du travail
        date(year, 5, 25),  # Journée de l'Afrique
        date(year, 11, 28),  # Fête de l'indépendance
    }
    for eid in EID_AL_FITR:
        if eid.year == year:
            days |= {eid, eid + timedelta(days=1)}
    for tabaski in TABASKI:
        if tabaski.year == year:
            days |= {tabaski, tabaski + timedelta(days=1)}
    days |= {day for day in MAWLID if day.year == year}
    return days


def _ramadan(day: date, before: float, during: float, after: float) -> float:
    for start, end in RAMADAN:
        if start - timedelta(days=15) <= day < start:
            return before
        if start <= day <= end:
            # The last week is calmer: most households have stocked up already.
            return during if day <= end - timedelta(days=7) else (during + 1) / 2
        if end < day <= end + timedelta(days=10):
            return after
    return 1.0


def _tabaski(day: date) -> float:
    for tabaski in TABASKI:
        days_before = (tabaski - day).days
        if 0 < days_before <= 7:
            return 2.6
        if 7 < days_before <= 21:
            return 1.7
        if -10 <= days_before <= 0:
            return 0.6
    return 1.0


def _summer(day: date, depth: float) -> float:
    """1 + depth at the start of August, 1 - depth in early February."""
    return 1 + depth * math.cos(2 * math.pi * (day.timetuple().tm_yday - 215) / 365.25)


def _back_to_school(day: date) -> float:
    if (day.month, day.day) >= (9, 20) and (day.month, day.day) <= (10, 25):
        return 2.6
    if day.month == 1 and day.day <= 15:
        return 1.4
    return 0.85


def _eid(day: date) -> float:
    for eid in (*EID_AL_FITR, *TABASKI):
        if 0 < (eid - day).days <= 10:
            return 3.0
    return 0.8


def season_factor(season: Season | None, day: date) -> float:
    """Demand multiplier of ``season`` on ``day`` (1.0 = an ordinary day)."""
    match season:
        case None:
            return 1.0
        case Season.RAMADAN:
            return _ramadan(day, 1.8, 2.2, 0.75)
        case Season.TABASKI:
            return _tabaski(day)
        case Season.RAMADAN_TABASKI:
            return _ramadan(day, 1.8, 2.1, 0.75) * _tabaski(day)
        case Season.DATES:
            ramadan = _ramadan(day, 3.0, 4.0, 0.5)
            return ramadan if ramadan != 1.0 else 0.45
        case Season.SUMMER:
            return _summer(day, 0.55)
        case Season.SUMMER_STRONG:
            return max(0.08, _summer(day, 1.0)) * 1.1
        case Season.SUMMER_RAMADAN:
            return _summer(day, 0.45) * _ramadan(day, 1.2, 1.9, 0.8)
        case Season.BACK_TO_SCHOOL:
            return _back_to_school(day)
        case Season.EID:
            return _eid(day)
