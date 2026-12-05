import math

import pytest

from src.elasticity import LogisticDemand


def test_quantity_at_inflection_is_half_qmax():
    d = LogisticDemand(q_max=1000.0, p0=100.0, k=0.05)
    assert math.isclose(d.quantity(100.0), 500.0, rel_tol=1e-12)


def test_quantity_decreasing_in_price():
    d = LogisticDemand(q_max=1000.0, p0=100.0, k=0.05)
    prices = [50, 80, 100, 120, 150]
    qs = [d.quantity(p) for p in prices]
    assert all(qs[i] > qs[i + 1] for i in range(len(qs) - 1))


def test_elasticity_sign_and_magnitude_near_inflection():
    d = LogisticDemand(q_max=1000.0, p0=100.0, k=0.05)
    e = d.elasticity(100.0)
    # at p0, Q/Qmax = 0.5 -> e = -k*p*(1-0.5) = -0.05*100*0.5 = -2.5
    assert math.isclose(e, -2.5, rel_tol=1e-9)


def test_elasticity_matches_numeric_derivative():
    d = LogisticDemand(q_max=1000.0, p0=100.0, k=0.05)
    h = 1e-4
    numeric_dq_dp = (d.quantity(100 + h) - d.quantity(100 - h)) / (2 * h)
    numeric_e = numeric_dq_dp * (100.0 / d.quantity(100.0))
    assert math.isclose(numeric_e, d.elasticity(100.0), rel_tol=1e-6)


def test_revenue_maximizing_price_is_a_true_local_max():
    d = LogisticDemand(q_max=1000.0, p0=100.0, k=0.05)
    p_star = d.revenue_maximizing_price()
    r_star = d.revenue(p_star)
    assert r_star >= d.revenue(p_star - 1.0)
    assert r_star >= d.revenue(p_star + 1.0)


def test_revenue_maximizing_price_below_inflection():
    # Classic monopoly-pricing result for this family: optimal price sits
    # below p0, since past p0 demand collapses faster than price can make up for it.
    d = LogisticDemand(q_max=1000.0, p0=100.0, k=0.05)
    assert d.revenue_maximizing_price() < d.p0
