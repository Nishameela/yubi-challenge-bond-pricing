"""Core pricing math: per-period coupon amounts, accrued interest, and
price <-> yield, all on the Decimal reference path.

Conventions (documented here because they're assumptions, not "the" truth):
  * A period's coupon cash flow is face * coupon_rate * DCF(start, end) —
    i.e. actually day-count-weighted, so stub periods pay a genuinely
    prorated coupon rather than a fixed face*rate/frequency amount.
  * Within the CURRENT (next-to-be-paid) period, the fraction of it still
    remaining at settlement, w, is DCF(settle, period_end) / DCF(period_start,
    period_end). Cash flow k periods after the current one discounts by
    (1 + y/f) ** (k + w) — the standard street price/yield formula.
  * Zero-coupon bonds (Frequency.ZERO) have no periodic compounding
    frequency of their own, so by market convention (matching US Treasury
    STRIPS) we price them as if compounded semiannually (f=2) against the
    ACT/ACT ISDA year fraction from settlement to maturity.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, getcontext

from src.termsheet import TermSheet, Frequency
from src.daycount import day_count_fraction, DayCount
from src.schedule import Period

getcontext().prec = 40  # generous headroom above the 1e-12 tolerances we target

ZERO_COUPON_COMPOUNDING_FREQUENCY = 2


def period_coupon_amount(sheet: TermSheet, period: Period) -> Decimal:
    if sheet.frequency == Frequency.ZERO:
        return Decimal(0)
    dcf = day_count_fraction(period.accrual_start, period.accrual_end, sheet.day_count)
    return sheet.face * sheet.coupon_rate * dcf


def redemption_amount(sheet: TermSheet) -> Decimal:
    return sheet.face * sheet.redemption_pct / Decimal(100)


@dataclass(frozen=True)
class AccrualInfo:
    current_period_index: int
    w_remaining: Decimal       # fraction of current period still remaining (0..1]
    accrued_interest: Decimal  # money accrued since last coupon (or issue)


def find_current_period(periods: list[Period], settlement: date) -> int:
    """Index of the first period whose accrual_end is strictly after settlement."""
    for i, p in enumerate(periods):
        if p.accrual_end > settlement:
            return i
    raise ValueError("settlement_date is on or after the final accrual_end (bond has matured)")


def accrual_info(sheet: TermSheet, periods: list[Period], settlement: date) -> AccrualInfo:
    idx = find_current_period(periods, settlement)
    p = periods[idx]
    full_dcf = day_count_fraction(p.accrual_start, p.accrual_end, sheet.day_count)
    settle_clamped = max(settlement, p.accrual_start)
    remaining_dcf = day_count_fraction(settle_clamped, p.accrual_end, sheet.day_count)
    w = (remaining_dcf / full_dcf) if full_dcf != 0 else Decimal(1)
    coupon = period_coupon_amount(sheet, p)
    accrued = coupon * (Decimal(1) - w)
    return AccrualInfo(current_period_index=idx, w_remaining=w, accrued_interest=accrued)


def dirty_price_from_yield(sheet: TermSheet, periods: list[Period], y: Decimal, settlement: date) -> Decimal:
    if sheet.frequency == Frequency.ZERO:
        f = Decimal(ZERO_COUPON_COMPOUNDING_FREQUENCY)
        t = day_count_fraction(settlement, sheet.maturity_date, DayCount.ACT_ACT_ISDA)
        redemption = redemption_amount(sheet)
        return redemption / (Decimal(1) + y / f) ** (f * t)

    f = Decimal(int(sheet.frequency))
    info = accrual_info(sheet, periods, settlement)
    remaining = periods[info.current_period_index:]
    disc = Decimal(1) + y / f

    total = Decimal(0)
    for k, p in enumerate(remaining):
        cf = period_coupon_amount(sheet, p)
        if p is periods[-1]:
            cf += redemption_amount(sheet)
        exponent = Decimal(k) + info.w_remaining
        total += cf / disc ** exponent
    return total


def clean_price_from_yield(sheet: TermSheet, periods: list[Period], y: Decimal, settlement: date) -> Decimal:
    dirty = dirty_price_from_yield(sheet, periods, y, settlement)
    if sheet.frequency == Frequency.ZERO:
        return dirty
    info = accrual_info(sheet, periods, settlement)
    return dirty - info.accrued_interest
