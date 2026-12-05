"""Zero-coupon yield curve input and curve+Z-spread pricing.

The curve is a handful of (tenor_years, zero_rate) points; rates in between
are piecewise-linearly interpolated on tenor. Outside the given range we
flat-extrapolate (hold the nearest endpoint rate) rather than guess a slope
— a deliberate, documented simplification, not a hidden assumption.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from src.termsheet import TermSheet, Frequency
from src.schedule import Period
from src.pricing import period_coupon_amount, redemption_amount, accrual_info


@dataclass(frozen=True)
class ZeroCurve:
    tenors: tuple[Decimal, ...]   # strictly increasing, in years
    rates: tuple[Decimal, ...]    # same length as tenors

    def __post_init__(self):
        if len(self.tenors) != len(self.rates):
            raise ValueError("tenors and rates must be the same length")
        if len(self.tenors) < 1:
            raise ValueError("a zero curve needs at least one point")
        if list(self.tenors) != sorted(self.tenors):
            raise ValueError("tenors must be strictly increasing")

    def zero_rate(self, t: Decimal) -> Decimal:
        if t <= self.tenors[0]:
            return self.rates[0]
        if t >= self.tenors[-1]:
            return self.rates[-1]
        for i in range(1, len(self.tenors)):
            if t <= self.tenors[i]:
                t0, t1 = self.tenors[i - 1], self.tenors[i]
                r0, r1 = self.rates[i - 1], self.rates[i]
                frac = (t - t0) / (t1 - t0)
                return r0 + frac * (r1 - r0)
        return self.rates[-1]  # unreachable given the clamps above


def price_from_curve(
    sheet: TermSheet,
    periods: list[Period],
    curve: ZeroCurve,
    settlement: date,
    z_spread: Decimal = Decimal(0),
) -> Decimal:
    """Discount each remaining cash flow at (curve zero rate at its tenor +
    z_spread), compounded at the bond's own coupon frequency for consistency
    with the flat-yield pricer."""
    if sheet.frequency == Frequency.ZERO:
        from src.daycount import day_count_fraction, DayCount
        from src.pricing import ZERO_COUPON_COMPOUNDING_FREQUENCY
        f = Decimal(ZERO_COUPON_COMPOUNDING_FREQUENCY)
        t = day_count_fraction(settlement, sheet.maturity_date, DayCount.ACT_ACT_ISDA)
        r = curve.zero_rate(t) + z_spread
        return redemption_amount(sheet) / (Decimal(1) + r / f) ** (f * t)

    f = Decimal(int(sheet.frequency))
    info = accrual_info(sheet, periods, settlement)
    remaining = periods[info.current_period_index:]

    total = Decimal(0)
    for k, p in enumerate(remaining):
        cf = period_coupon_amount(sheet, p)
        if p is periods[-1]:
            cf += redemption_amount(sheet)
        exponent = Decimal(k) + info.w_remaining
        t_years = exponent / f
        r = curve.zero_rate(t_years) + z_spread
        disc = (Decimal(1) + r / f) ** exponent
        total += cf / disc
    return total
