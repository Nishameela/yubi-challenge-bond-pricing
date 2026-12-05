from datetime import date
from decimal import Decimal

import pytest

from src.daycount import DayCount, day_count_fraction


def test_act_360_basic():
    d1, d2 = date(2026, 1, 1), date(2026, 7, 1)
    frac = day_count_fraction(d1, d2, DayCount.ACT_360)
    assert frac == Decimal((d2 - d1).days) / Decimal(360)


def test_act_365f_basic():
    d1, d2 = date(2026, 1, 1), date(2027, 1, 1)
    frac = day_count_fraction(d1, d2, DayCount.ACT_365F)
    assert frac == Decimal(365) / Decimal(365)


def test_30_360_us_plain_half_year():
    # 15th-to-15th, six months apart -> exactly 180/360 under 30/360.
    d1, d2 = date(2026, 1, 15), date(2026, 7, 15)
    frac = day_count_fraction(d1, d2, DayCount.THIRTY_360_US)
    assert frac == Decimal(180) / Decimal(360)


def test_30_360_us_31st_clamps_to_30():
    d1, d2 = date(2026, 1, 31), date(2026, 3, 31)
    frac = day_count_fraction(d1, d2, DayCount.THIRTY_360_US)
    # D1=31->30, D2=31 and D1==30 -> D2->30: (30*2*... ) days = 60
    assert frac == Decimal(60) / Decimal(360)


def test_30_360_us_feb_28_both_eom_non_leap():
    d1, d2 = date(2025, 2, 28), date(2025, 8, 28)
    frac = day_count_fraction(d1, d2, DayCount.THIRTY_360_US)
    # d1 is Feb EOM (non-leap) -> D1 clamps to 30, D2 (28, not EOM) is untouched:
    # days = 360*0 + 30*6 + (28-30) = 178.
    assert frac == Decimal(178) / Decimal(360)


def test_30_360_us_feb_28_to_feb_28_both_eom():
    d1, d2 = date(2025, 2, 28), date(2026, 2, 28)
    frac = day_count_fraction(d1, d2, DayCount.THIRTY_360_US)
    # both last day of Feb -> D2 also clamps to 30 -> full 360/360 = 1 year
    assert frac == Decimal(1)


def test_30_360_us_leap_feb_29_to_feb_28_next_year():
    d1, d2 = date(2024, 2, 29), date(2025, 2, 28)
    frac = day_count_fraction(d1, d2, DayCount.THIRTY_360_US)
    # both are "last day of February" in their respective years -> D2->30 too
    assert frac == Decimal(1)


def test_30e_360_symmetric_31_clamp():
    d1, d2 = date(2026, 1, 31), date(2026, 3, 31)
    frac = day_count_fraction(d1, d2, DayCount.THIRTY_E_360)
    assert frac == Decimal(60) / Decimal(360)


def test_30e_360_does_not_special_case_february():
    # 30E/360 never looks at "is this Feb's last day" — only the raw day digit.
    d1, d2 = date(2025, 2, 28), date(2025, 8, 28)
    frac = day_count_fraction(d1, d2, DayCount.THIRTY_E_360)
    assert frac == Decimal(180) / Decimal(360)


def test_act_act_isda_within_single_non_leap_year():
    d1, d2 = date(2026, 1, 1), date(2026, 7, 1)
    frac = day_count_fraction(d1, d2, DayCount.ACT_ACT_ISDA)
    assert frac == Decimal((d2 - d1).days) / Decimal(365)


def test_act_act_isda_crosses_leap_year_boundary():
    # 2024 is leap. Period spans Dec 1 2023 (non-leap year) -> Feb 1 2024 (leap year).
    d1, d2 = date(2023, 12, 1), date(2024, 2, 1)
    frac = day_count_fraction(d1, d2, DayCount.ACT_ACT_ISDA)
    days_2023 = (date(2024, 1, 1) - d1).days
    days_2024 = (d2 - date(2024, 1, 1)).days
    expected = Decimal(days_2023) / Decimal(365) + Decimal(days_2024) / Decimal(366)
    assert frac == expected


def test_act_act_isda_zero_length_period():
    d = date(2026, 3, 1)
    assert day_count_fraction(d, d, DayCount.ACT_ACT_ISDA) == Decimal(0)


def test_end_before_start_raises():
    with pytest.raises(ValueError):
        day_count_fraction(date(2026, 2, 1), date(2026, 1, 1), DayCount.ACT_360)


@pytest.mark.parametrize("conv", list(DayCount))
def test_fraction_is_decimal_never_float(conv):
    d1, d2 = date(2026, 1, 1), date(2026, 6, 30)
    frac = day_count_fraction(d1, d2, conv)
    assert isinstance(frac, Decimal)
