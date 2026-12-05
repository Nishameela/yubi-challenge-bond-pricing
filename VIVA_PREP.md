# Live Defense Prep — 15 Questions

Short, direct answers grounded in actual design decisions in this repo —
not generic textbook answers. Know *why* each choice was made, since that's
what "defend your architectural decisions live" actually tests.

**1. Why discount by `(1+y/f)^(k+w)` instead of raw calendar days/365?**
Because bond yields are quoted against a *periodic compounding* convention
(street convention), not continuous/ACT-365 compounding. `w` folds the
day-count-based fractional first period in; `k` counts whole periods after
that. This is literally the Street Price/Yield formula used for Treasury
and corporate bonds.

**2. What happens when settlement lands exactly on a coupon date?**
`w = 1` (the "current" period hasn't started yet — we've already rolled to
the next one via `find_current_period`, which picks the first period whose
`accrual_end > settlement`). Accrued interest is then 0, and the first
discount exponent is exactly 1 — a full period away. Not a bug; it's the
natural boundary behavior of the formula.

**3. Why is coupon amount `face*rate*day_count_fraction`, not a fixed `face*rate/frequency`?**
So stub periods pay a genuinely prorated amount automatically, with no
special-cased stub math anywhere else in the pricer. Regular (non-stub)
periods reduce to `face*rate/frequency` anyway since their day-count
fraction is ~1/frequency by construction.

**4. Why separate accrual dates from payment dates?**
Accrual/day-count math must use unadjusted calendar dates — business-day
rolling a coupon date by a day or two and then using *that* for day-count
math silently shortens or lengthens the accrual period. Keeping them
separate is what prevents that class of bug by construction.

**5. Short vs. long first stub — when would you pick which?**
Short stub (default): issue-to-first-boundary is its own short period.
Long stub: fold that short period into the next one, making one longer
first coupon. Real term sheets specify which; absent that, short-stub is
the more common market default, hence the default here.

**6. Why semiannual compounding for a zero-coupon bond with no coupons?**
Market convention (matches US Treasury STRIPS) — the yield still needs a
compounding frequency to be well-defined, and semiannual is the default
absent other instruction. Explicitly documented, not hidden.

**7. When does Newton fail, and why does Brent always succeed?**
Newton can diverge or step outside the valid yield domain for deep-discount
or near-zero-price targets (the function is highly convex there). Brent
(bisection+secant hybrid) only needs the root bracketed with a sign change,
which is guaranteed here because price is strictly monotonic decreasing in
yield across the whole bracket.

**8. Why does the fast path vectorize only the discounting sum, not schedule generation?**
Measured, not assumed: schedule generation is ~42μs/bond, linear and
CPU-bound, while the vectorized sum is sub-millisecond for 10k bonds.
Vectorizing calendar/holiday logic would add real complexity for a part
that isn't the bottleneck. At 10x scale the fix is parallelizing schedule
generation (multiprocessing), not forcing it into numpy.

**9. What changes if a new day-count convention (e.g. ACT/364) is added?**
One new branch in `daycount.day_count_fraction` and one new `DayCount` enum
member. Nothing else — schedule, pricing, risk, fast path — needs to
change, because they all call `day_count_fraction` through one interface.

**10. What if frequency needs non-standard values, e.g. every 2 months?**
`Frequency` would need a non-integer-divisor-of-12 case handled in
`months_per_period`; `_shift_months` already handles arbitrary month
shifts, so the schedule generator wouldn't need to change, only the
frequency-to-months mapping.

**11. Why must convexity be non-negative for a plain vanilla bond?**
Price is a convex function of yield for any bond with fixed, non-negative
cash flows (no embedded options) — the weighted sum of convex functions
`(1+y/f)^-t` is itself convex. It could go negative only for instruments
with *negative* convexity, like callable bonds or MBS, which this engine
doesn't model.

**12. Explain the DV01 bug precisely.**
The first version used `modified_duration * price * 0.0001` — a first-order
Taylor estimate. The true 1bp price move includes a second-order term,
`0.5*convexity*price*bump²`, which the linear formula omits by definition.
Switched to an exact central finite difference, which has no such omitted
term (error is O(bump³), not O(bump)).

**13. Decimal for the reference path, float for the fast path — doesn't that break determinism?**
Determinism is guaranteed *within* each path (same `Decimal` input always
gives the same `Decimal` output; same float input always gives the same
float output) — that's what's tested. The two paths are expected to agree
only to a stated tolerance (1e-9), not bit-for-bit, because that's the
actual precision trade-off being made for 30x throughput.

**14. How would you extend this to floating-rate notes or callable bonds?**
Floating-rate: add a reset-rate schedule alongside the day-count schedule,
re-estimate the coupon at each reset using a forward curve rather than a
fixed `coupon_rate`. Callable: price as a lattice/Monte-Carlo valuation of
the embedded option and subtract from the straight-bond price — a materially
larger change, not a small extension, and convexity would need to allow
negative values.

**15. What if settlement is exactly on the maturity date?**
`find_current_period` raises a typed `ValueError` ("bond has matured") —
deliberate, since there's no remaining cash flow to price. `TermSheet`
itself already rejects `settlement_date >= maturity_date` at construction,
so this is caught even earlier, at validation time, not at pricing time.
