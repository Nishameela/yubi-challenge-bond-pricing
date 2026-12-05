"""Risk metrics: Macaulay duration, modified duration, convexity, DV01.

All computed analytically from the same cash-flow/discounting structure as
``pricing.dirty_price_from_yield`` (same w, same per-period coupon amounts)
so they are consistent with the price function by construction rather than
by coincidence. ``tests/test_risk.py`` cross-checks these against a pure
finite-difference bump of the price function itself, per the brief's
"duration vs finite-difference bump" invariant.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.termsheet import TermSheet, Frequency
from src.schedule import Period
from src.pricing import (
    dirty_price_from_yield,
    period_coupon_amount,
    redemption_amount,
    accrual_info,
    ZERO_COUPON_COMPOUNDING_FREQUENCY,
)
from src.daycount import day_count_fraction, DayCount


def macaulay_duration(sheet: TermSheet, periods: list[Period], y: Decimal, settlement: date) -> Decimal:
    if sheet.frequency == Frequency.ZERO:
        t = day_count_fraction(settlement, sheet.maturity_date, DayCount.ACT_ACT_ISDA)
        return t  # a single cash flow -> Macaulay duration is just its time-to-maturity

    f = Decimal(int(sheet.frequency))
    info = accrual_info(sheet, periods, settlement)
    remaining = periods[info.current_period_index:]
    disc = Decimal(1) + y / f

    weighted_sum = Decimal(0)
    price = Decimal(0)
    for k, p in enumerate(remaining):
        cf = period_coupon_amount(sheet, p)
        if p is periods[-1]:
            cf += redemption_amount(sheet)
        exponent = Decimal(k) + info.w_remaining
        pv = cf / disc ** exponent
        t_years = exponent / f
        weighted_sum += t_years * pv
        price += pv
    return weighted_sum / price


def modified_duration(sheet: TermSheet, periods: list[Period], y: Decimal, settlement: date) -> Decimal:
    f = Decimal(int(sheet.frequency)) if sheet.frequency != Frequency.ZERO else Decimal(ZERO_COUPON_COMPOUNDING_FREQUENCY)
    d_mac = macaulay_duration(sheet, periods, y, settlement)
    return d_mac / (Decimal(1) + y / f)


def convexity(sheet: TermSheet, periods: list[Period], y: Decimal, settlement: date) -> Decimal:
    """Annualized convexity: (1/P) * d^2P/dy^2, computed analytically from
    the same discounted cash-flow sum (second derivative of (1+y/f)^-t w.r.t y)."""
    if sheet.frequency == Frequency.ZERO:
        f = Decimal(ZERO_COUPON_COMPOUNDING_FREQUENCY)
        t = day_count_fraction(settlement, sheet.maturity_date, DayCount.ACT_ACT_ISDA)
        return t * (t + Decimal(1) / f) / (Decimal(1) + y / f) ** 2

    f = Decimal(int(sheet.frequency))
    info = accrual_info(sheet, periods, settlement)
    remaining = periods[info.current_period_index:]
    disc = Decimal(1) + y / f

    weighted_sum = Decimal(0)
    price = Decimal(0)
    for k, p in enumerate(remaining):
        cf = period_coupon_amount(sheet, p)
        if p is periods[-1]:
            cf += redemption_amount(sheet)
        exponent = Decimal(k) + info.w_remaining
        pv = cf / disc ** exponent
        t_years = exponent / f
        weighted_sum += pv * t_years * (t_years + Decimal(1) / f)
        price += pv
    return weighted_sum / (price * disc ** 2)


def dv01(sheet: TermSheet, periods: list[Period], y: Decimal, settlement: date) -> Decimal:
    """Price change (same currency units as face) for a 1bp (0.0001) parallel
    move in yield, as an exact *central* finite difference centered on y
    (half a basis point either side), not as duration*price*0.0001.

    AI_LOG note: the first version of this function computed DV01 as
    modified_duration * price * 0.0001 — a first-order (linear) approximation
    — and a test asserting it equals the true one-bp price move failed by
    ~2.5e-5, which is exactly the size of the 0.5*convexity*price*bump^2 term
    that a linear approximation omits. Switching to a direct central
    difference removes that bias entirely (error drops to O(bump^3)), which
    is also what trading desks mean by "DV01" in practice: an actual
    re-priced bump, not a duration-derived estimate.
    """
    half_bump = Decimal("0.00005")
    p_down = dirty_price_from_yield(sheet, periods, y - half_bump, settlement)
    p_up = dirty_price_from_yield(sheet, periods, y + half_bump, settlement)
    return p_down - p_up
