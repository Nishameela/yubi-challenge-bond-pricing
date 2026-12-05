from datetime import date
from decimal import Decimal

import pytest

from src.termsheet import TermSheet, Frequency
from src.daycount import DayCount
from src.calendars import BusinessDayConvention
from src.schedule import generate_schedule
from src.curve import ZeroCurve, price_from_curve
from src.pricing import dirty_price_from_yield


def _sheet(**overrides):
    base = dict(
        face=Decimal(100),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        day_count=DayCount.THIRTY_360_US,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        settlement_date=date(2024, 1, 15),
        eom_rule=True,
    )
    base.update(overrides)
    return TermSheet(**base)


def test_flat_curve_matches_flat_yield_pricing():
    sheet = _sheet()
    periods = generate_schedule(sheet)
    flat_rate = Decimal("0.05")
    curve = ZeroCurve(tenors=(Decimal("0.5"), Decimal("5")), rates=(flat_rate, flat_rate))
    curve_price = price_from_curve(sheet, periods, curve, sheet.settlement_date)
    yield_price = dirty_price_from_yield(sheet, periods, flat_rate, sheet.settlement_date)
    assert abs(curve_price - yield_price) < Decimal("1e-9")


def test_interpolation_is_linear_between_points():
    curve = ZeroCurve(tenors=(Decimal(1), Decimal(3)), rates=(Decimal("0.02"), Decimal("0.06")))
    assert curve.zero_rate(Decimal(2)) == Decimal("0.04")


def test_flat_extrapolation_outside_range():
    curve = ZeroCurve(tenors=(Decimal(1), Decimal(3)), rates=(Decimal("0.02"), Decimal("0.06")))
    assert curve.zero_rate(Decimal("0.1")) == Decimal("0.02")
    assert curve.zero_rate(Decimal(10)) == Decimal("0.06")


def test_z_spread_widens_lowers_price():
    sheet = _sheet()
    periods = generate_schedule(sheet)
    curve = ZeroCurve(tenors=(Decimal("0.5"), Decimal("5")), rates=(Decimal("0.05"), Decimal("0.05")))
    p0 = price_from_curve(sheet, periods, curve, sheet.settlement_date, z_spread=Decimal(0))
    p1 = price_from_curve(sheet, periods, curve, sheet.settlement_date, z_spread=Decimal("0.01"))
    assert p1 < p0


def test_curve_requires_sorted_tenors():
    with pytest.raises(ValueError):
        ZeroCurve(tenors=(Decimal(3), Decimal(1)), rates=(Decimal("0.05"), Decimal("0.02")))
