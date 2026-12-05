"""Vectorized batch pricing (feature H): the numpy fast path.

Scope decision (documented, not hidden): schedule generation and day-count
math stay on the pure-Python/Decimal reference path — that logic is
calendar-shaped (holidays, EOM clamping, stub detection) and doesn't
vectorize cleanly, and at realistic batch sizes it is not where the time
goes. What actually dominates cost when pricing N bonds is the discounting
sum over each bond's remaining cash flows, so that inner loop is what gets
vectorized here: once each bond's (exponent, amount) pairs are extracted
from the existing reference-path helpers, every bond's discounting and
summation happens as one batched numpy operation instead of N Python loops.

Ragged cash-flow counts (bonds maturing at different tenors have different
numbers of remaining coupons) are handled by right-padding every bond's
arrays to the batch's max length with (exponent=0, amount=0, mask=0) —
padding contributes exactly zero to the discounted sum.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import numpy as np

from src.termsheet import TermSheet, Frequency
from src.schedule import Period
from src.pricing import period_coupon_amount, redemption_amount, accrual_info, ZERO_COUPON_COMPOUNDING_FREQUENCY
from src.daycount import day_count_fraction, DayCount


@dataclass(frozen=True)
class BondCashflows:
    frequency: float
    exponents: np.ndarray  # shape (M,)
    amounts: np.ndarray    # shape (M,)


def extract_cashflows(sheet: TermSheet, periods: list[Period], settlement: date) -> BondCashflows:
    """Pull (exponent, amount) pairs for every remaining cash flow, in the
    exact same shape pricing.dirty_price_from_yield sums over — so the fast
    path and the reference path are provably pricing the same cash flows."""
    if sheet.frequency == Frequency.ZERO:
        f = float(ZERO_COUPON_COMPOUNDING_FREQUENCY)
        t = float(day_count_fraction(settlement, sheet.maturity_date, DayCount.ACT_ACT_ISDA))
        return BondCashflows(
            frequency=f,
            exponents=np.array([f * t], dtype=np.float64),
            amounts=np.array([float(redemption_amount(sheet))], dtype=np.float64),
        )

    f = float(int(sheet.frequency))
    info = accrual_info(sheet, periods, settlement)
    remaining = periods[info.current_period_index:]
    exponents = np.empty(len(remaining), dtype=np.float64)
    amounts = np.empty(len(remaining), dtype=np.float64)
    for k, p in enumerate(remaining):
        cf = period_coupon_amount(sheet, p)
        if p is periods[-1]:
            cf += redemption_amount(sheet)
        exponents[k] = k + float(info.w_remaining)
        amounts[k] = float(cf)
    return BondCashflows(frequency=f, exponents=exponents, amounts=amounts)


def price_batch(bonds: list[BondCashflows], yields: np.ndarray) -> np.ndarray:
    """Price N bonds at once. ``yields`` is shape (N,), one yield per bond."""
    n = len(bonds)
    if yields.shape != (n,):
        raise ValueError(f"yields must have shape ({n},), got {yields.shape}")

    max_len = max(len(b.exponents) for b in bonds)
    exponents = np.zeros((n, max_len), dtype=np.float64)
    amounts = np.zeros((n, max_len), dtype=np.float64)
    mask = np.zeros((n, max_len), dtype=np.float64)
    frequencies = np.empty(n, dtype=np.float64)

    for i, b in enumerate(bonds):
        m = len(b.exponents)
        exponents[i, :m] = b.exponents
        amounts[i, :m] = b.amounts
        mask[i, :m] = 1.0
        frequencies[i] = b.frequency

    disc_base = 1.0 + yields / frequencies  # shape (N,)
    disc_factors = disc_base[:, None] ** exponents  # shape (N, M), broadcasts the exponent grid
    pv = np.where(mask > 0, amounts / disc_factors, 0.0)
    return pv.sum(axis=1)
