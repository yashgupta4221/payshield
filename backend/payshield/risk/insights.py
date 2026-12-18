"""Model insights: what the model relies on, whether its scores can be trusted, where it fails,
plus batch scoring and threshold search for any review capacity."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss

from payshield.risk.cost import CostAssumptions, decide, search_thresholds
from payshield.risk.pulse import score_frame
from payshield.risk.rules import fired_rules, strictest
from payshield.risk.scorer import RiskScorer
from payshield.risk.synthetic import FEATURES

MAX_BATCH_ROWS = 1_000
CALIBRATION_BINS = [0, 0.01, 0.02, 0.05, 0.1, 0.2, 0.4, 0.7, 1.0]


def insights(scorer: RiskScorer) -> dict:
    """Feature importance, calibration and per-pattern detection on the TEST split."""
    importance = scorer.model.get_feature_importance(type="PredictionValuesChange")
    ranked = sorted(zip(scorer.features, importance), key=lambda p: -p[1])

    test = pd.read_csv(Path(scorer.artifacts_dir) / "test_scores.csv")
    # Calibration: when the model says "8% risk", is about 8% of that group really fraud?
    test["bin"] = pd.cut(test.risk_score, CALIBRATION_BINS, include_lowest=True)
    calibration = [
        {"bin": f"{b.left:.2f}-{b.right:.2f}", "payments": int(len(g)),
         "predicted": round(float(g.risk_score.mean()), 4), "actual": round(float(g.is_fraud.mean()), 4)}
        for b, g in test.groupby("bin", observed=True) if len(g)
    ]
    # Which kinds of fraud does the model catch, and which slip through?
    review_t = scorer.review_threshold
    by_pattern = []
    for pattern, g in test[test.is_fraud == 1].groupby("fraud_pattern"):
        by_pattern.append({
            "pattern": pattern, "fraud_payments": int(len(g)),
            "caught_rate": round(float((g.risk_score >= review_t).mean()), 4),
            "blocked_rate": round(float((g.risk_score >= scorer.block_threshold).mean()), 4),
            "avg_score": round(float(g.risk_score.mean()), 4),
        })
    legit = test[test.is_fraud == 0]
    return {
        "split": "test",
        "feature_importance": [{"feature": f, "importance": round(float(v), 2)} for f, v in ranked],
        "calibration": calibration,
        "brier_score": round(float(brier_score_loss(test.is_fraud, test.risk_score)), 5),
        "by_pattern": sorted(by_pattern, key=lambda r: r["caught_rate"]),
        "false_alarm_rate": round(float((legit.risk_score >= review_t).mean()), 4),
    }


def score_batch(scorer: RiskScorer, csv_text: str) -> dict:
    """Score up to 1,000 payments from a CSV. Nothing is saved."""
    try:
        df = pd.read_csv(io.StringIO(csv_text))
    except Exception as exc:
        raise ValueError(f"Could not read CSV: {exc}") from exc
    if len(df) == 0 or len(df) > MAX_BATCH_ROWS:
        raise ValueError(f"CSV must have between 1 and {MAX_BATCH_ROWS:,} rows (it has {len(df):,})")
    missing = [c for c in FEATURES if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(missing)}")
    if df[FEATURES].isna().any().any():
        raise ValueError("Some feature values are empty")
    scores = score_frame(scorer, df)
    model_decisions = decide(scores, scorer.review_threshold, scorer.block_threshold)
    rows = []
    for i, (record, score, model_decision) in enumerate(zip(df[FEATURES].to_dict("records"), scores, model_decisions)):
        hits = fired_rules(record, scorer.rules)
        decision = strictest(str(model_decision), *[h.action for h in hits])
        row = {"row": i + 1, "amount": float(record["amount"]), "risk_score": round(float(score), 4),
               "model_decision": str(model_decision), "decision": decision, "rules": [h.id for h in hits]}
        if "is_fraud" in df.columns:
            row["is_fraud"] = int(df["is_fraud"].iloc[i])
        rows.append(row)
    counts = pd.Series([r["decision"] for r in rows]).value_counts().to_dict()
    result = {"rows": rows, "counts": {k: int(v) for k, v in counts.items()}}
    if "is_fraud" in df.columns:
        labels = df["is_fraud"].values
        flagged = np.array([r["decision"] != "APPROVE" for r in rows])
        result["check"] = {
            "fraud_in_file": int(labels.sum()),
            "fraud_caught": int((flagged & (labels == 1)).sum()),
            "false_alarms": int((flagged & (labels == 0)).sum()),
        }
    return result


def optimal_thresholds(scorer: RiskScorer, max_review_rate: float, a: CostAssumptions) -> dict:
    """Cheapest (review, block) pair on VALIDATION for a given analyst capacity."""
    val = pd.read_csv(Path(scorer.artifacts_dir) / "validation_scores.csv")
    best, _ = search_thresholds(val.is_fraud.values, val.amount.values, val.risk_score.values, a,
                                max_review_rate=max_review_rate)
    return best
