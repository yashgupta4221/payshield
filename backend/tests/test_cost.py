import numpy as np
import pytest

from payshield.risk.cost import APPROVE, BLOCK, REVIEW, CostAssumptions, cost_breakdown, decide, search_thresholds


def test_decide_uses_both_thresholds():
    scores = np.array([0.05, 0.30, 0.90])
    assert list(decide(scores, 0.2, 0.8)) == [APPROVE, REVIEW, BLOCK]


def test_decide_rejects_bad_thresholds():
    with pytest.raises(ValueError):
        decide(np.array([0.5]), 0.8, 0.2)


def test_cost_of_each_mistake():
    a = CostAssumptions(margin_rate=0.2, chargeback_fee=500, review_cost=150,
                        review_catch_rate=0.9, review_dropout_rate=0.0)
    labels = np.array([1, 0, 1])          # fraud approved, good blocked, fraud reviewed
    amounts = np.array([1000.0, 1000.0, 1000.0])
    decisions = np.array([APPROVE, BLOCK, REVIEW], dtype=object)
    r = cost_breakdown(labels, amounts, decisions, a)
    assert r["fraud_loss"] == pytest.approx(1500 + 0.1 * 1500)   # approved fraud + 10% missed in review
    assert r["false_decline_cost"] == pytest.approx(200)           # 20% margin lost
    assert r["review_cost"] == pytest.approx(150)


def test_search_beats_approving_everything():
    rng = np.random.default_rng(0)
    labels = (rng.random(5000) < 0.05).astype(int)
    scores = np.clip(labels * 0.6 + rng.random(5000) * 0.5, 0, 1)
    amounts = rng.lognormal(7.5, 1, 5000)
    best, _ = search_thresholds(labels, amounts, scores, max_review_rate=0.1)
    approve_all = cost_breakdown(labels, amounts, np.full(5000, APPROVE, dtype=object))
    assert best["total_cost"] < approve_all["total_cost"]
    assert best["review_rate"] <= 0.1
