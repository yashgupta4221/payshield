"""Train the returns-abuse model: Logistic Regression baseline vs CatBoost.

Same discipline as the fraud model: chronological split, choose on validation,
test once. The actions are different though:

    ALLOW    - normal free return
    INSPECT  - refund only after the returned item is checked at the warehouse
    RESTRICT - prepaid only / no free return for this order

Settings come from config/training.yaml, costs from config/cost_assumptions.yaml.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from catboost import CatBoostClassifier
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from payshield.core.config_files import feature_set, load
from payshield.returns.synthetic import generate_orders
from payshield.risk.synthetic import split_by_time
from payshield.risk.train import evaluate

OUT = Path("artifacts/returns")

# What each outcome costs (INR, illustrative assumptions from config/cost_assumptions.yaml)
_COSTS = load("cost_assumptions")["returns"]
ABUSE_LOSS_RATE = _COSTS["abuse_loss_rate"]
INSPECT_COST = float(_COSTS["inspect_cost"])
INSPECT_CATCH = _COSTS["inspect_catch"]
RESTRICT_LOST_MARGIN = _COSTS["restrict_lost_margin"]


def settings() -> dict:
    return load("training")["returns_model"]


def return_cost(labels: np.ndarray, values: np.ndarray, scores: np.ndarray, inspect_t: float, restrict_t: float) -> dict:
    allow = scores < inspect_t
    restrict = scores >= restrict_t
    inspect = ~allow & ~restrict
    abuse, honest = labels == 1, labels == 0
    loss_allowed = float((ABUSE_LOSS_RATE * values[abuse & allow]).sum())
    loss_inspected = float(((1 - INSPECT_CATCH) * ABUSE_LOSS_RATE * values[abuse & inspect]).sum())
    inspection = float(INSPECT_COST * inspect.sum())
    honest_restricted = float((RESTRICT_LOST_MARGIN * values[honest & restrict]).sum())
    return {
        "total_cost": round(loss_allowed + loss_inspected + inspection + honest_restricted, 2),
        "abuse_loss": round(loss_allowed + loss_inspected, 2),
        "inspection_cost": round(inspection, 2),
        "honest_customers_restricted_cost": round(honest_restricted, 2),
        "inspect_rate": round(float(inspect.mean()), 4),
        "restrict_rate": round(float(restrict.mean()), 4),
        "abuse_caught_rate": round(float((abuse & ~allow).sum() / max(abuse.sum(), 1)), 4),
    }


def choose_thresholds(labels, values, scores, max_inspect_rate: float | None = None) -> dict:
    cfg = settings()["thresholds"]
    max_inspect_rate = cfg["max_inspect_rate"] if max_inspect_rate is None else max_inspect_rate
    grid = np.round(np.arange(cfg["step"], 1.0, cfg["step"]), 3)
    best = None
    for i_t in grid:
        for r_t in grid[grid > i_t]:
            c = return_cost(labels, values, scores, i_t, r_t)
            if c["inspect_rate"] > max_inspect_rate:
                continue
            if best is None or c["total_cost"] < best["total_cost"]:
                best = {"inspect": float(i_t), "restrict": float(r_t), **c}
    return best


def train_returns(n: int | None = None, seed: int | None = None, iterations: int | None = None,
                  out_dir: Path = OUT) -> dict:
    cfg = settings()
    n = n or cfg["data"]["orders"]
    seed = cfg["data"]["seed"] if seed is None else seed
    numeric, categorical = feature_set("returns", cfg["feature_set"])
    features = numeric + categorical

    df = generate_orders(n=n, seed=seed)
    train, val, test = split_by_time(df, cfg["split"]["train"], cfg["split"]["validation"])
    y = "is_abusive_return"

    baseline = Pipeline([
        ("prep", ColumnTransformer([("num", StandardScaler(), numeric),
                                    ("cat", OneHotEncoder(handle_unknown="ignore"), categorical)])),
        ("logreg", LogisticRegression(max_iter=cfg["baseline"]["max_iter"], class_weight=cfg["baseline"]["class_weight"])),
    ]).fit(train[features], train[y])
    cb = cfg["catboost"]
    model = CatBoostClassifier(iterations=iterations or cb["iterations"], learning_rate=cb["learning_rate"], depth=cb["depth"],
                               cat_features=categorical, random_seed=seed, verbose=False,
                               allow_writing_files=False).fit(train[features], train[y])

    val_scores = model.predict_proba(val[features])[:, 1]
    validation = {
        "logistic_regression": evaluate(val[y].values, baseline.predict_proba(val[features])[:, 1]),
        "catboost": evaluate(val[y].values, val_scores),
    }
    t = choose_thresholds(val[y].values, val.order_value.values, val_scores)
    test_scores = model.predict_proba(test[features])[:, 1]
    test_metrics = evaluate(test[y].values, test_scores)
    test_cost = return_cost(test[y].values, test.order_value.values, test_scores, t["inspect"], t["restrict"])
    allow_all = return_cost(test[y].values, test.order_value.values, test_scores, 1.0, 1.0001)

    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_model(str(out_dir / "model.cbm"))
    meta = {
        "model": "catboost", "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data": f"synthetic orders, {n:,} rows, chronological 70/15/15 split",
        "feature_set": cfg["feature_set"],
        "features": features, "categorical_features": categorical,
        "validation": validation, "test": test_metrics,
        "thresholds": {"inspect": t["inspect"], "restrict": t["restrict"], "selected_on": "validation",
                       "max_inspect_rate": cfg["thresholds"]["max_inspect_rate"]},
        "test_cost": test_cost, "test_cost_allow_all": allow_all,
        "assumptions": {"abuse_loss_rate": ABUSE_LOSS_RATE, "inspect_cost": INSPECT_COST,
                        "inspect_catch": INSPECT_CATCH, "restrict_lost_margin": RESTRICT_LOST_MARGIN},
    }
    (out_dir / "model_metadata.json").write_text(json.dumps(meta, indent=2))
    return meta
