"""Model evidence: merchant scenarios, sensitivity, error analysis, interesting cases,
precision-recall curves and inference speed.

Everything here uses the VALIDATION split (the one thresholds were tuned on), so the
TEST split stays untouched for the final, honest numbers.
"""
from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve

from payshield.risk.cost import CostAssumptions, cost_breakdown, decide, search_thresholds
from payshield.risk.scorer import RiskScorer
from payshield.risk.synthetic import FEATURES, generate_payments, split_by_time

# Three typical merchants. Same model, very different economics.
SCENARIOS = {
    "A": {"name": "Low-margin merchant (groceries, electronics)",
          "assumptions": CostAssumptions(margin_rate=0.08, chargeback_fee=500, review_cost=200,
                                         review_catch_rate=0.85, review_dropout_rate=0.08)},
    "B": {"name": "Moderate merchant (fashion, general retail)",
          "assumptions": CostAssumptions()},
    "C": {"name": "High-margin merchant (software, digital goods)",
          "assumptions": CostAssumptions(margin_rate=0.60, chargeback_fee=700, review_cost=120,
                                         review_catch_rate=0.92, review_dropout_rate=0.03)},
}

SEGMENTS = {
    "payment_method": lambda d: d.payment_method,
    "email_domain_risk": lambda d: d.email_domain_risk,
    "is_new_device": lambda d: d.is_new_device.map({0: "known device", 1: "new device"}),
    "ip_country_mismatch": lambda d: d.ip_country_mismatch.map({0: "IP matches card", 1: "foreign IP"}),
    "account_age": lambda d: pd.cut(d.account_age_days, [-1, 30, 180, 730, 10**6],
                                    labels=["< 30 days", "30-180 days", "180 days-2 years", "2+ years"]).astype(str),
    "amount": lambda d: pd.cut(d.amount, [0, 500, 2000, 10000, 10**9],
                               labels=["< ₹500", "₹500-2k", "₹2k-10k", "₹10k+"]).astype(str),
}


@lru_cache(maxsize=2)
def _splits(n_total: int):
    return split_by_time(generate_payments(n=n_total, seed=7))


def validation_frame(scorer: RiskScorer) -> pd.DataFrame:
    """Validation payments with their features AND the saved model scores."""
    _, val, _ = _splits(sum(scorer.metadata["rows"].values()))
    scores = pd.read_csv(Path(scorer.artifacts_dir) / "validation_scores.csv")[["payment_id", "risk_score"]]
    return val.merge(scores, on="payment_id", how="inner")


def _arrays(df: pd.DataFrame):
    return df.is_fraud.values, df.amount.values, df.risk_score.values


def scenarios() -> list[dict]:
    return [{"id": k, "name": v["name"], **v["assumptions"].to_dict()} for k, v in SCENARIOS.items()]


def sensitivity(scorer: RiskScorer, review: float, block: float, max_review_rate: float = 0.05) -> dict:
    """How do the chosen thresholds hold up if the merchant is really A, B or C?

    regret = cost with these thresholds - cost with the best thresholds for that scenario.
    A small regret everywhere means the choice is robust to wrong assumptions.
    """
    labels, amounts, scores = _arrays(validation_frame(scorer))
    decisions = decide(scores, review, block)
    rows = []
    for key, sc in SCENARIOS.items():
        a = sc["assumptions"]
        current = cost_breakdown(labels, amounts, decisions, a)
        best, _ = search_thresholds(labels, amounts, scores, a, max_review_rate=max_review_rate)
        rows.append({
            "scenario": key, "name": sc["name"],
            "cost_with_these_thresholds": current["total_cost"],
            "best_possible_cost": best["total_cost"],
            "best_thresholds": {"review": best["review_threshold"], "block": best["block_threshold"]},
            "regret": round(current["total_cost"] - best["total_cost"], 2),
            "regret_pct": round((current["total_cost"] - best["total_cost"]) / best["total_cost"], 4),
        })
    approved_fraud = (labels == 1) & (decisions == "APPROVE")
    return {
        "thresholds": {"review": review, "block": block},
        "scenarios": rows,
        "residual_risk": {                       # fraud still getting through with these thresholds
            "fraud_approved_count": int(approved_fraud.sum()),
            "fraud_approved_amount": round(float(amounts[approved_fraud].sum()), 2),
            "largest_missed_fraud": round(float(amounts[approved_fraud].max()), 2) if approved_fraud.any() else 0.0,
            "share_of_fraud_amount_missed": round(float(amounts[approved_fraud].sum() / max(amounts[labels == 1].sum(), 1)), 4),
        },
    }


def error_analysis(scorer: RiskScorer, segment: str) -> dict:
    """Where does the model fail? Recall and false alarms per group of payments."""
    if segment not in SEGMENTS:
        raise ValueError(f"segment must be one of: {', '.join(SEGMENTS)}")
    df = validation_frame(scorer)
    df = df.assign(group=SEGMENTS[segment](df), flagged=df.risk_score >= scorer.review_threshold)
    rows = []
    for group, g in df.groupby("group", observed=True):
        fraud, legit = g[g.is_fraud == 1], g[g.is_fraud == 0]
        rows.append({
            "group": str(group), "payments": int(len(g)), "fraud": int(len(fraud)),
            "fraud_rate": round(float(g.is_fraud.mean()), 4),
            "recall": round(float(fraud.flagged.mean()), 4) if len(fraud) else None,
            "missed_fraud": int((~fraud.flagged).sum()),
            "missed_fraud_amount": round(float(fraud.loc[~fraud.flagged, "amount"].sum()), 2),
            "false_alarm_rate": round(float(legit.flagged.mean()), 4) if len(legit) else None,
        })
    return {"segment": segment, "segments": list(SEGMENTS), "split": "validation",
            "rows": sorted(rows, key=lambda r: (r["recall"] is None, r["recall"] if r["recall"] is not None else 1))}


def interesting_cases(scorer: RiskScorer, per_kind: int = 5) -> list[dict]:
    """Notable mistakes and near-misses, ready to load into Risk Check."""
    df = validation_frame(scorer)
    r, b = scorer.review_threshold, scorer.block_threshold
    kinds = [
        ("Missed fraud (biggest amounts)", "The model approved these frauds",
         df[(df.is_fraud == 1) & (df.risk_score < r)].nlargest(per_kind, "amount")),
        ("Near miss", "Fraud scored just under the review threshold",
         df[(df.is_fraud == 1) & (df.risk_score < r)].nlargest(per_kind, "risk_score")),
        ("False alarm", "Honest payments the model wanted to block",
         df[(df.is_fraud == 0) & (df.risk_score >= b)].nlargest(per_kind, "risk_score")),
        ("Confident catch", "Fraud the model was surest about",
         df[(df.is_fraud == 1) & (df.risk_score >= b)].nlargest(per_kind, "risk_score")),
    ]
    out = []
    for kind, why, rows in kinds:
        for row in rows.itertuples(index=False):
            features = {f: (getattr(row, f).item() if hasattr(getattr(row, f), "item") else getattr(row, f)) for f in FEATURES}
            out.append({"kind": kind, "why": why, "payment_id": row.payment_id, "is_fraud": int(row.is_fraud),
                        "fraud_pattern": row.fraud_pattern, "risk_score": round(float(row.risk_score), 4),
                        "amount": float(row.amount), "features": features})
    return out


@lru_cache(maxsize=2)
def _baseline_scores(n_total: int) -> np.ndarray:
    """Re-fit the Logistic Regression baseline (takes ~2 s) to draw its curve."""
    from payshield.risk.train import train_baseline
    train, val, _ = _splits(n_total)
    return train_baseline(train).predict_proba(val[FEATURES])[:, 1]


def _interpolated_precision(labels, scores, grid: np.ndarray) -> np.ndarray:
    """Best precision reachable at each recall level (the standard 'interpolated' PR curve)."""
    precision, recall, _ = precision_recall_curve(labels, scores)
    return np.array([precision[recall >= r].max() for r in grid])


def pr_curves(scorer: RiskScorer) -> dict:
    df = validation_frame(scorer)
    n_total = sum(scorer.metadata["rows"].values())
    _, val, _ = _splits(n_total)
    lr = pd.Series(_baseline_scores(n_total), index=val.payment_id.values).reindex(df.payment_id).values
    labels = df.is_fraud.values
    grid = np.round(np.linspace(0, 1, 101), 2)
    cat_p = _interpolated_precision(labels, df.risk_score.values, grid)
    lr_p = _interpolated_precision(labels, lr, grid)
    return {
        "split": "validation", "fraud_rate": round(float(labels.mean()), 4),
        "curve": [{"recall": float(r), "catboost": round(float(c), 4), "logistic_regression": round(float(l), 4)}
                  for r, c, l in zip(grid, cat_p, lr_p)],
        "pr_auc": {k: v["pr_auc"] for k, v in scorer.metadata["validation"].items()},
    }


def benchmark(scorer: RiskScorer, runs: int = 200) -> dict:
    """Milliseconds per prediction: the model alone, and the full decision with rules + reasons."""
    df = validation_frame(scorer).head(runs)
    rows = df[FEATURES].to_dict("records")
    from catboost import Pool

    def timed(fn):
        times = []
        for row in rows:
            start = time.perf_counter()
            fn(row)
            times.append((time.perf_counter() - start) * 1000)
        t = np.array(times)
        return {"p50_ms": round(float(np.percentile(t, 50)), 2), "p95_ms": round(float(np.percentile(t, 95)), 2),
                "mean_ms": round(float(t.mean()), 2)}

    model_only = timed(lambda row: scorer.model.predict_proba(
        Pool(pd.DataFrame([row])[scorer.features], cat_features=scorer.categorical)))
    full = timed(scorer.score)
    return {"runs": len(rows), "model_only": model_only, "full_decision": full,
            "note": "full decision = model score + thresholds + merchant rules + SHAP reasons"}
