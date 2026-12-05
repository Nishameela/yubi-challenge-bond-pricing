import random
from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from src.termsheet import TermSheet, Frequency
from src.daycount import DayCount
from src.calendars import BusinessDayConvention
from src.schedule import generate_schedule
from src.pricing import dirty_price_from_yield
from src.fastpath import extract_cashflows, price_batch

DAY_COUNTS = list(DayCount)
FREQUENCIES = [Frequency.ANNUAL, Frequency.SEMIANNUAL, Frequency.QUARTERLY, Frequency.MONTHLY]


def _random_bond(rng: random.Random):
    years = rng.randint(1, 30)
    freq = rng.choice(FREQUENCIES)
    coupon = Decimal(str(round(rng.uniform(0.0, 0.12), 6)))
    dc = rng.choice(DAY_COUNTS)
    y = Decimal(str(round(rng.uniform(-0.01, 0.20), 6)))
    issue = date(2020, 1, 1)
    maturity = date(2020 + years, 1, 1)
    sheet = TermSheet(
        face=Decimal(100),
        coupon_rate=coupon,
        frequency=freq,
        issue_date=issue,
        maturity_date=maturity,
        day_count=dc,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        settlement_date=issue,
        eom_rule=True,
    )
    return sheet, y


@pytest.mark.parametrize("n_bonds", [10_000])
def test_fast_path_matches_decimal_reference_within_1e9(n_bonds):
    rng = random.Random(42)
    sheets_yields = [_random_bond(rng) for _ in range(n_bonds)]

    reference_prices = np.empty(n_bonds, dtype=np.float64)
    fast_inputs = []
    yields = np.empty(n_bonds, dtype=np.float64)

    for i, (sheet, y) in enumerate(sheets_yields):
        periods = generate_schedule(sheet)
        reference_prices[i] = float(dirty_price_from_yield(sheet, periods, y, sheet.settlement_date))
        fast_inputs.append(extract_cashflows(sheet, periods, sheet.settlement_date))
        yields[i] = float(y)

    fast_prices = price_batch(fast_inputs, yields)

    abs_err = np.abs(fast_prices - reference_prices)
    rel_err = abs_err / np.maximum(np.abs(reference_prices), 1.0)
    assert rel_err.max() < 1e-9, f"max relative error {rel_err.max()} at index {rel_err.argmax()}"


def test_fast_path_batch_shape_mismatch_raises():
    rng = random.Random(1)
    sheet, y = _random_bond(rng)
    periods = generate_schedule(sheet)
    cf = extract_cashflows(sheet, periods, sheet.settlement_date)
    with pytest.raises(ValueError):
        price_batch([cf], np.array([0.05, 0.06]))
