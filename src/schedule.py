"""Cash-flow schedule generation: backward from maturity, EOM-aware, with a
short (default) or long first stub when issue_date doesn't land exactly on a
regular period boundary.

Two date series are produced per period, deliberately kept separate:
  * accrual_start / accrual_end — UNADJUSTED calendar dates. Day-count
    fractions and accrued interest are always computed from these, never
    from the business-day-adjusted payment date (mixing the two is a classic
    real-world bug: it silently shortens/lengthens accrual periods).
  * payment_date — accrual_end rolled onto a business day per the term
    sheet's convention. This is when cash actually moves.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import calendar as _cal

from src.termsheet import TermSheet, Frequency
from src.calendars import HolidayCalendar, adjust


@dataclass(frozen=True)
class Period:
    accrual_start: date
    accrual_end: date
    payment_date: date
    is_stub: bool


def _last_day_of_month(year: int, month: int) -> int:
    return _cal.monthrange(year, month)[1]


def _shift_months(d: date, months: int, eom: bool) -> date:
    """Shift ``d`` by ``months`` (may be negative), clamping to month-end
    when ``eom`` is set and ``d`` itself is a month-end date."""
    total = d.year * 12 + (d.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    day = d.day
    last = _last_day_of_month(year, month)
    if eom and d.day == _last_day_of_month(d.year, d.month):
        day = last
    else:
        day = min(day, last)
    return date(year, month, day)


def generate_schedule(
    sheet: TermSheet,
    calendar: HolidayCalendar | None = None,
    long_stub: bool = False,
) -> list[Period]:
    """Build the full coupon/redemption schedule for ``sheet``.

    Zero-coupon bonds get a single period spanning issue_date -> maturity_date
    (no intermediate coupons, by construction — there's nothing to stub).
    """
    calendar = calendar or HolidayCalendar()

    if sheet.frequency == Frequency.ZERO:
        end = sheet.maturity_date
        return [
            Period(
                accrual_start=sheet.issue_date,
                accrual_end=end,
                payment_date=adjust(end, sheet.business_day_convention, calendar),
                is_stub=False,
            )
        ]

    step = sheet.months_per_period

    # Walk backward from maturity in regular steps until we reach or pass issue_date.
    unadjusted_dates: list[date] = [sheet.maturity_date]
    cur = sheet.maturity_date
    while True:
        prev = _shift_months(cur, -step, sheet.eom_rule)
        if prev <= sheet.issue_date:
            break
        unadjusted_dates.append(prev)
        cur = prev
    unadjusted_dates.append(sheet.issue_date)
    unadjusted_dates.reverse()  # now issue_date ... maturity_date, ascending

    # unadjusted_dates[0] == issue_date (exact) iff there was no stub.
    # unadjusted_dates[1] is the first *regular* boundary reached by backward
    # stepping; if it doesn't equal issue_date we have a short first period
    # (a "stub"). Optionally fold it into the next period for a long stub.
    if len(unadjusted_dates) >= 3 and unadjusted_dates[0] != unadjusted_dates[1]:
        first_boundary = unadjusted_dates[1]
        gap = (first_boundary - unadjusted_dates[0]).days
        normal_len = (unadjusted_dates[2] - unadjusted_dates[1]).days
        if long_stub and gap < normal_len:
            # merge: drop the intermediate boundary so period 0 runs
            # issue_date -> unadjusted_dates[2] directly (a long first coupon).
            unadjusted_dates = [unadjusted_dates[0]] + unadjusted_dates[2:]

    first_is_stub = _first_period_is_stub(unadjusted_dates)

    periods: list[Period] = []
    for i in range(len(unadjusted_dates) - 1):
        start, end = unadjusted_dates[i], unadjusted_dates[i + 1]
        periods.append(
            Period(
                accrual_start=start,
                accrual_end=end,
                payment_date=adjust(end, sheet.business_day_convention, calendar),
                is_stub=(i == 0 and first_is_stub),
            )
        )

    assert periods[-1].accrual_end == sheet.maturity_date
    for i in range(1, len(periods)):
        assert periods[i].accrual_start < periods[i].accrual_end
        assert periods[i].payment_date >= periods[i - 1].payment_date
    return periods


def _first_period_is_stub(unadjusted_dates: list[date]) -> bool:
    """A stub is any first period whose length clearly differs from the
    regular period length that follows it (month-length wobble of 28-31
    days is normal and not a stub)."""
    if len(unadjusted_dates) < 2:
        return False
    first_len = (unadjusted_dates[1] - unadjusted_dates[0]).days
    if len(unadjusted_dates) > 2:
        normal_len = (unadjusted_dates[2] - unadjusted_dates[1]).days
        return abs(first_len - normal_len) > 3
    return False
