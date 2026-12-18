"""Train and compare fraud models.

Two models are trained on the TRAIN split and compared on VALIDATION:
  * Logistic Regression - simple, fast baseline (one weight per feature)
  * CatBoost           - gradient-boosted trees, handles categories natively
                         and learns combinations of features (fraud patterns)

The winner is scored ONCE on the TEST split (the newest payments) and saved.
All settings come from config/training.yaml and config/feature_sets.yaml.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from payshield.core.config_files import feature_set, load
from payshield.risk.synthetic import generate_payments, split_by_time

ARTIFACTS = Path("artifacts")


def settings() -> dict:
    return load("training")["fraud_model"]


def columns(name: str | None = None) -> tuple[list[str], list[str]]:
    return feature_set("fraud", name or settings()["feature_set"])


def evaluate(labels: np.ndarray, scores: np.ndarray) -> dict:
    """Metrics that make sense when fraud is rare (~3.5%).

    * pr_auc   - average precision: how well fraud is ranked above normal payments.
                 A random model scores roughly the fraud rate.
    * roc_auc  - chance a random fraud scores higher than a random normal payment.
    * precision_top_1pct / recall_top_1pct - if analysts check only the riskiest
                 1% of payments, how many are fraud, and how much fraud is caught.
    """
    top = scores >= np.quantile(scores, 0.99)
    caught = labels[top].sum()
    return {
        "pr_auc": round(float(average_precision_score(labels, scores)), 4),
        "roc_auc": round(float(roc_auc_score(labels, scores)), 4),
        "precision_top_1pct": round(float(caught / max(top.sum(), 1)), 4),
        "recall_top_1pct": round(float(caught / max(labels.sum(), 1)), 4),
        "fraud_rate": round(float(labels.mean()), 4),
    }


def train_baseline(train: pd.DataFrame, feature_set_name: str | None = None) -> Pipeline:
    numeric, categorical = columns(feature_set_name)
    cfg = settings()["baseline"]
    preprocess = ColumnTransformer([
        ("numbers", StandardScaler(), numeric),
        ("categories", OneHotEncoder(handle_unknown="ignore"), categorical),
    ])
    model = Pipeline([
        ("preprocess", preprocess),
        ("logreg", LogisticRegression(max_iter=cfg["max_iter"], class_weight=cfg["class_weight"])),
    ])
    return model.fit(train[numeric + categorical], train.is_fraud)


def train_catboost(train: pd.DataFrame, iterations: int | None = None, seed: int | None = None,
                   feature_set_name: str | None = None) -> CatBoostClassifier:
    numeric, categorical = columns(feature_set_name)
    cfg = settings()["catboost"]
    model = CatBoostClassifier(
        iterations=iterations or cfg["iterations"],
        learning_rate=cfg["learning_rate"],
        depth=cfg["depth"],
        cat_features=categorical,
        random_seed=cfg["seed"] if seed is None else seed,
        verbose=False,
        allow_writing_files=False,  # no catboost_info/ log folder
    )
    return model.fit(train[numeric + categorical], train.is_fraud)


def run_training(n: int | None = None, seed: int | None = None, iterations: int | None = None,
                 out_dir: Path = ARTIFACTS) -> dict:
    cfg = settings()
    n = n or cfg["data"]["payments"]
    seed = cfg["data"]["seed"] if seed is None else seed
    numeric, categorical = columns()
    features = numeric + categorical

    df = generate_payments(n=n, seed=seed)
    train, val, test = split_by_time(df, cfg["split"]["train"], cfg["split"]["validation"])

    baseline = train_baseline(train)
    catboost = train_catboost(train, iterations=iterations, seed=seed)

    validation = {
        "logistic_regression": evaluate(val.is_fraud.values, baseline.predict_proba(val[features])[:, 1]),
        "catboost": evaluate(val.is_fraud.values, catboost.predict_proba(val[features])[:, 1]),
    }
    winner = max(validation, key=lambda name: validation[name]["pr_auc"])

    # The test split is touched only here, once, for the chosen model.
    val_scores = catboost.predict_proba(val[features])[:, 1]
    test_scores = catboost.predict_proba(test[features])[:, 1]
    test_metrics = evaluate(test.is_fraud.values, test_scores)

    out_dir.mkdir(parents=True, exist_ok=True)
    catboost.save_model(str(out_dir / "model.cbm"))
    # Saved scores let later steps (cost-based thresholds) work without retraining.
    keep = ["payment_id", "amount", "is_fraud", "fraud_pattern"]
    val[keep].assign(risk_score=val_scores).to_csv(out_dir / "validation_scores.csv", index=False)
    test[keep].assign(risk_score=test_scores).to_csv(out_dir / "test_scores.csv", index=False)

    metadata = {
        "model": "catboost",
        "validation_winner": winner,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data": f"synthetic, {n:,} payments, chronological 70/15/15 split",
        "feature_set": cfg["feature_set"],
        "rows": {"train": len(train), "validation": len(val), "test": len(test)},
        "features": features,
        "categorical_features": categorical,
        "validation": validation,
        "test": test_metrics,
    }
    (out_dir / "model_metadata.json").write_text(json.dumps(metadata, indent=2))
    return metadata
