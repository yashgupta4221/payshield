"""Several models x feature sets, each trained on TRAIN and judged on VALIDATION only.

Every run is one row in artifacts/ieee/experiments.csv (and reports/ieee/experiments.json),
including the ones that lose or fail to converge - that is the honest record.
The best validation PR-AUC becomes the selected model; its thresholds are then chosen
on VALIDATION by rupee cost. The TEST split is not touched here.
"""
from __future__ import annotations

import hashlib
import json
import time
import warnings
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
from sklearn.compose import ColumnTransformer
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from payshield.core.config_files import feature_set, load
from payshield.ieee.data import LABEL, read_split, settings
from payshield.ieee.paths import PATHS, IEEEPaths
from payshield.risk.cost import CostAssumptions, cost_breakdown, decide, search_thresholds

DISPLAY = ["TransactionID", "TransactionDT", "TransactionAmt", "amount_inr", "ProductCD", "card4", "card6",
           "P_emaildomain", "DeviceType", "identity_available"]


def features_for(name: str) -> tuple[list[str], list[str]]:
    return feature_set("ieee", name)


def prepare_frame(df: pd.DataFrame, numeric: list[str], categorical: list[str]) -> pd.DataFrame:
    """CatBoost needs text categories (no NaN); numbers may stay NaN."""
    out = df[numeric + categorical].copy()
    for c in categorical:
        out[c] = out[c].astype("string").fillna("missing").astype(str)
    return out


def build_model(spec: dict, numeric: list[str], categorical: list[str]):
    if spec["model"] == "logistic_regression":
        prep = ColumnTransformer([
            ("num", Pipeline([("impute", SimpleImputer(strategy="median", add_indicator=True)),
                              ("scale", StandardScaler())]), numeric),
            ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=50), categorical),
        ])
        weight = None if spec.get("class_weight") in (None, "none") else spec["class_weight"]
        return Pipeline([("prep", prep), ("logreg", LogisticRegression(
            max_iter=spec.get("max_iter", 200), solver=spec.get("solver", "lbfgs"), class_weight=weight))])
    cfg = settings()["catboost"]
    weights = None if spec.get("class_weight") in (None, "none") else spec["class_weight"]
    return CatBoostClassifier(iterations=spec.get("iterations", cfg["iterations"]), learning_rate=cfg["learning_rate"],
                              depth=cfg["depth"], random_seed=cfg["seed"], auto_class_weights=weights,
                              cat_features=categorical, verbose=False, allow_writing_files=False,
                              thread_count=cfg.get("threads", -1))


def metrics(labels: np.ndarray, scores: np.ndarray) -> dict:
    pred = (scores >= 0.5).astype(int)
    top = scores >= np.quantile(scores, 0.99)
    return {
        "pr_auc": round(float(average_precision_score(labels, scores)), 4),
        "roc_auc": round(float(roc_auc_score(labels, scores)), 4),
        "precision_at_0_5": round(float(precision_score(labels, pred, zero_division=0)), 4),
        "recall_at_0_5": round(float(recall_score(labels, pred, zero_division=0)), 4),
        "precision_top_1pct": round(float(labels[top].mean()), 4),
        "recall_top_1pct": round(float(labels[top].sum() / max(labels.sum(), 1)), 4),
        "brier": round(float(brier_score_loss(labels, scores)), 4),
        "fraud_rate": round(float(labels.mean()), 4),
    }


def run_experiments(paths: IEEEPaths = PATHS, only: list[str] | None = None) -> pd.DataFrame:
    paths.ensure()
    train, val = read_split("train", paths), read_split("validation", paths)
    y_train, y_val = train[LABEL].values, val[LABEL].values
    rows, best = [], None
    for spec in settings()["experiments"]:
        if only and spec["id"] not in only:
            continue
        numeric, categorical = features_for(spec["feature_set"])
        model = build_model(spec, numeric, categorical)
        x_train, x_val = prepare_frame(train, numeric, categorical), prepare_frame(val, numeric, categorical)
        start = time.perf_counter()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ConvergenceWarning)
            model.fit(x_train, y_train)
        seconds = time.perf_counter() - start
        converged = not any(issubclass(w.category, ConvergenceWarning) for w in caught)
        scores = model.predict_proba(x_val)[:, 1]
        row = {"experiment_id": spec["id"], "model": spec["model"], "feature_set": spec["feature_set"],
               "class_weight": spec.get("class_weight") or "none", "features": len(numeric) + len(categorical),
               "train_rows": len(train), "validation_rows": len(val), **metrics(y_val, scores),
               "train_seconds": round(seconds, 1), "converged": converged,
               "notes": spec.get("notes", "") + ("" if converged else " Did NOT converge (ConvergenceWarning)."),
               "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        rows.append(row)
        print(f"  {row['experiment_id']:<28} PR-AUC {row['pr_auc']:.4f}  ROC-AUC {row['roc_auc']:.4f}  "
              f"{row['train_seconds']:>6.1f}s{'' if converged else '  (did not converge)'}")
        if converged and (best is None or row["pr_auc"] > best[0]["pr_auc"]):
            best = (row, spec, model, scores)

    log = pd.DataFrame(rows)
    log.to_csv(paths.artifacts / "experiments.csv", index=False)
    paths.report("experiments").write_text(json.dumps({"split": "validation", "experiments": rows}, indent=2))
    if best:
        _save_selected(paths, *best, val)
    return log


def _save_selected(paths: IEEEPaths, row: dict, spec: dict, model, scores: np.ndarray, val: pd.DataFrame) -> None:
    numeric, categorical = features_for(spec["feature_set"])
    model_path = paths.artifacts / "model.joblib"
    joblib.dump(model, model_path)
    val[[c for c in DISPLAY if c in val] + [LABEL]].assign(risk_score=scores).to_parquet(
        paths.artifacts / "validation_scores.parquet", index=False)
    (paths.artifacts / "selected.json").write_text(json.dumps({
        "experiment_id": spec["id"], "model": spec["model"], "feature_set": spec["feature_set"],
        "numeric": numeric, "categorical": categorical, "validation": row,
        "model_sha256": sha256(model_path), "thresholds": None,
    }, indent=2))


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def choose_thresholds(paths: IEEEPaths = PATHS) -> dict:
    """Cheapest review/block pair on VALIDATION, within the analysts' review capacity."""
    selected = json.loads((paths.artifacts / "selected.json").read_text())
    val = pd.read_parquet(paths.artifacts / "validation_scores.parquet")
    labels, amounts, scores = val[LABEL].values, val.amount_inr.values, val.risk_score.values
    a = CostAssumptions()
    capacity = settings()["thresholds"]["max_review_rate"]
    best, _ = search_thresholds(labels, amounts, scores, a, max_review_rate=capacity)
    selected["thresholds"] = {"review": best["review_threshold"], "block": best["block_threshold"],
                              "selected_on": "validation", "max_review_rate": capacity,
                              "frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    selected["validation_cost"] = cost_breakdown(labels, amounts, decide(scores, best["review_threshold"],
                                                                         best["block_threshold"]), a)
    selected["validation_cost_approve_all"] = cost_breakdown(labels, amounts, np.full(len(labels), "APPROVE", dtype=object), a)
    selected["assumptions"] = a.to_dict()
    (paths.artifacts / "selected.json").write_text(json.dumps(selected, indent=2))
    paths.report("selected_model").write_text(json.dumps(selected, indent=2))
    return selected
