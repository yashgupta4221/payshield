import io
import zipfile


def test_payment_neighbourhood(client):
    examples = client.get("/api/rings/payment/examples").json()
    assert len(examples) >= 2
    ring = client.get(f"/api/rings/payment/{examples[0]['payment_id']}").json()
    assert ring["summary"]["linked_payments"] > 0
    assert any(n["is_start"] for n in ring["nodes"])
    assert client.get("/api/rings/payment/pay_does_not_exist").status_code == 404


def _open_case(client):
    client.post("/api/simulate", json={"count": 300, "seed": 5})
    p = client.get("/api/payments", params={"status": "approved", "limit": 400}).json()
    taken = {c["payment_id"] for c in client.get("/api/chargebacks").json()["items"]}
    pay = next(x for x in p if x["id"] not in taken)
    return client.post("/api/chargebacks", json={"payment_id": pay["id"], "reason": "not_received"}).json()


def test_chargeback_needs_approval_before_export_and_send(client):
    case = _open_case(client)
    cb_id = case["chargeback"]["id"]
    letter = case["draft"].split("-- INTERNAL NOTE")[0].strip()
    assert client.get(f"/api/chargebacks/{cb_id}/export").status_code == 409           # not approved yet
    assert client.post(f"/api/chargebacks/{cb_id}/submit", json={"response_text": letter}).status_code == 409

    approved = client.post(f"/api/chargebacks/{cb_id}/approve", json={"response_text": letter, "approved_by": "Sakshat"}).json()
    assert approved["approval"]["approved_by"] == "Sakshat"

    pack = client.get(f"/api/chargebacks/{cb_id}/export")
    assert pack.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(pack.content)).namelist()
    assert {"response_letter.txt", "evidence_summary.txt"} <= set(names)

    edited = letter + "\nP.S. changed after approval"
    assert client.post(f"/api/chargebacks/{cb_id}/submit", json={"response_text": edited}).status_code == 409
    sent = client.post(f"/api/chargebacks/{cb_id}/submit", json={"response_text": letter})
    assert sent.json()["chargeback"]["status"] == "submitted"


def test_returns_batch_scoring(client):
    csv = client.get("/api/returns/sample-csv").json()["csv"]
    body = client.post("/api/returns/score-batch", json={"csv": csv}).json()
    assert sum(body["counts"].values()) == 300
    assert body["check"]["abuse_caught"] <= body["check"]["abuse_in_file"]
    bad = client.post("/api/returns/score-batch", json={"csv": "order_value\n100"})
    assert bad.status_code == 422
