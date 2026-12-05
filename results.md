# Benchmark Results

- Python: 3.13.18 (Linux x86_64)
- numpy 2.5.3, scipy 1.18.1, fastapi 0.165.1
- Seed: 42
- Bond mix: maturity uniform 1-30y, frequency uniform over {Annual, Semiannual, Quarterly, Monthly}, coupon uniform [0%, 12%], day-count uniform over all 5 conventions, yield uniform [0%, 15%], settlement == issue_date (no seasoning / no stub in the benchmark mix).

## Single-bond latency (schedule generation + Decimal reference pricing)
- n = 20000
- p50: 108.84 us
- p95: 159.65 us
- p99: 221.40 us

## Batch throughput — numpy fast path (bonds/sec)
| N | prep (s) | vectorized price (s) | total (s) | bonds/sec |
|---|---|---|---|---|
| 1,000 | 0.3857 | 0.0117 | 0.3974 | 2,516 |
| 10,000 | 5.4176 | 0.0913 | 5.5089 | 1,815 |
| 100,000 (extrapolated, linear from the 10k row above) | 54.1760 | 0.9126 | 55.0886 | 1,815 |

## Decimal reference path vs. numpy fast path — pure pricing step, N=5,000
- Decimal reference pricing loop: 1.0796 s
- Vectorized numpy price_batch call: 0.031197 s
- Speedup: 34.6x

## YTM solver path distribution, N=500 random (bond, yield) pairs
- Newton converged: 500 (100.0%)
- Brent fallback needed: 0 (0.0%)

