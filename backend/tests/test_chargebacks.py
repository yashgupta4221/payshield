import base64

SAFE = dict(amount=4200, hour=14, account_age_days=800, txn_count_24h=1, distinct_cards_24h=1,
            failed_attempts_24h=0, prior_chargebacks=0, is_new_device=0, ip_country_mismatch=0,
            billing_shipping_mismatch=0, email_domain_risk="low", payment_method="upi")


def _approved_payment(client):
    p = client.post("/api/payments", json=SAFE).json()
    assert p["status"] == "approved"
    return p


def test_full_chargeback_lifecycle(client):
    p = _approved_payment(client)
    cb = client.post("/api/chargebacks", json={"payment_id": p["id"], "reason": "not_received"})
    assert cb.status_code == 201
    case = cb.json()
    cb_id = case["chargeback"]["id"]
    assert case["completeness"] == 0
    assert "INTERNAL NOTE" in case["draft"]                       # missing evidence is flagged

    case = client.patch(f"/api/chargebacks/{cb_id}/evidence",
                        json={"tracking_number": "DTDC123456", "customer_communication": "Chat on 3 Mar"}).json()
    assert round(case["completeness"], 2) == 0.67

    upload = client.post(f"/api/chargebacks/{cb_id}/files", json={
        "evidence_item": "delivery_confirmation", "filename": "pod.txt", "content_type": "text/plain",
        "data_base64": base64.b64encode(b"Delivered 4 Mar, signed by customer").decode()})
    assert upload.status_code == 201
    case = upload.json()
    assert case["completeness"] == 1 and case["recommendation"]["action"] == "fight"
    assert "INTERNAL NOTE" not in case["draft"]

    file_id = case["files"][0]["id"]
    assert client.get(f"/api/chargebacks/{cb_id}/files/{file_id}").content.startswith(b"Delivered")

    client.post(f"/api/chargebacks/{cb_id}/approve", json={"response_text": case["draft"], "approved_by": "Analyst"})
    sent = client.post(f"/api/chargebacks/{cb_id}/submit", json={"response_text": case["draft"]})
    assert sent.json()["chargeback"]["status"] == "submitted"
    won = client.post(f"/api/chargebacks/{cb_id}/resolve", json={"outcome": "won"})
    assert won.json()["chargeback"]["status"] == "won"
    assert client.get("/api/chargebacks").json()["stats"]["recovered_amount"] == p["amount"]


def test_cannot_dispute_a_blocked_payment_or_twice(client):
    blocked = client.post("/api/payments", json={**SAFE, "prior_chargebacks": 3}).json()
    assert client.post("/api/chargebacks", json={"payment_id": blocked["id"], "reason": "fraud"}).status_code == 409
    p = _approved_payment(client)
    client.post("/api/chargebacks", json={"payment_id": p["id"], "reason": "fraud"})
    assert client.post("/api/chargebacks", json={"payment_id": p["id"], "reason": "fraud"}).status_code == 409


def test_bad_files_are_rejected(client):
    p = _approved_payment(client)
    cb_id = client.post("/api/chargebacks", json={"payment_id": p["id"], "reason": "duplicate"}).json()["chargeback"]["id"]
    exe = client.post(f"/api/chargebacks/{cb_id}/files", json={
        "evidence_item": "transaction_records", "filename": "x.exe", "content_type": "application/x-msdownload",
        "data_base64": base64.b64encode(b"MZ").decode()})
    assert exe.status_code == 409
    wrong_item = client.post(f"/api/chargebacks/{cb_id}/files", json={
        "evidence_item": "three_ds", "filename": "a.txt", "content_type": "text/plain",
        "data_base64": base64.b64encode(b"x").decode()})
    assert wrong_item.status_code == 409


def test_fraud_dispute_on_risky_payment_recommends_accepting(client):
    from payshield.chargebacks.rules import recommendation, win_chance
    assert win_chance("fraud", 0.4, 0.06) > win_chance("fraud", 0.4, 0.3)
    assert recommendation(500, win_chance("fraud", 0.2, 0.07))["action"] == "accept"


def test_simulate_opens_disputes_on_approved_payments(client):
    client.post("/api/simulate", json={"count": 600, "seed": 3})
    opened = client.post("/api/chargebacks/simulate", json={"count": 12, "seed": 1}).json()["opened"]
    assert opened == 12
    items = client.get("/api/chargebacks").json()["items"]
    assert any(i["reason"] == "fraud" for i in items)
