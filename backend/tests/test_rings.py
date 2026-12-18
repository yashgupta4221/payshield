import pandas as pd

from payshield.risk.rings import build_graph, summarize


def _payments(rows):
    return pd.DataFrame(rows, columns=["payment_id", "customer_id", "device_id", "card_id", "email",
                                       "amount", "risk_score", "is_fraud"])


def test_accounts_sharing_a_device_and_card_form_one_ring():
    df = _payments([
        ("p1", "c1", "dev_X", "card_1", "a@x", 500, 0.6, 1),
        ("p2", "c2", "dev_X", "card_2", "b@x", 400, 0.5, 1),   # same device as c1
        ("p3", "c3", "dev_Y", "card_2", "c@x", 300, 0.4, 1),   # same card as c2
        ("p4", "c9", "dev_Z", "card_9", "z@x", 900, 0.01, 0),  # unrelated customer
    ])
    clusters = summarize(build_graph(df), review_threshold=0.1, min_customers=3)
    assert len(clusters) == 1
    ring = clusters[0]
    assert ring["customers"] == 3 and ring["payments"] == 3
    assert ring["shared_devices"] == 1 and ring["shared_cards"] == 1
    assert ring["verdict"] == "likely fraud ring"


def test_one_customers_own_payments_are_not_a_ring():
    df = _payments([(f"p{i}", "c1", "dev_A", "card_A", "a@x", 100, 0.9, 1) for i in range(10)])
    assert summarize(build_graph(df), review_threshold=0.1, min_customers=3) == []


def test_low_risk_shared_device_is_called_benign():
    df = _payments([(f"p{i}", f"c{i}", "dev_family", f"card_{i}", f"{i}@x", 800, 0.01, 0) for i in range(3)])
    clusters = summarize(build_graph(df), review_threshold=0.1, min_customers=3)
    assert clusters[0]["verdict"].startswith("probably benign")


def test_rings_api_finds_rings_and_draws_one(client):
    body = client.get("/api/rings").json()
    assert body["summary"]["likely_rings"] >= 2
    first = body["clusters"][0]
    graph = client.get(f"/api/rings/{first['cluster_id']}").json()
    kinds = {n["kind"] for n in graph["nodes"]}
    assert {"payment", "device", "card", "email"} <= kinds
    assert client.get("/api/rings/ring_nope").status_code == 404
