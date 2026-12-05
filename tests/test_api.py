from fastapi.testclient import TestClient

from src.api import app

client = TestClient(app)


def _body(**overrides):
    base = dict(
        face="100",
        coupon_rate="0.05",
        frequency=2,
        issue_date="2024-01-15",
        maturity_date="2029-01-15",
        day_count="30/360 US",
        business_day_convention="Modified Following",
        holidays=[],
        settlement_date="2024-01-15",
        eom_rule=True,
        redemption_pct="100",
        yield_="0.05",
    )
    base.update(overrides)
    return base


def test_price_endpoint_par_bond():
    resp = client.post("/price", json=_body())
    assert resp.status_code == 200
    data = resp.json()
    assert abs(float(data["clean_price"]) - 100.0) < 1e-6
    assert len(data["cashflows"]) == 10


def test_price_endpoint_from_clean_price_solves_yield():
    resp = client.post("/price", json=_body(yield_=None, clean_price="98.5"))
    assert resp.status_code == 200
    data = resp.json()
    assert abs(float(data["clean_price"]) - 98.5) < 1e-4


def test_price_endpoint_rejects_bad_dates():
    resp = client.post("/price", json=_body(settlement_date="2029-06-01"))
    assert resp.status_code == 422


def test_price_endpoint_requires_yield_or_price():
    resp = client.post("/price", json=_body(yield_=None, clean_price=None))
    assert resp.status_code == 422


def test_batch_endpoint():
    items = [{"sheet": _body(yield_="0.05"), "yield_": "0.05"} for _ in range(5)]
    resp = client.post("/price/batch", json=items)
    assert resp.status_code == 200
    prices = resp.json()["prices"]
    assert len(prices) == 5
    assert all(abs(p - 100.0) < 1e-6 for p in prices)
