SAFE = dict(amount=900, hour=14, account_age_days=800, txn_count_24h=1, distinct_cards_24h=1,
            failed_attempts_24h=0, prior_chargebacks=0, is_new_device=0, ip_country_mismatch=0,
            billing_shipping_mismatch=0, email_domain_risk="low", payment_method="upi")


def test_payment_is_scored_and_saved(client):
    created = client.post("/api/payments", json={**SAFE, "customer_id": "cust_1"})
    assert created.status_code == 201
    body = created.json()
    assert body["id"].startswith("pay_")
    assert body["status"] == {"APPROVE": "approved", "REVIEW": "in_review", "BLOCK": "blocked"}[body["decision"]]
    fetched = client.get(f"/api/payments/{body['id']}")
    assert fetched.status_code == 200 and fetched.json()["risk_score"] == body["risk_score"]


def test_rule_block_is_saved_as_blocked(client):
    body = client.post("/api/payments", json={**SAFE, "prior_chargebacks": 3}).json()
    assert body["decision"] == "BLOCK" and body["status"] == "blocked"


def test_review_queue_flow(client):
    client.post("/api/simulate", json={"count": 400, "seed": 11})
    queue = client.get("/api/reviews/queue").json()
    assert queue, "simulated traffic should put some payments in review"
    assert all(p["status"] == "in_review" for p in queue)
    scores = [p["risk_score"] for p in queue]
    assert scores == sorted(scores, reverse=True)          # riskiest first

    first = queue[0]["id"]
    done = client.post(f"/api/payments/{first}/review", json={"action": "block", "analyst": "priya"})
    assert done.status_code == 200 and done.json()["status"] == "blocked"
    assert done.json()["reviewed_by"] == "priya"

    again = client.post(f"/api/payments/{first}/review", json={"action": "approve", "analyst": "priya"})
    assert again.status_code == 409                       # cannot review twice


def test_cannot_review_an_approved_payment(client):
    body = client.post("/api/payments", json=SAFE).json()
    if body["status"] == "approved":
        r = client.post(f"/api/payments/{body['id']}/review", json={"action": "block", "analyst": "a"})
        assert r.status_code == 409


def test_stats_add_up(client):
    client.post("/api/simulate", json={"count": 150, "seed": 5})
    stats = client.get("/api/payments/stats").json()
    assert stats["total"] == 150
    assert sum(stats["by_status"].values()) == 150
    assert stats["review_queue"] == stats["by_status"].get("in_review", 0)


def test_unknown_payment_is_404(client):
    assert client.get("/api/payments/pay_doesnotexist").status_code == 404
