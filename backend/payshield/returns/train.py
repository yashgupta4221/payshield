"""Train the returns-abuse model: Logistic Regression baseline vs CatBoost.

Same discipline as the fraud model: chronological split, choose on validation,
test once. The actions are different though:

    ALLOW    - normal free return
    INSPECT  - refund only after the returned item is checked at the warehouse
    RESTRICT - prepaid only / no free return for this order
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

from payshield.returns.synthetic import CATEGORICAL_FEATURES, FEATURES, NUMERIC_FEATURES, generate_orders
from payshield.risk.synthetic import split_by_time
from payshield.risk.train import evaluate

OUT = Path("artifacts/returns")

# What each outcome costs (INR, illustrative assumptions)
ABUSE_LOSS_RATE = 0.30     # an abusive return loses ~30% of the order value (used item, 2-way shipping)
INSPECT_COST = 60.0        # warehouse check per inspected return
INSPECT_CATCH = 0.80       # inspection stops 80% of abusive refunds
RESTRICT_LOST_MARGIN = 0.12  # an honest customer restricted may cancel: ~12% of value in lost margin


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


def choose_thresholds(labels, values, scores, max_inspect_rate: float = 0.10) -> dict:
    grid = np.round(np.arange(0.025, 1.0, 0.025), 3)
    best = None
    for i_t in grid:
        for r_t in grid[grid > i_t]:
            c = return_cost(labels, values, scores, i_t, r_t)
            if c["inspect_rate"] > max_inspect_rate:
                continue
            if best is None or c["total_cost"] < best["total_cost"]:
                best = {"inspect": float(i_t), "restrict": float(r_t), **c}
    return best


def train_returns(n: int = 40_000, seed: int = 11, iterations: int = 500, out_dir: Path = OUT) -> dict:
    df = generate_orders(n=n, seed=seed)
    train, val, test = split_by_time(df)
    y = "is_abusive_return"

    baseline = Pipeline([
        ("prep", ColumnTransformer([("num", StandardScaler(), NUMERIC_FEATURES),
                                    ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES)])),
        ("logreg", LogisticRegression(max_iter=2000, class_weight="balanced")),
    ]).fit(train[FEATURES], train[y])
    model = CatBoostClassifier(iterations=iterations, learning_rate=0.05, depth=5, cat_features=CATEGORICAL_FEATURES,
                               random_seed=seed, verbose=False, allow_writing_files=False).fit(train[FEATURES], train[y])

    val_scores = model.predict_proba(val[FEATURES])[:, 1]
    validation = {
        "logistic_regression": evaluate(val[y].values, baseline.predict_proba(val[FEATURES])[:, 1]),
        "catboost": evaluate(val[y].values, val_scores),
    }
    t = choose_thresholds(val[y].values, val.order_value.values, val_scores)
    test_scores = model.predict_proba(test[FEATURES])[:, 1]
    test_metrics = evaluate(test[y].values, test_scores)
    test_cost = return_cost(test[y].values, test.order_value.values, test_scores, t["inspect"], t["restrict"])
    allow_all = return_cost(test[y].values, test.order_value.values, test_scores, 1.0, 1.0001)

    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_model(str(out_dir / "model.cbm"))
    meta = {
        "model": "catboost", "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data": f"synthetic orders, {n:,} rows, chronological 70/15/15 split",
        "features": FEATURES, "categorical_features": CATEGORICAL_FEATURES,
        "validation": validation, "test": test_metrics,
        "thresholds": {"inspect": t["inspect"], "restrict": t["restrict"], "selected_on": "validation",
                       "max_inspect_rate": 0.10},
        "test_cost": test_cost, "test_cost_allow_all": allow_all,
        "assumptions": {"abuse_loss_rate": ABUSE_LOSS_RATE, "inspect_cost": INSPECT_COST,
                        "inspect_catch": INSPECT_CATCH, "restrict_lost_margin": RESTRICT_LOST_MARGIN},
    }
    (out_dir / "model_metadata.json").write_text(json.dumps(meta, indent=2))
    return meta
