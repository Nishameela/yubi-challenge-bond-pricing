"""Price -> yield. Dirty price is strictly decreasing in yield for any bond
with non-negative cash flows, so this is a safe root-finding problem: try
Newton (fast, usually converges in <6 iterations near par), fall back to a
bracketed Brent search (slow but guaranteed) if Newton misbehaves — e.g. for
deep-discount or deeply-negative-yield inputs where the Newton step can
overshoot into a pole of (1+y/f).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from scipy.optimize import brentq

from src.termsheet import TermSheet
from src.schedule import Period
from src.pricing import dirty_price_from_yield, accrual_info

TOLERANCE = 1e-12
MAX_NEWTON_ITER = 50
BRACKET_LO, BRACKET_HI = -0.999999, 50.0


def _dirty_price_float(sheet: TermSheet, periods: list[Period], y: float, settlement: date) -> float:
    return float(dirty_price_from_yield(sheet, periods, Decimal(repr(y)), settlement))


def yield_from_clean_price(
    sheet: TermSheet,
    periods: list[Period],
    target_clean_price: Decimal,
    settlement: date,
) -> Decimal:
    info = accrual_info(sheet, periods, settlement)
    target_dirty = float(target_clean_price) + float(info.accrued_interest)
    return yield_from_dirty_price(sheet, periods, Decimal(repr(target_dirty)), settlement)


def yield_from_dirty_price(
    sheet: TermSheet,
    periods: list[Period],
    target_dirty_price: Decimal,
    settlement: date,
) -> Decimal:
    target = float(target_dirty_price)

    def f(y: float) -> float:
        return _dirty_price_float(sheet, periods, y, settlement) - target

    y = _newton(f, x0=float(sheet_coupon_guess(sheet)))
    if y is not None and BRACKET_LO < y < BRACKET_HI and abs(f(y)) < 1e-6:
        return Decimal(repr(y))

    lo, hi = BRACKET_LO, BRACKET_HI
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        # Shouldn't happen for a sane bond, but widen defensively rather than crash.
        hi = 1000.0
        fhi = f(hi)
        if flo * fhi > 0:
            raise ValueError(
                f"could not bracket a root for target dirty price {target_dirty_price}; "
                f"f(lo)={flo}, f(hi)={fhi}"
            )
    y = brentq(f, lo, hi, xtol=1e-14, rtol=1e-14, maxiter=200)
    return Decimal(repr(y))


def sheet_coupon_guess(sheet: TermSheet) -> Decimal:
    """A sane Newton starting point: the coupon rate itself (or 5% for
    zero-coupon bonds, where there's no coupon rate to anchor on)."""
    return sheet.coupon_rate if sheet.coupon_rate > 0 else Decimal("0.05")


def _newton(f, x0: float):
    x = x0
    fx = f(x)
    h = 1e-6
    for _ in range(MAX_NEWTON_ITER):
        if abs(fx) < TOLERANCE:
            return x
        f_plus = f(x + h)
        deriv = (f_plus - fx) / h
        if deriv == 0:
            return None
        step = fx / deriv
        x_new = x - step
        if x_new <= BRACKET_LO:
            return None
        x, fx = x_new, f(x_new)
    return x if abs(fx) < 1e-6 else None
