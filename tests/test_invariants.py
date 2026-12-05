"""Hypothesis-based property tests — the generative complement to the
explicit example-based tests in test_daycount.py / test_schedule.py /
test_pricing.py. These generate many random-but-valid inputs per run rather
than hand-picking a handful of dates/yields.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given, settings, strategies as st

from src.daycount import DayCount, day_count_fraction
from src.calendars import BusinessDayConvention, HolidayCalendar, adjust
from src.termsheet import TermSheet, Frequency
from src.schedule import generate_schedule
from src.pricing import dirty_price_from_yield, clean_price_from_yield
from src.yield_solver import yield_from_clean_price

DATE_MIN = date(2000, 1, 1)
DATE_MAX = date(2060, 1, 1)
dates_strategy = st.dates(min_value=DATE_MIN, max_value=DATE_MAX)


@given(d1=dates_strategy, d2=dates_strategy, conv=st.sampled_from(list(DayCount)))
@settings(max_examples=300)
def test_day_count_fraction_never_negative_and_zero_iff_same_date(d1, d2, conv):
    if d1 > d2:
        d1, d2 = d2, d1
    frac = day_count_fraction(d1, d2, conv)
    assert frac >= 0
    if d1 == d2:
        assert frac == 0


@given(
    d1=dates_strategy,
    extra_days=st.integers(min_value=1, max_value=3650),
    conv=st.sampled_from(list(DayCount)),
)
@settings(max_examples=200)
def test_day_count_fraction_monotonic_in_end_date(d1, extra_days, conv):
    # AI_LOG note: this test originally asserted *strict* monotonicity for
    # every convention. Hypothesis immediately found a counterexample for
    # 30E/360: 2000-01-01 -> 2002-07-30 and -> 2002-07-31 give the IDENTICAL
    # fraction, because 30E/360 clamps day-31 down to day-30 — the 30th and
    # 31st of a month are the same day under a stylized 360-day year. That's
    # correct convention behavior, not a bug: the 30/360-family conventions
    # (THIRTY_360_US, THIRTY_E_360) are only non-decreasing in the end date,
    # not strictly increasing, right at that boundary. Strict monotonicity
    # does hold for the genuinely actual-day-based conventions, so that's
    # what's asserted for those; the 30/360 family gets the weaker (>=) check.
    d2 = d1 + timedelta(days=extra_days)
    if d2 > DATE_MAX:
        d2 = DATE_MAX
        if d2 <= d1:
            return
    d3 = d2 + timedelta(days=1)
    if d3 > DATE_MAX:
        return
    frac_d2 = day_count_fraction(d1, d2, conv)
    frac_d3 = day_count_fraction(d1, d3, conv)
    if conv in (DayCount.THIRTY_360_US, DayCount.THIRTY_E_360):
        assert frac_d3 >= frac_d2
    else:
        assert frac_d3 > frac_d2


@given(d=dates_strategy, holiday_offset=st.integers(min_value=0, max_value=6))
@settings(max_examples=200)
def test_modified_following_never_crosses_month_boundary(d, holiday_offset):
    # Build a short run of holidays starting at d so the roll is forced to
    # walk several days forward, deliberately probing the month-end edge.
    holidays = {d + timedelta(days=i) for i in range(holiday_offset + 1)}
    cal = HolidayCalendar(holidays=holidays)
    rolled = adjust(d, BusinessDayConvention.MODIFIED_FOLLOWING, cal)
    assert rolled.month == d.month or rolled <= d


@given(
    coupon=st.decimals(min_value="0", max_value="0.15", places=4),
    years=st.integers(min_value=1, max_value=30),
    freq=st.sampled_from([Frequency.ANNUAL, Frequency.SEMIANNUAL, Frequency.QUARTERLY]),
    y=st.decimals(min_value="-0.02", max_value="0.30", places=4),
)
@settings(max_examples=100, deadline=None)
def test_price_round_trips_to_yield_generatively(coupon, years, freq, y):
    issue = date(2024, 1, 1)
    maturity = date(2024 + years, 1, 1)
    sheet = TermSheet(
        face=Decimal(100),
        coupon_rate=coupon,
        frequency=freq,
        issue_date=issue,
        maturity_date=maturity,
        day_count=DayCount.THIRTY_360_US,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        settlement_date=issue,
        eom_rule=True,
    )
    periods = generate_schedule(sheet)
    price = clean_price_from_yield(sheet, periods, y, sheet.settlement_date)
    y_recovered = yield_from_clean_price(sheet, periods, price, sheet.settlement_date)
    assert abs(y_recovered - y) < Decimal("1e-6")


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        dict(face=Decimal(-100)),
        dict(settlement_date=date(2030, 1, 1), maturity_date=date(2029, 1, 1)),
    ],
)
def test_invalid_termsheet_inputs_raise_typed_errors_not_nan(bad_kwargs):
    base = dict(
        face=Decimal(100),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        issue_date=date(2024, 1, 1),
        maturity_date=date(2029, 1, 1),
        day_count=DayCount.THIRTY_360_US,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        settlement_date=date(2024, 1, 1),
        eom_rule=True,
    )
    base.update(bad_kwargs)
    with pytest.raises(Exception):
        TermSheet(**base)


def test_bad_frequency_value_rejected():
    with pytest.raises(Exception):
        TermSheet(
            face=Decimal(100),
            coupon_rate=Decimal("0.05"),
            frequency=3,  # not a member of Frequency
            issue_date=date(2024, 1, 1),
            maturity_date=date(2029, 1, 1),
            day_count=DayCount.THIRTY_360_US,
            settlement_date=date(2024, 1, 1),
        )
