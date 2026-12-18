"""The ONE held-out test evaluation.

Rules (enforced in code, recorded in reports/ieee/held_out_test_access.json):
  * the model and thresholds must already be frozen on VALIDATION
  * the saved model file must be byte-for-byte the selected one (sha256 check)
  * it runs at most once: the access record is written BEFORE the test file is opened,
    so even a crash counts as "used"
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score

from payshield.ieee.data import LABEL
from payshield.ieee.experiments import DISPLAY, prepare_frame, sha256
from payshield.ieee.paths import PATHS, IEEEPaths
from payshield.risk.cost import CostAssumptions, cost_breakdown, decide


class HeldOutAlreadyUsed(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def interpolated_curve(labels, scores, points: int = 51) -> list[dict]:
    precision, recall, _ = precision_recall_curve(labels, scores)
    grid = np.linspace(0, 1, points)
    return [{"recall": round(float(r), 2), "precision": round(float(precision[recall >= r].max()), 4)} for r in grid]


def at_thresholds(labels, amounts, scores, review: float, block: float) -> dict:
    blocked, flagged, fraud = scores >= block, scores >= review, labels == 1
    tp = int((blocked & fraud).sum())
    precision = tp / max(blocked.sum(), 1)
    recall = tp / max(fraud.sum(), 1)
    return {
        "precision_at_block": round(float(precision), 4),
        "recall_at_block": round(float(recall), 4),
        "f1_at_block": round(float(2 * precision * recall / max(precision + recall, 1e-9)), 4),
        "recall_review_or_block": round(float((flagged & fraud).sum() / max(fraud.sum(), 1)), 4),
        "fraud_value_capture_at_block": round(float(amounts[blocked & fraud].sum() / max(amounts[fraud].sum(), 1)), 4),
        "share_blocked": round(float(blocked.mean()), 4),
        "false_positives_at_block": int((blocked & ~fraud).sum()),
        "false_negatives_at_block": int((~blocked & fraud).sum()),
        "lift_over_base_rate": round(float(precision / max(fraud.mean(), 1e-9)), 1),
    }


def evaluate(paths: IEEEPaths = PATHS) -> dict:
    record_path = paths.report("held_out_test_access")
    if record_path.is_file():
        record = json.loads(record_path.read_text())
        raise HeldOutAlreadyUsed(f"The held-out test was already used ({record['status']} at {record['updated_at']}). "
                                 "It is never re-used: start a new project phase with fresh data instead.")
    selected = json.loads((paths.artifacts / "selected.json").read_text())
    if not selected.get("thresholds"):
        raise RuntimeError("Choose thresholds on validation first (make ieee-thresholds)")
    model_path = paths.artifacts / "model.joblib"
    digest = sha256(model_path)
    if digest != selected["model_sha256"]:
        raise RuntimeError("model.joblib changed after selection - refusing to evaluate")
    review, block = selected["thresholds"]["review"], selected["thresholds"]["block"]

    record = {"status": "started", "experiment_id": selected["experiment_id"], "model_sha256": digest,
              "review_threshold": review, "block_threshold": block, "selection_split": "validation",
              "held_out_test_path": str(paths.split("test")), "model_retrained_for_test": False,
              "started_at": _now(), "updated_at": _now()}
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_text(json.dumps(record, indent=2))            # written BEFORE the test file is opened

    test = pd.read_parquet(paths.split("test"))
    model = joblib.load(model_path)
    scores = model.predict_proba(prepare_frame(test, selected["numeric"], selected["categorical"]))[:, 1]
    labels, amounts = test[LABEL].values, test.amount_inr.values
    a = CostAssumptions(**selected["assumptions"])
    decisions = decide(scores, review, block)
    result = {
        "created_at": _now(), "split": "test (newest 15%, used once)",
        "experiment_id": selected["experiment_id"], "thresholds": {"review": review, "block": block},
        "transactions": len(test), "fraud": int(labels.sum()), "fraud_rate": round(float(labels.mean()), 4),
        "pr_auc": round(float(average_precision_score(labels, scores)), 4),
        "roc_auc": round(float(roc_auc_score(labels, scores)), 4),
        **at_thresholds(labels, amounts, scores, review, block),
        "cost": cost_breakdown(labels, amounts, decisions, a),
        "cost_approve_all": cost_breakdown(labels, amounts, np.full(len(labels), "APPROVE", dtype=object), a),
        "curve": interpolated_curve(labels, scores),
    }
    val = pd.read_parquet(paths.artifacts / "validation_scores.parquet")
    result["validation_same_thresholds"] = {
        "pr_auc": selected["validation"]["pr_auc"],
        **at_thresholds(val[LABEL].values, val.amount_inr.values, val.risk_score.values, review, block),
        "curve": interpolated_curve(val[LABEL].values, val.risk_score.values),
    }
    test[[c for c in DISPLAY if c in test] + [LABEL]].assign(risk_score=scores, decision=decisions).to_parquet(
        paths.artifacts / "test_predictions.parquet", index=False)
    paths.report("final_test_metrics").write_text(json.dumps(result, indent=2))
    record.update(status="complete", updated_at=_now(), test_rows=len(test))
    record_path.write_text(json.dumps(record, indent=2))
    return result
