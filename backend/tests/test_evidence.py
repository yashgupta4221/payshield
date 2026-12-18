def test_three_scenarios(client):
    body = client.get("/api/evidence/scenarios").json()
    assert [s["id"] for s in body] == ["A", "B", "C"]
    assert body[0]["margin_rate"] < body[2]["margin_rate"]


def test_sensitivity_regret_is_never_negative(client):
    body = client.get("/api/evidence/sensitivity", params={"review": 0.1, "block": 0.3}).json()
    assert len(body["scenarios"]) == 3
    assert all(s["regret"] >= -0.01 for s in body["scenarios"])     # the best thresholds can't be beaten
    assert body["residual_risk"]["fraud_approved_count"] >= 0


def test_error_analysis_by_segment(client):
    body = client.get("/api/evidence/errors", params={"segment": "is_new_device"}).json()
    assert {r["group"] for r in body["rows"]} == {"known device", "new device"}
    assert sum(r["payments"] for r in body["rows"]) > 0
    assert client.get("/api/evidence/errors", params={"segment": "nope"}).status_code == 422


def test_interesting_cases_can_be_rescored(client):
    cases = client.get("/api/evidence/cases").json()
    assert cases
    r = client.post("/api/risk/score", json=cases[0]["features"])
    assert r.status_code == 200


def test_pr_curves_and_benchmark(client):
    curves = client.get("/api/evidence/pr-curves").json()
    assert len(curves["curve"]) == 101
    assert curves["curve"][50]["catboost"] > curves["curve"][50]["logistic_regression"]
    speed = client.post("/api/evidence/benchmark", params={"runs": 30}).json()
    assert 0 < speed["model_only"]["p50_ms"] <= speed["full_decision"]["p95_ms"]
