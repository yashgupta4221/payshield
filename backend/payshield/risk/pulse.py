"""Fraud Pulse: watch fraud over time and raise an alert when it suddenly spikes.

Payments are grouped into time windows (e.g. every 24 hours). For each window we
measure the FLAGGED RATE - the share of payments the model scored at or above the
review threshold. Each window is compared with the windows before it:

    z = (this window's rate - median of previous windows) / spread of previous windows

A big z (default >= 3) means "far more suspicious traffic than usual" -> ALERT.
Median and MAD (median absolute deviation) are used instead of mean and standard
deviation because one earlier spike would otherwise hide the next one. Small
windows get extra tolerance (binomial standard error) so random noise in a
handful of payments does not trigger false alarms.
"""
from __future__ import annotations

import io
from datetime import timedelta

import numpy as np
import pandas as pd

from payshield.risk.scorer import RiskScorer
from payshield.risk.synthetic import FEATURES, _card_testing, generate_payments, split_by_time

MAX_UPLOAD_ROWS = 5_000


def score_frame(scorer: RiskScorer, df: pd.DataFrame) -> np.ndarray:
    """Score many payments at once (much faster than one by one)."""
    from catboost import Pool

    pool = Pool(df[scorer.features], cat_features=scorer.categorical)
    return scorer.model.predict_proba(pool)[:, 1]


def detect(df: pd.DataFrame, review_threshold: float, window_hours: int = 24,
           z_threshold: float = 3.0, baseline_windows: int = 14, min_payments: int = 20) -> dict:
    """Group scored payments into windows and flag unusual ones.

    `df` needs columns: created_at, risk_score, amount (and optionally is_fraud).
    """
    df = df.copy()
    df["created_at"] = pd.to_datetime(df["created_at"])
    df["flagged"] = (df["risk_score"] >= review_threshold).astype(int)
    has_labels = "is_fraud" in df.columns
    grouped = df.set_index("created_at").groupby(pd.Grouper(freq=f"{window_hours}h"))
    windows = grouped.agg(
        payments=("risk_score", "size"),
        avg_risk=("risk_score", "mean"),
        flagged_rate=("flagged", "mean"),
        amount=("amount", "sum"),
        **({"fraud_rate": ("is_fraud", "mean")} if has_labels else {}),
    ).reset_index()
    windows = windows[windows.payments > 0].reset_index(drop=True)

    rows, alerts = [], []
    rates = windows.flagged_rate.values
    for i, w in windows.iterrows():
        history = rates[max(0, i - baseline_windows):i]
        baseline = float(np.median(history)) if len(history) else None
        spread = float(np.median(np.abs(history - baseline)) * 1.4826) if len(history) >= 5 else None
        z = None
        if spread is not None:
            # Small windows are noisy: a window of 40 payments can swing a lot by pure chance.
            # The binomial standard error sqrt(p(1-p)/n) sets a minimum spread for this window size.
            chance = (max(baseline, 0.001) * (1 - baseline) / w.payments) ** 0.5
            z = (w.flagged_rate - baseline) / max(spread, chance, 0.005)
        is_alert = bool(z is not None and z >= z_threshold and w.payments >= min_payments)
        row = {
            "start": w.created_at.isoformat(),
            "payments": int(w.payments),
            "avg_risk": round(float(w.avg_risk), 4),
            "flagged_rate": round(float(w.flagged_rate), 4),
            "amount": round(float(w.amount), 2),
            "baseline": None if baseline is None else round(baseline, 4),
            "z_score": None if z is None else round(float(z), 2),
            "alert": is_alert,
        }
        if has_labels:
            row["fraud_rate"] = round(float(w.fraud_rate), 4)
        rows.append(row)
        if is_alert:
            alerts.append({
                "start": row["start"],
                "message": (f"{row['flagged_rate']:.1%} of {row['payments']} payments flagged vs usual "
                            f"{baseline:.1%} (z = {z:.1f})"),
                "flagged_rate": row["flagged_rate"], "baseline": round(baseline, 4), "z_score": round(float(z), 2),
            })
    return {
        "window_hours": window_hours, "z_threshold": z_threshold, "review_threshold": review_threshold,
        "payments": int(len(df)), "windows": rows, "alerts": alerts, "has_labels": has_labels,
    }


def _attack(df: pd.DataFrame, size: int = 80, seed: int = 99) -> pd.DataFrame:
    """A card-testing burst squeezed into a few hours in the middle of the period."""
    rng = np.random.default_rng(seed)
    burst = pd.DataFrame(_card_testing(rng, size))
    for col in FEATURES:
        if col not in ("email_domain_risk", "payment_method", "amount"):
            burst[col] = np.round(burst[col].astype(float)).astype(int)
    middle = df["created_at"].min() + (df["created_at"].max() - df["created_at"].min()) / 2
    burst["created_at"] = [middle + timedelta(minutes=int(m)) for m in rng.integers(0, 180, size)]
    burst["amount"] = np.round(burst["amount"].astype(float), 2)
    burst["is_fraud"] = 1
    burst["payment_id"] = [f"attack_{i:03d}" for i in range(size)]
    return pd.concat([df, burst], ignore_index=True)


def replay(scorer: RiskScorer, window_hours: int = 24, z_threshold: float = 3.0,
           inject_attack: bool = False) -> dict:
    """Replay the TEST period (the newest payments the model never trained on)."""
    rows = scorer.metadata["rows"]
    _, _, test = split_by_time(generate_payments(n=sum(rows.values()), seed=7))
    test = test[["payment_id", "created_at", "is_fraud", *FEATURES]]
    if inject_attack:
        test = _attack(test)
    test = test.assign(risk_score=score_frame(scorer, test))
    result = detect(test, scorer.review_threshold, window_hours, z_threshold)
    result["source"] = "test split replay" + (" + injected card-testing attack" if inject_attack else "")
    return result


def analyze_csv(scorer: RiskScorer, csv_text: str, window_hours: int = 24, z_threshold: float = 3.0) -> dict:
    """Score an uploaded CSV (created_at + the 12 model features) and run the detector on it."""
    try:
        df = pd.read_csv(io.StringIO(csv_text))
    except Exception as exc:
        raise ValueError(f"Could not read CSV: {exc}") from exc
    if len(df) == 0:
        raise ValueError("CSV has no rows")
    if len(df) > MAX_UPLOAD_ROWS:
        raise ValueError(f"CSV has {len(df):,} rows; the limit is {MAX_UPLOAD_ROWS:,}")
    missing = [c for c in ["created_at", *FEATURES] if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(missing)}")
    try:
        df["created_at"] = pd.to_datetime(df["created_at"])
    except Exception as exc:
        raise ValueError("created_at must be dates like 2026-03-01 14:30") from exc
    if df[FEATURES].isna().any().any():
        raise ValueError("Some feature values are empty")
    df = df.assign(risk_score=score_frame(scorer, df))
    result = detect(df, scorer.review_threshold, window_hours, z_threshold)
    result["source"] = "uploaded CSV"
    return result
