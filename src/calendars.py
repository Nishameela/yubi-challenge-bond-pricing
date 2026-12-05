"""Business-day conventions and a minimal holiday calendar.

A calendar is just a frozenset of ``date`` holidays plus the weekend rule
(Sat/Sun, the only one the brief asks for). Conventions implemented:
Following, Modified Following, Unadjusted.
"""
from __future__ import annotations

from datetime import date, timedelta
from enum import Enum


class BusinessDayConvention(str, Enum):
    FOLLOWING = "Following"
    MODIFIED_FOLLOWING = "Modified Following"
    UNADJUSTED = "Unadjusted"


class HolidayCalendar:
    """Weekend + an explicit holiday set. No region-specific calendar logic
    (deliberately out of scope) — callers supply their own holiday list."""

    def __init__(self, holidays: frozenset[date] | set[date] | None = None):
        self.holidays = frozenset(holidays or ())

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def next_business_day(self, d: date) -> date:
        cur = d
        while not self.is_business_day(cur):
            cur += timedelta(days=1)
        return cur

    def prev_business_day(self, d: date) -> date:
        cur = d
        while not self.is_business_day(cur):
            cur -= timedelta(days=1)
        return cur


def adjust(d: date, convention: BusinessDayConvention, calendar: HolidayCalendar) -> date:
    """Roll ``d`` onto a business day per ``convention``. Unadjusted never moves it."""
    if convention == BusinessDayConvention.UNADJUSTED:
        return d
    if calendar.is_business_day(d):
        return d
    if convention == BusinessDayConvention.FOLLOWING:
        return calendar.next_business_day(d)
    if convention == BusinessDayConvention.MODIFIED_FOLLOWING:
        rolled = calendar.next_business_day(d)
        if rolled.month != d.month:
            return calendar.prev_business_day(d)
        return rolled
    raise ValueError(f"unsupported business-day convention: {convention!r}")
