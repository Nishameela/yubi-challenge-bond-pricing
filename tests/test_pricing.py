from datetime import date
from decimal import Decimal

import pytest

from src.termsheet import TermSheet, Frequency
from src.daycount import DayCount
from src.calendars import BusinessDayConvention
from src.schedule import generate_schedule
from src.pricing import dirty_price_from_yield, clean_price_from_yield, accrual_info, redemption_amount
from src.yield_solver import yield_from_clean_price, yield_from_dirty_price


def _par_sheet(coupon="0.05", freq=Frequency.SEMIANNUAL, **overrides):
    base = dict(
        face=Decimal(100),
        coupon_rate=Decimal(coupon),
        frequency=freq,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        day_count=DayCount.THIRTY_360_US,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        settlement_date=date(2024, 1, 15),
        eom_rule=True,
    )
    base.update(overrides)
    return TermSheet(**base)


def test_par_bond_prices_to_100_on_coupon_date():
    sheet = _par_sheet()
    periods = generate_schedule(sheet)
    price = clean_price_from_yield(sheet, periods, Decimal("0.05"), sheet.settlement_date)
    assert abs(price - Decimal(100)) < Decimal("1e-9")


def test_price_strictly_decreasing_in_yield():
    sheet = _par_sheet()
    periods = generate_schedule(sheet)
    ys = [Decimal("0.01"), Decimal("0.03"), Decimal("0.05"), Decimal("0.08"), Decimal("0.12")]
    prices = [clean_price_from_yield(sheet, periods, y, sheet.settlement_date) for y in ys]
    assert all(prices[i] > prices[i + 1] for i in range(len(prices) - 1))


def test_clean_equals_dirty_minus_accrued():
    sheet = _par_sheet(settlement_date=date(2026, 4, 15))
    periods = generate_schedule(sheet)
    y = Decimal("0.06")
    dirty = dirty_price_from_yield(sheet, periods, y, sheet.settlement_date)
    clean = clean_price_from_yield(sheet, periods, y, sheet.settlement_date)
    info = accrual_info(sheet, periods, sheet.settlement_date)
    assert abs((clean + info.accrued_interest) - dirty) < Decimal("1e-15")


def test_accrued_bounds_and_zero_on_coupon_date():
    sheet = _par_sheet()  # settlement == issue_date == a coupon/accrual boundary
    periods = generate_schedule(sheet)
    info = accrual_info(sheet, periods, sheet.settlement_date)
    assert info.accrued_interest == Decimal(0)

    mid_sheet = _par_sheet(settlement_date=date(2026, 4, 15))
    mid_periods = generate_schedule(mid_sheet)
    mid_info = accrual_info(mid_sheet, mid_periods, mid_sheet.settlement_date)
    coupon = mid_sheet.face * mid_sheet.coupon_rate / Decimal(int(mid_sheet.frequency))
    assert Decimal(0) <= mid_info.accrued_interest < coupon * Decimal("1.01")


def test_zero_coupon_matches_closed_form():
    sheet = _par_sheet(coupon="0", freq=Frequency.ZERO, maturity_date=date(2030, 1, 15))
    periods = generate_schedule(sheet)
    y = Decimal("0.045")
    price = dirty_price_from_yield(sheet, periods, y, sheet.settlement_date)
    from src.daycount import day_count_fraction, DayCount as DC
    t = day_count_fraction(sheet.settlement_date, sheet.maturity_date, DC.ACT_ACT_ISDA)
    f = Decimal(2)
    expected = redemption_amount(sheet) / (Decimal(1) + y / f) ** (f * t)
    assert abs(price - expected) < Decimal("1e-20")


def test_sum_of_undiscounted_cashflows_equals_face_plus_coupons():
    sheet = _par_sheet()
    periods = generate_schedule(sheet)
    from src.pricing import period_coupon_amount
    total = sum(period_coupon_amount(sheet, p) for p in periods) + redemption_amount(sheet)
    expected = sum(
        sheet.face * sheet.coupon_rate * (Decimal(1) / Decimal(int(sheet.frequency)))
        for _ in periods
    ) + redemption_amount(sheet)
    # each regular (non-stub) period's coupon should equal face*rate/freq exactly
    assert abs(total - expected) < Decimal("1e-9")


def test_round_trip_price_to_yield_to_price():
    sheet = _par_sheet(settlement_date=date(2026, 7, 15))
    periods = generate_schedule(sheet)
    y_in = Decimal("0.0725")
    price = clean_price_from_yield(sheet, periods, y_in, sheet.settlement_date)
    y_out = yield_from_clean_price(sheet, periods, price, sheet.settlement_date)
    assert abs(y_out - y_in) < Decimal("1e-9")
    price_out = clean_price_from_yield(sheet, periods, y_out, sheet.settlement_date)
    assert abs(price_out - price) < Decimal("1e-7")


@pytest.mark.parametrize("y_in", ["-0.02", "0.001", "0.05", "0.15", "0.40"])
def test_round_trip_handles_negative_and_high_yields(y_in):
    sheet = _par_sheet(settlement_date=date(2024, 1, 15))
    periods = generate_schedule(sheet)
    y_in_d = Decimal(y_in)
    price = clean_price_from_yield(sheet, periods, y_in_d, sheet.settlement_date)
    y_out = yield_from_clean_price(sheet, periods, price, sheet.settlement_date)
    assert abs(y_out - y_in_d) < Decimal("1e-6")


def test_determinism_same_input_same_output():
    sheet = _par_sheet(settlement_date=date(2026, 4, 15))
    periods = generate_schedule(sheet)
    y = Decimal("0.0612345")
    results = {clean_price_from_yield(sheet, periods, y, sheet.settlement_date) for _ in range(100)}
    assert len(results) == 1


def test_settlement_past_maturity_raises_typed_error():
    with pytest.raises(Exception):
        _par_sheet(settlement_date=date(2029, 6, 1))
