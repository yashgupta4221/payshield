import pytest

from payshield.returns.synthetic import generate_orders
from payshield.returns.train import return_cost, train_returns

SERIAL = dict(order_value=4000, items_in_order=2, same_item_sizes=1, past_orders_90d=12, past_return_rate_90d=0.8,
              account_age_days=300, discount_pct=20, is_sale_event=0, category="fashion", payment_type="prepaid",
              pincode_risk="low")
NORMAL = dict(order_value=900, items_in_order=1, same_item_sizes=1, past_orders_90d=3, past_return_rate_90d=0.05,
              account_age_days=900, discount_pct=10, is_sale_event=0, category="books", payment_type="prepaid",
              pincode_risk="low")


def test_orders_have_realistic_abuse_rate():
    df = generate_orders(n=10_000, seed=2)
    assert 0.04 < df.is_abusive_return.mean() < 0.08


def test_return_cost_counts_each_outcome():
    import numpy as np
    labels, values = np.array([1, 0, 1]), np.array([1000.0, 1000.0, 1000.0])
    scores = np.array([0.0, 0.9, 0.5])         # abuse allowed, honest restricted, abuse inspected
    c = return_cost(labels, values, scores, inspect_t=0.3, restrict_t=0.8)
    assert c["abuse_loss"] == pytest.approx(300 + 0.2 * 300)
    assert c["honest_customers_restricted_cost"] == pytest.approx(120)
    assert c["inspection_cost"] == pytest.approx(60)


@pytest.fixture(scope="module")
def returns_scorer(tmp_path_factory):
    from payshield.returns.scorer import ReturnsScorer
    out = tmp_path_factory.mktemp("returns")
    train_returns(n=12_000, iterations=120, out_dir=out)
    return ReturnsScorer(out)


def test_serial_returner_scores_higher_than_normal_buyer(returns_scorer):
    assert returns_scorer.score(SERIAL)["return_risk"] > returns_scorer.score(NORMAL)["return_risk"]
    assert returns_scorer.score(NORMAL)["action"] == "ALLOW"


def test_returns_api(client, returns_scorer):
    from payshield.main import app
    from payshield.returns.api import returns_scorer_dependency
    app.dependency_overrides[returns_scorer_dependency] = lambda: returns_scorer
    r = client.post("/api/returns/score", json=SERIAL)
    assert r.status_code == 200 and r.json()["action"] in {"ALLOW", "INSPECT", "RESTRICT"}
    assert client.post("/api/returns/score", json={**SERIAL, "past_return_rate_90d": 2}).status_code == 422
    assert client.get("/api/returns/model").json()["thresholds"]["selected_on"] == "validation"
