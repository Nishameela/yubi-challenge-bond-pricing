"""Day-count fraction conventions.

Every function takes two ``datetime.date`` objects (period start ``d1``,
period end ``d2``) and returns a ``Decimal`` fraction of a year. All
arithmetic is done with ``Decimal`` so results are reproducible and never
leak float error into money math.

Conventions implemented:
    30/360 US (NASD / Bond Basis)
    30E/360  (Eurobond)
    ACT/360
    ACT/365F
    ACT/ACT ISDA
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
import calendar


class DayCount(str, Enum):
    THIRTY_360_US = "30/360 US"
    THIRTY_E_360 = "30E/360"
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"


def _is_leap(year: int) -> bool:
    return calendar.isleap(year)


def _is_last_day_of_february(d: date) -> bool:
    return d.month == 2 and d.day == calendar.monthrange(d.year, d.month)[1]


def _days_in_year(year: int) -> int:
    return 366 if _is_leap(year) else 365


def _thirty_360_us(d1: date, d2: date) -> tuple[int, int, int]:
    """Return adjusted (D1, D2) days plus the (Y2-Y1, M2-M1) deltas folded in.

    Implements the Wikipedia / SIFMA "30/360 US (NASD, Bond Basis)" algorithm,
    applied in order (each rule sees the output of the previous one):
      1. If D1 is the last day of February AND D2 is the last day of
         February, change D2 to 30.
      2. If D1 is the last day of February, change D1 to 30.
      3. If D2 is 31 and D1 is (after the above) 30 or 31, change D2 to 30.
      4. If D1 is 31, change D1 to 30.
    """
    y1, m1, dd1 = d1.year, d1.month, d1.day
    y2, m2, dd2 = d2.year, d2.month, d2.day

    d1_is_feb_eom = _is_last_day_of_february(d1)
    d2_is_feb_eom = _is_last_day_of_february(d2)

    if d1_is_feb_eom and d2_is_feb_eom:
        dd2 = 30
    if d1_is_feb_eom:
        dd1 = 30
    if dd2 == 31 and dd1 in (30, 31):
        dd2 = 30
    if dd1 == 31:
        dd1 = 30

    days = 360 * (y2 - y1) + 30 * (m2 - m1) + (dd2 - dd1)
    return days, y2 - y1, m2 - m1


def _thirty_e_360(d1: date, d2: date) -> int:
    """ISDA 30E/360 (Eurobond basis): D1/D2 of 31 both clamp to 30,
    independently of each other and of February."""
    y1, m1, dd1 = d1.year, d1.month, d1.day
    y2, m2, dd2 = d2.year, d2.month, d2.day
    if dd1 == 31:
        dd1 = 30
    if dd2 == 31:
        dd2 = 30
    return 360 * (y2 - y1) + 30 * (m2 - m1) + (dd2 - dd1)


def _act_act_isda(d1: date, d2: date) -> Decimal:
    """ACT/ACT ISDA: split the [d1, d2) interval at each calendar year
    boundary it crosses and divide each slice by that year's real length."""
    if d1 == d2:
        return Decimal(0)
    if d1 > d2:
        raise ValueError("d1 must be <= d2")

    total = Decimal(0)
    cur = d1
    while cur.year < d2.year:
        year_end = date(cur.year + 1, 1, 1)
        days_in_slice = (year_end - cur).days
        total += Decimal(days_in_slice) / Decimal(_days_in_year(cur.year))
        cur = year_end
    days_in_slice = (d2 - cur).days
    if days_in_slice:
        total += Decimal(days_in_slice) / Decimal(_days_in_year(cur.year))
    return total


def day_count_fraction(d1: date, d2: date, convention: DayCount) -> Decimal:
    """Year fraction between d1 (inclusive) and d2 (exclusive) under ``convention``."""
    if d2 < d1:
        raise ValueError(f"end date {d2} precedes start date {d1}")

    if convention == DayCount.THIRTY_360_US:
        days, _, _ = _thirty_360_us(d1, d2)
        return Decimal(days) / Decimal(360)
    if convention == DayCount.THIRTY_E_360:
        days = _thirty_e_360(d1, d2)
        return Decimal(days) / Decimal(360)
    if convention == DayCount.ACT_360:
        return Decimal((d2 - d1).days) / Decimal(360)
    if convention == DayCount.ACT_365F:
        return Decimal((d2 - d1).days) / Decimal(365)
    if convention == DayCount.ACT_ACT_ISDA:
        return _act_act_isda(d1, d2)
    raise ValueError(f"unsupported day-count convention: {convention!r}")
