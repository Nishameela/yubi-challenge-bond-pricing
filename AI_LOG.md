# AI Assistance Audit Log

**AI engine used:** Claude (Anthropic), via a conversational coding session. The
engine wrote the production code, the tests, and this log, iterating against
real `pytest`/`hypothesis` failures rather than writing code and tests in one
unverified pass.

Three real instances below, in the order they actually happened — not
reconstructed afterward. Each was caught by a test that then failed, was
diagnosed, and was fixed before moving on.

## 1. DV01 defined as a linear duration estimate, not the true price delta (production bug)

`risk.dv01()` was first written as `modified_duration * price * 0.0001` — a
standard textbook shortcut. A test asserted this should equal the *actual*
dirty-price change for a genuine +1bp yield bump (computed independently via
`dirty_price_from_yield` at `y` and `y + 0.0001`). It failed:

```
AssertionError: assert Decimal('0.0000253916...') < Decimal('0.000001')
```

**Diagnosis:** a 2.5e-5 gap on a ~100 price with ~9-year modified duration is
exactly the size of the omitted second-order (convexity) term,
`0.5 * convexity * price * bump**2` — duration*price*bump is only the
*first-order* Taylor approximation of a price move, not the actual move.
The formula wasn't wrong as a duration-based estimate; it was wrong as a
definition of "DV01," which desks define as an actual re-priced bump.

**Fix:** redefined `dv01()` as a direct central finite difference
(`price(y - 0.00005) - price(y + 0.00005)`), which matches the true one-bp
price change to machine precision (verified in `test_risk.py`) instead of
being a biased linear estimate. Kept the duration-based number available
separately (it's still a useful quick estimate) and added a test
(`test_dv01_is_close_to_duration_based_linear_estimate`) that explicitly
asserts the two are close but *not* identical, so the distinction can't
silently regress.

## 2. A hand-written 30/360 US test case had the wrong expected value (test-authoring error)

`test_30_360_us_feb_28_both_eom_non_leap` asserted that Feb 28, 2025 →
Aug 28, 2025 under 30/360 US gives `180/360`. It failed:

```
AssertionError: assert Decimal('0.4944...') == (Decimal('180')/Decimal('360'))
```

**Diagnosis:** manual re-derivation showed the code was right and the test's
expected value was wrong. Feb 28 2025 is the last day of February (non-leap),
so D1 clamps to 30 under the 30/360 US rule — but D2 (Aug 28) is *not* a
month-end, so it stays 28, giving `30*(8-2) + (28-30) = 178`, not 180.

**Fix:** corrected the test's expected value to `178/360` with the
arithmetic spelled out in a comment, rather than loosening the production
code to match a wrong expectation.

## 3. A hypothesis property test assumed day-count fractions are always strictly increasing in the end date (wrong general assumption)

A generative test asserted `day_count_fraction(d1, d3, conv) > day_count_fraction(d1, d2, conv)` whenever `d3 = d2 + 1 day`, for every convention. Hypothesis found a counterexample in well under a second:

```
Falsifying example: d1=2000-01-01, extra_days=941, conv=DayCount.THIRTY_E_360
  day_count_fraction(d1, 2002-07-31) == day_count_fraction(d1, 2002-07-30)
```

**Diagnosis:** this is correct 30E/360 behavior, not a bug — the convention
clamps day-31 down to day-30, so the 30th and 31st of a month are
indistinguishable under a stylized 360-day year. Strict monotonicity only
holds for the genuinely actual-day-based conventions (ACT/360, ACT/365F,
ACT/ACT ISDA); the 30/360 family is only non-decreasing at that boundary.

**Fix:** split the assertion — strict `>` for actual-day conventions, `>=`
for the 30/360 family — with the reasoning recorded in the test itself so
a future reader doesn't "fix" it back to strict monotonicity.
