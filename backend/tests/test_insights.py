def test_insights_has_importance_calibration_and_patterns(client):
    body = client.get("/api/risk/insights").json()
    assert len(body["feature_importance"]) == 12
    assert body["calibration"] and 0 <= body["brier_score"] < 0.1
    assert {p["pattern"] for p in body["by_pattern"]} <= {"card_testing", "account_takeover", "new_account_fraud"}


def test_batch_scoring_with_answers(client):
    from payshield.risk.synthetic import FEATURES, generate_payments
    csv = generate_payments(n=300, seed=77)[[*FEATURES, "is_fraud"]].to_csv(index=False)
    body = client.post("/api/risk/score-batch", json={"csv": csv}).json()
    assert len(body["rows"]) == 300
    assert sum(body["counts"].values()) == 300
    assert body["check"]["fraud_in_file"] >= body["check"]["fraud_caught"]


def test_batch_rejects_big_or_broken_files(client):
    assert client.post("/api/risk/score-batch", json={"csv": "amount\n100\n"}).status_code == 422


def test_more_review_capacity_never_costs_more(client):
    tight = client.get("/api/risk/optimal-thresholds", params={"max_review_rate": 0.01}).json()
    loose = client.get("/api/risk/optimal-thresholds", params={"max_review_rate": 0.10}).json()
    assert loose["total_cost"] <= tight["total_cost"]
    assert tight["review_rate"] <= 0.01
