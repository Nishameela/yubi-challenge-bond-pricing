from datetime import date
from decimal import Decimal

from src.termsheet import TermSheet, Frequency
from src.daycount import DayCount
from src.calendars import BusinessDayConvention
from src.schedule import generate_schedule
from src.pricing import dirty_price_from_yield
from src.risk import macaulay_duration, modified_duration, convexity, dv01


def _sheet(**overrides):
    base = dict(
        face=Decimal(100),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2034, 1, 15),
        day_count=DayCount.THIRTY_360_US,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        settlement_date=date(2026, 1, 15),
        eom_rule=True,
    )
    base.update(overrides)
    return TermSheet(**base)


def test_modified_duration_matches_finite_difference_bump():
    sheet = _sheet()
    periods = generate_schedule(sheet)
    y = Decimal("0.055")
    bump = Decimal("0.0001")

    p_up = dirty_price_from_yield(sheet, periods, y + bump, sheet.settlement_date)
    p_down = dirty_price_from_yield(sheet, periods, y - bump, sheet.settlement_date)
    p_mid = dirty_price_from_yield(sheet, periods, y, sheet.settlement_date)

    fd_mod_duration = -(p_up - p_down) / (Decimal(2) * bump * p_mid)
    analytic = modified_duration(sheet, periods, y, sheet.settlement_date)

    assert abs(fd_mod_duration - analytic) < Decimal("1e-6")


def test_convexity_matches_finite_difference_bump():
    sheet = _sheet()
    periods = generate_schedule(sheet)
    y = Decimal("0.055")
    bump = Decimal("0.0005")

    p_up = dirty_price_from_yield(sheet, periods, y + bump, sheet.settlement_date)
    p_down = dirty_price_from_yield(sheet, periods, y - bump, sheet.settlement_date)
    p_mid = dirty_price_from_yield(sheet, periods, y, sheet.settlement_date)

    fd_convexity = (p_up + p_down - Decimal(2) * p_mid) / (bump ** 2 * p_mid)
    analytic = convexity(sheet, periods, y, sheet.settlement_date)

    assert abs(fd_convexity - analytic) < Decimal("1e-4")


def test_convexity_non_negative_for_plain_bond():
    sheet = _sheet()
    periods = generate_schedule(sheet)
    for y in (Decimal("0.01"), Decimal("0.05"), Decimal("0.15")):
        assert convexity(sheet, periods, y, sheet.settlement_date) >= 0


def test_dv01_matches_centered_one_bp_price_change():
    sheet = _sheet()
    periods = generate_schedule(sheet)
    y = Decimal("0.05")
    half_bump = Decimal("0.00005")
    p_down = dirty_price_from_yield(sheet, periods, y - half_bump, sheet.settlement_date)
    p_up = dirty_price_from_yield(sheet, periods, y + half_bump, sheet.settlement_date)
    analytic_dv01 = dv01(sheet, periods, y, sheet.settlement_date)
    assert abs(analytic_dv01 - (p_down - p_up)) < Decimal("1e-15")


def test_dv01_is_close_to_duration_based_linear_estimate():
    # DV01 (exact central-difference) and the duration-based linear estimate
    # should be close but NOT identical — the gap is the convexity term.
    sheet = _sheet()
    periods = generate_schedule(sheet)
    y = Decimal("0.05")
    price = dirty_price_from_yield(sheet, periods, y, sheet.settlement_date)
    linear_estimate = modified_duration(sheet, periods, y, sheet.settlement_date) * price * Decimal("0.0001")
    exact = dv01(sheet, periods, y, sheet.settlement_date)
    gap = abs(exact - linear_estimate)
    assert Decimal("1e-10") < gap < Decimal("1e-3")


def test_zero_coupon_macaulay_duration_equals_time_to_maturity():
    sheet = _sheet(coupon_rate=Decimal(0), frequency=Frequency.ZERO)
    periods = generate_schedule(sheet)
    from src.daycount import day_count_fraction, DayCount as DC
    t = day_count_fraction(sheet.settlement_date, sheet.maturity_date, DC.ACT_ACT_ISDA)
    d_mac = macaulay_duration(sheet, periods, Decimal("0.05"), sheet.settlement_date)
    assert abs(d_mac - t) < Decimal("1e-12")
