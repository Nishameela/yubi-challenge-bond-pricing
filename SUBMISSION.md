Submission Header: Problem 1 — High-Precision Bond Pricing Engine

Candidate Name: NISHA MEELA
Institution & Roll Identifier: Vellore Institute of Technology-AP ; 23BCE8523
GitHub Repository Link: https://github.com/Nishameela/yubi-challenge-bond-pricing
Target Commit Hash: [FILL IN — exact commit SHA at or before Sunday 5:00 PM IST]

## 1. Problem Definition

A bond's price depends on its exact term-sheet conventions — day-count basis,
business-day rolling, coupon frequency, stub periods, EOM handling — before
any yield curve or demand model even enters the picture. Most of the real
engineering difficulty is in getting these conventions exactly right and
reproducible, not in the discounting formula itself, which is simple once the
inputs are correct. The engine must also generalize to unseen term sheets
(no hardcoded conventions or lookup tables) and be fast enough to batch-price
thousands of bonds.

## 2. Solution Approach with Usecase

A user (or the API) supplies a term sheet — face, coupon, frequency, dates,
day-count, business-day convention, settlement date. The engine: (1) validates
it via pydantic, rejecting invalid inputs with typed errors, never silent
NaNs; (2) generates the cash-flow schedule backward from maturity, correctly
handling stubs and EOM; (3) prices it two ways — an exact `Decimal` reference
path, and a numpy fast path for batches — and (4) derives yield, accrued
interest, duration/convexity/DV01, and optionally a curve+Z-spread price.
Trade-off: the reference path favors auditability (every number traceable
through exact decimal arithmetic); the fast path trades some generality
(needs pre-extracted cash-flow arrays) for ~30x throughput, parity-tested
against the reference path rather than trusted blindly.

## 3. User Interface Design

A single static HTML page (no framework, inlined JS) posts a term sheet to
`/price` and renders yield/price/duration/convexity/DV01 as metric tiles, the
full cash-flow table, and two hand-drawn SVG line charts (price-vs-yield,
and an illustrative demand-elasticity curve) — deliberately with no external
CDN dependency, so the UI never depends on runtime network access.

## 4. System Architecture & Technical Approach

Core formula: dirty price = Σ CFₖ/(1+y/f)^(k+w), where w is the fraction of
the *current* coupon period remaining at settlement (via day-count ratio)
and f is compounding frequency. Zero-coupon bonds use closed form
F/(1+y/f)^(ft), f=2 (semiannual, STRIPS convention), since they have no
coupon frequency of their own. Duration/convexity are analytic cash-flow-
weighted sums; DV01 is a direct central finite difference, since a linear
duration-based estimate is provably biased by an omitted convexity term
(AI_LOG.md #1). Day-count fractions use `Decimal` throughout for the money
path; the YTM solver uses Newton with a Brent (`scipy.optimize.brentq`)
fallback bracketed on [-0.999999, 50] for guaranteed convergence on
pathological inputs. The fast path vectorizes only the discounting/summation
step — the part that dominates cost at scale — padding ragged per-bond
cash-flow counts to a rectangular array rather than vectorizing schedule
generation itself (calendar logic isn't a clean vectorization target, and
isn't the bottleneck).

## 5. Invariants, Concurrency & Edge Conditions

Guaranteed and tested: price strictly decreasing in yield; price↔yield round
trips to 1e-6–1e-9; clean = dirty − accrued exactly; zero-coupon matches its
closed form to 1e-20; fast-path parity to the reference path within 1e-9
across 10,000 random bonds; determinism (identical input ⇒ identical output
across 100 runs); typed validation errors for negative face, settle≥maturity,
bad frequency. Edge cases explicitly tested: leap years, Feb 28/29/30/31,
EOM schedules, ACT/ACT across a leap-year boundary, Modified Following never
crossing a month, and the genuine 30/360 non-strict-monotonicity edge at the
30/31 boundary (AI_LOG.md #3). The service is stateless and read-only per
request, so there is no shared mutable state to make concurrency-unsafe.

## 6. Empirical Benchmarks & Performance Metrics

From `results.md` (seed 42, 1-30y maturities, all 5 day-counts, 4
frequencies): single-bond latency (schedule + Decimal price) p50 109μs,
p95 170μs, p99 218μs. Fast path: ~2,300 bonds/sec, linear from 1k to 10k.
Reference vs. fast-path pure pricing step, N=10,000: 2.31s vs. 0.092s — a
25–32x speedup. YTM solver: Newton converged on 100% of 500 random pairs;
Brent fallback is tested but unused on this mix.

## 7. Trade-Off Analysis & Scalability Limits

At 10x scale (1M bonds), the bottleneck is per-bond term-sheet construction
and schedule generation (~42μs/bond, linear, single-core CPU-bound) — not the
numpy summation. Remediation: multiprocess schedule generation (embarrassingly
parallel per bond), or cache schedules keyed by (dates, frequency, day-count,
EOM-rule) for portfolios re-pricing the same bonds across many scenarios.

## 8. AI Assistance Audit Log

Full log in `AI_LOG.md`. Summary: Claude (Anthropic) wrote the code and
tests. Three real instances of AI-generated logic being wrong, each caught
by a failing test and fixed: (1) `dv01()` was first a biased linear
duration-based estimate, not the true price delta — fixed to a central
finite difference. (2) a hand-written 30/360 test's expected value was
arithmetically wrong, not the production code. (3) a hypothesis property
test wrongly assumed strict day-count monotonicity for the 30/360 family.
