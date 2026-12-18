from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from payshield.risk.pulse import detect


def _quiet_days(days=30, per_day=100, rate=0.04, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    start = datetime(2026, 1, 1)
    for d in range(days):
        flagged = rng.random(per_day) < rate
        for f in flagged:
            rows.append({"created_at": start + timedelta(days=d, hours=int(rng.integers(0, 24))),
                         "risk_score": 0.5 if f else 0.01, "amount": 1000.0})
    return pd.DataFrame(rows)


def test_quiet_traffic_has_no_alerts():
    result = detect(_quiet_days(), review_threshold=0.1)
    assert result["alerts"] == []


def test_spike_day_raises_an_alert():
    df = _quiet_days()
    spike_day = datetime(2026, 1, 20, 10)
    spike = pd.DataFrame([{"created_at": spike_day, "risk_score": 0.9, "amount": 200.0}] * 60)
    result = detect(pd.concat([df, spike]), review_threshold=0.1)
    assert len(result["alerts"]) == 1
    assert result["alerts"][0]["start"].startswith("2026-01-20")


def test_replay_with_injected_attack_finds_it(client):
    normal = client.get("/api/pulse/replay", params={"window_hours": 24}).json()
    attacked = client.get("/api/pulse/replay", params={"window_hours": 24, "inject_attack": True}).json()
    assert len(attacked["alerts"]) > len(normal["alerts"])


def test_upload_rejects_missing_columns(client):
    r = client.post("/api/pulse/upload", json={"csv": "created_at,amount\n2026-01-01,100\n"})
    assert r.status_code == 422 and "missing columns" in r.json()["detail"]


def test_sample_csv_round_trip(client):
    csv = client.get("/api/pulse/sample-csv", params={"rows": 200}).json()["csv"]
    r = client.post("/api/pulse/upload", json={"csv": csv, "window_hours": 6})
    assert r.status_code == 200 and r.json()["payments"] == 200
