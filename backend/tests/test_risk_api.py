from pathlib import Path

import pytest

from payshield.risk.rules import load_rules, strictest

RULES = Path(__file__).resolve().parents[1] / "rules" / "merchant_rules.yaml"

SAFE = dict(amount=900, hour=14, account_age_days=800, txn_count_24h=1, distinct_cards_24h=1,
            failed_attempts_24h=0, prior_chargebacks=0, is_new_device=0, ip_country_mismatch=0,
            billing_shipping_mismatch=0, email_domain_risk="low", payment_method="upi")


def test_strictest_decision_wins():
    assert strictest("APPROVE", "REVIEW") == "REVIEW"
    assert strictest("BLOCK", "APPROVE", "REVIEW") == "BLOCK"


def test_rules_fire_only_when_all_conditions_match():
    rules = {r.id: r for r in load_rules(RULES)}
    assert not rules["R2"].matches(SAFE)
    risky = {**SAFE, "account_age_days": 1, "ip_country_mismatch": 1, "amount": 25000}
    assert rules["R2"].matches(risky)


@pytest.fixture(scope="module")
def scorer(tmp_path_factory):
    """Train a small model into a temp folder so tests never touch real artifacts."""
    from payshield.risk.cost import search_thresholds
    from payshield.risk.scorer import RiskScorer
    from payshield.risk.train import run_training
    import json
    import pandas as pd

    out = tmp_path_factory.mktemp("artifacts")
    run_training(n=10_000, iterations=80, out_dir=out)
    val = pd.read_csv(out / "validation_scores.csv")
    best, _ = search_thresholds(val.is_fraud.values, val.amount.values, val.risk_score.values)
    meta = json.loads((out / "model_metadata.json").read_text())
    meta["thresholds"] = {"review": best["review_threshold"], "block": best["block_threshold"]}
    (out / "model_metadata.json").write_text(json.dumps(meta))
    return RiskScorer(out, RULES)


def test_rule_escalates_a_safe_payment(scorer):
    result = scorer.score({**SAFE, "prior_chargebacks": 2})
    assert result["decision"] == "BLOCK"
    assert any(r["id"] == "R3" for r in result["rules_fired"])


def test_result_has_score_and_three_reasons(scorer):
    result = scorer.score(SAFE)
    assert 0 <= result["risk_score"] <= 1
    assert len(result["top_reasons"]) == 3


def test_api_scores_and_validates(scorer):
    from fastapi.testclient import TestClient

    from payshield.main import app
    from payshield.risk.api import scorer_dependency

    app.dependency_overrides[scorer_dependency] = lambda: scorer
    try:
        with TestClient(app) as client:
            ok = client.post("/api/risk/score", json=SAFE)
            bad = client.post("/api/risk/score", json={**SAFE, "hour": 30})
        assert ok.status_code == 200 and ok.json()["decision"] in {"APPROVE", "REVIEW", "BLOCK"}
        assert bad.status_code == 422
    finally:
        app.dependency_overrides.clear()
