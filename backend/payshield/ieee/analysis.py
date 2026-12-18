"""What didn't work, the transactions browser, and the pipeline status."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from payshield.ieee.data import DAY, LABEL
from payshield.ieee.paths import PATHS, IEEEPaths
from payshield.risk.cost import CostAssumptions, decide


def _read(path):
    return json.loads(path.read_text()) if path.is_file() else None


def status(paths: IEEEPaths | None = None) -> dict:
    paths = paths or PATHS
    steps = [
        ("raw data downloaded", (paths.raw / "train_transaction.csv").is_file(), "copy the Kaggle CSVs into backend/data/raw/ieee-cis/"),
        ("data check", paths.report("data_check").is_file(), "make ieee-check"),
        ("prepared + split", paths.split("validation").is_file(), "make ieee-prepare"),
        ("EDA + split report", paths.report("eda").is_file(), "make ieee-eda"),
        ("experiments", paths.report("experiments").is_file(), "make ieee-experiments"),
        ("thresholds frozen", bool((_read(paths.artifacts / "selected.json") or {}).get("thresholds")), "make ieee-thresholds"),
        ("held-out test (once)", paths.report("final_test_metrics").is_file(), "make ieee-evaluate"),
        ("failure analysis", paths.report("failure_analysis").is_file(), "make ieee-analysis"),
    ]
    return {"steps": [{"step": s, "done": d, "command": c} for s, d, c in steps],
            "held_out_record": _read(paths.report("held_out_test_access"))}


def report(name: str, paths: IEEEPaths | None = None):
    paths = paths or PATHS
    return _read(paths.report(name))


# ---------------------------------------------------------------- what didn't work
def _segment_recall(val: pd.DataFrame, review: float) -> list[dict]:
    val = val.assign(flagged=val.risk_score >= review,
                     amount_band=pd.cut(val.TransactionAmt, [0, 50, 200, 1000, 1e9], labels=["< $50", "$50-200", "$200-1k", "$1k+"]).astype(str),
                     has_identity=val.identity_available.map({0: "no identity data", 1: "identity data"}))
    out = []
    for col in ("ProductCD", "card6", "has_identity", "amount_band"):
        for value, g in val.groupby(val[col].astype("string").fillna("missing")):
            fraud = g[g[LABEL] == 1]
            if len(fraud) >= 20:
                out.append({"segment": f"{col} = {value}", "transactions": len(g), "fraud": len(fraud),
                            "recall": round(float(fraud.flagged.mean()), 4)})
    return sorted(out, key=lambda r: r["recall"])


def failure_analysis(paths: IEEEPaths | None = None) -> dict:
    paths = paths or PATHS
    findings = []
    experiments = (_read(paths.report("experiments")) or {}).get("experiments", [])
    selected = _read(paths.artifacts / "selected.json")
    final = _read(paths.report("final_test_metrics"))

    for e in experiments:
        if not e["converged"]:
            findings.append({"title": f"{e['experiment_id']} did not converge",
                             "detail": "Logistic Regression stopped at its iteration limit, so its weights are unreliable. "
                                       "It was excluded from model selection.",
                             "evidence": f"PR-AUC {e['pr_auc']} after {e['train_seconds']}s"})
    by_id = {e["experiment_id"]: e for e in experiments}
    for e in experiments:
        if e["model"] == "logistic_regression" and e["converged"] and e["precision_at_0_5"] > 0.5 and e["recall_at_0_5"] < 0.2:
            findings.append({"title": f"The usual 0.5 threshold is wrong for {e['experiment_id']}",
                             "detail": "At 0.5 the model looks precise but misses most fraud. Thresholds must come from cost, not from 0.5.",
                             "evidence": f"precision {e['precision_at_0_5']}, recall {e['recall_at_0_5']}"})
    weighted = [e for e in experiments if e["model"] == "catboost" and e["class_weight"] != "none"]
    for w in weighted:
        plain = next((e for e in experiments if e["model"] == "catboost" and e["feature_set"] == w["feature_set"]
                      and e["class_weight"] == "none"), None)
        if plain and w["pr_auc"] <= plain["pr_auc"]:
            findings.append({"title": f"Class weighting ({w['class_weight']}) did not help CatBoost",
                             "detail": "Re-weighting rare fraud changes the score scale but did not rank fraud better.",
                             "evidence": f"PR-AUC {w['pr_auc']} vs {plain['pr_auc']} unweighted"})
    sets = {e["feature_set"]: e["pr_auc"] for e in experiments if e["model"] == "catboost" and e["class_weight"] == "none"}
    if len(sets) > 1:
        ordered = sorted(sets.items(), key=lambda kv: kv[1])
        findings.append({"title": "Not every extra column helps",
                         "detail": "Feature sets ranked by CatBoost validation PR-AUC (worst first).",
                         "evidence": ", ".join(f"{k} {v}" for k, v in ordered)})

    segments = []
    if selected and selected.get("thresholds"):
        val = pd.read_parquet(paths.artifacts / "validation_scores.parquet")
        segments = _segment_recall(val, selected["thresholds"]["review"])
        if segments:
            worst = segments[0]
            findings.append({"title": f"Weakest segment: {worst['segment']}",
                             "detail": "Fraud caught (review or block) is lowest here on validation.",
                             "evidence": f"{worst['recall']:.0%} of {worst['fraud']} frauds caught"})
    if final:
        v = final["validation_same_thresholds"]
        for key, label in (("pr_auc", "PR-AUC"), ("precision_at_block", "precision at block"), ("recall_at_block", "recall at block")):
            drop = v[key] - final[key]
            if drop > 0.01:
                findings.append({"title": f"{label} dropped on the held-out test",
                                 "detail": "Newer payments look different from the validation period (fraud patterns drift). "
                                           "The thresholds were NOT re-tuned on test - that would be cheating.",
                                 "evidence": f"validation {v[key]} -> test {final[key]} ({drop:+.3f} lost)"})
    result = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "findings": findings, "weakest_segments": segments[:8]}
    paths.report("failure_analysis").write_text(json.dumps(result, indent=2))
    return result


# ---------------------------------------------------------------- transactions browser
def transactions(paths: IEEEPaths | None = None, decision: str | None = None, errors_only: bool = False,
                 product: str | None = None, truth: str | None = None, sort: str = "risk",
                 limit: int = 50, offset: int = 0) -> dict:
    """Real VALIDATION transactions with labels, scores, decisions, cost and MODEL ERROR flags."""
    paths = paths or PATHS
    selected = _read(paths.artifacts / "selected.json")
    if not selected or not selected.get("thresholds"):
        raise FileNotFoundError("Run the experiments and thresholds first (make ieee-experiments ieee-thresholds)")
    review, block = selected["thresholds"]["review"], selected["thresholds"]["block"]
    a = CostAssumptions(**selected["assumptions"])
    df = pd.read_parquet(paths.artifacts / "validation_scores.parquet")
    fraud = df[LABEL].values == 1
    dec = decide(df.risk_score.values, review, block)
    amt = df.amount_inr.values
    cost = np.select(
        [fraud & (dec == "APPROVE"), fraud & (dec == "REVIEW"), ~fraud & (dec == "REVIEW"), ~fraud & (dec == "BLOCK")],
        [amt + a.chargeback_fee, a.review_cost + (1 - a.review_catch_rate) * (amt + a.chargeback_fee),
         a.review_cost + a.review_dropout_rate * a.margin_rate * amt, a.margin_rate * amt], default=0.0)
    df = df.assign(decision=dec, model_class_at_0_5=(df.risk_score >= 0.5).astype(int), estimated_cost=np.round(cost, 2),
                   day=(df.TransactionDT // DAY).astype(int),
                   error=np.where(fraud & (dec == "APPROVE"), "missed fraud",
                                  np.where(~fraud & (dec == "BLOCK"), "good customer blocked", "")))
    counts = {"transactions": len(df), "errors": int((df.error != "").sum()),
              "missed_fraud": int((df.error == "missed fraud").sum()),
              "good_blocked": int((df.error == "good customer blocked").sum()),
              "by_decision": {k: int(v) for k, v in pd.Series(dec).value_counts().items()},
              "total_estimated_cost": round(float(cost.sum()), 2)}
    if decision:
        df = df[df.decision == decision.upper()]
    if errors_only:
        df = df[df.error != ""]
    if product:
        df = df[df.ProductCD == product]
    if truth in ("fraud", "legit"):
        df = df[df[LABEL] == (1 if truth == "fraud" else 0)]
    order = {"risk": ("risk_score", False), "cost": ("estimated_cost", False), "amount": ("TransactionAmt", False),
             "time": ("TransactionDT", True)}[sort]
    df = df.sort_values(order[0], ascending=order[1])
    page = df.iloc[offset: offset + limit]
    cols = ["TransactionID", "day", "TransactionAmt", "amount_inr", "ProductCD", "card4", "card6", "P_emaildomain",
            "DeviceType", "risk_score", "model_class_at_0_5", "decision", LABEL, "error", "estimated_cost"]
    rows = json.loads(page[[c for c in cols if c in page]].to_json(orient="records"))
    return {"split": "validation", "thresholds": {"review": review, "block": block}, "summary": counts,
            "matching": len(df), "offset": offset, "limit": limit, "rows": rows,
            "products": sorted(pd.read_parquet(paths.artifacts / "validation_scores.parquet", columns=["ProductCD"])
                               .ProductCD.dropna().unique().tolist())}
