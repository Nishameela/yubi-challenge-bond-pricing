from datetime import date
from decimal import Decimal

import pytest

from src.termsheet import TermSheet, Frequency
from src.daycount import DayCount
from src.calendars import BusinessDayConvention, HolidayCalendar
from src.schedule import generate_schedule


def _sheet(**overrides):
    base = dict(
        face=Decimal(100),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        day_count=DayCount.THIRTY_360_US,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        settlement_date=date(2026, 1, 15),
        eom_rule=True,
    )
    base.update(overrides)
    return TermSheet(**base)


def test_regular_schedule_no_stub_and_count():
    sheet = _sheet()
    periods = generate_schedule(sheet)
    # 5 years semiannual = 10 periods, none of them a stub.
    assert len(periods) == 10
    assert all(not p.is_stub for p in periods)
    assert periods[-1].accrual_end == sheet.maturity_date
    assert periods[0].accrual_start == sheet.issue_date


def test_schedule_dates_strictly_increasing_and_last_is_maturity():
    sheet = _sheet(frequency=Frequency.QUARTERLY)
    periods = generate_schedule(sheet)
    for a, b in zip(periods, periods[1:]):
        assert a.accrual_end == b.accrual_start
        assert a.accrual_end < b.accrual_end
    assert periods[-1].accrual_end == sheet.maturity_date


def test_short_first_stub_when_issue_misaligned():
    # Issue date is only 2 months before what would otherwise be a regular
    # semiannual boundary -> short first stub.
    sheet = _sheet(issue_date=date(2024, 5, 15), maturity_date=date(2029, 1, 15))
    periods = generate_schedule(sheet)
    assert periods[0].is_stub
    assert periods[0].accrual_start == date(2024, 5, 15)
    assert periods[0].accrual_end == date(2024, 7, 15)


def test_long_first_stub_folds_short_period_into_next():
    sheet = _sheet(issue_date=date(2024, 5, 15), maturity_date=date(2029, 1, 15))
    periods = generate_schedule(sheet, long_stub=True)
    assert periods[0].is_stub
    assert periods[0].accrual_start == date(2024, 5, 15)
    assert periods[0].accrual_end == date(2025, 1, 15)
    # one fewer period than the short-stub version
    assert len(periods) == 9


def test_zero_coupon_single_period():
    sheet = _sheet(frequency=Frequency.ZERO, coupon_rate=Decimal(0))
    periods = generate_schedule(sheet)
    assert len(periods) == 1
    assert periods[0].accrual_start == sheet.issue_date
    assert periods[0].accrual_end == sheet.maturity_date


def test_eom_rule_keeps_month_end_dates():
    sheet = _sheet(
        issue_date=date(2024, 1, 31),
        maturity_date=date(2029, 1, 31),
        frequency=Frequency.SEMIANNUAL,
        eom_rule=True,
    )
    periods = generate_schedule(sheet)
    # Every interior boundary should also land on its month's last day,
    # including July (31) and the Feb legs if any (handled via clamp).
    for p in periods:
        import calendar as _c
        assert p.accrual_end.day == _c.monthrange(p.accrual_end.year, p.accrual_end.month)[1]


def test_payment_date_rolls_off_weekend_modified_following():
    # 2026-07-15 is a Wednesday, not a natural test of a roll; instead pick a
    # calendar with Jan 15 2029 (Monday) marked as a holiday to force a roll.
    sheet = _sheet()
    cal = HolidayCalendar(holidays={date(2029, 1, 15)})
    periods = generate_schedule(sheet, calendar=cal)
    last = periods[-1]
    assert last.accrual_end == date(2029, 1, 15)  # accrual/maturity never moves
    assert last.payment_date > date(2029, 1, 15)  # but payment rolls forward
    assert last.payment_date.weekday() < 5


def test_settlement_before_maturity_enforced_by_termsheet():
    with pytest.raises(Exception):
        _sheet(settlement_date=date(2029, 1, 15))  # == maturity -> invalid


def test_maturity_before_issue_rejected():
    with pytest.raises(Exception):
        _sheet(issue_date=date(2030, 1, 1), maturity_date=date(2029, 1, 1))
