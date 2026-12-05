"""Price elasticity of demand over a bond's quoted price (or spread), using
a logistic demand curve.

This is explicitly a *simple, illustrative* model, not a calibrated market
model — stated plainly here and in SUBMISSION.md rather than dressed up as
more rigorous than it is.

Model:  Q(p) = Q_max / (1 + exp(k * (p - p0)))
  Q_max — demand as price -> -inf (a saturation level, not a real number of
          buyers at p=0; purely a curve-shape parameter)
  p0    — the inflection price, where demand is exactly Q_max/2
  k     — steepness; larger k means demand falls off more sharply around p0

Elasticity (point elasticity, using the closed-form logistic derivative
identity dQ/dp = -k * Q * (1 - Q/Q_max)):
    e(p) = (dQ/dp) * (p / Q) = -k * p * (1 - Q(p)/Q_max)

Revenue-maximizing price has no simple closed form for a general logistic
curve (unlike linear or constant-elasticity demand), so it's solved
numerically by maximizing R(p) = p * Q(p) over a bounded search range.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from scipy.optimize import minimize_scalar


@dataclass(frozen=True)
class LogisticDemand:
    q_max: float
    p0: float
    k: float

    def quantity(self, p: float) -> float:
        return self.q_max / (1.0 + math.exp(self.k * (p - self.p0)))

    def elasticity(self, p: float) -> float:
        q = self.quantity(p)
        return -self.k * p * (1.0 - q / self.q_max)

    def revenue(self, p: float) -> float:
        return p * self.quantity(p)

    def revenue_maximizing_price(self, search_lo: float = 1e-6, search_hi: float | None = None) -> float:
        hi = search_hi if search_hi is not None else max(self.p0 * 4, 1.0)
        result = minimize_scalar(
            lambda p: -self.revenue(p), bounds=(search_lo, hi), method="bounded",
            options={"xatol": 1e-10},
        )
        return float(result.x)
