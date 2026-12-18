def test_cost_lab_compares_policies(client):
    r = client.get("/api/risk/cost-lab", params={"review": 0.1, "block": 0.3})
    assert r.status_code == 200
    body = r.json()
    assert body["approve_everything"]["fraud_caught_rate"] == 0
    assert body["chosen"]["total_cost"] < body["approve_everything"]["total_cost"]


def test_cost_lab_rejects_bad_thresholds(client):
    assert client.get("/api/risk/cost-lab", params={"review": 0.5, "block": 0.2}).status_code == 422


def test_higher_review_cost_makes_reviews_more_expensive(client):
    cheap = client.get("/api/risk/cost-lab", params={"review": 0.1, "block": 0.3, "review_cost": 50}).json()
    pricey = client.get("/api/risk/cost-lab", params={"review": 0.1, "block": 0.3, "review_cost": 500}).json()
    assert pricey["chosen"]["review_cost"] > cheap["chosen"]["review_cost"]
