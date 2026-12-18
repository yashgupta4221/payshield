"""Score one order for return abuse: probability -> ALLOW / INSPECT / RESTRICT -> reasons."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd
from catboost import CatBoostClassifier, Pool

from payshield.returns.train import OUT

EXPLAIN = {
    "order_value": lambda v: f"Order value ₹{v:,.0f}",
    "items_in_order": lambda v: f"{int(v)} items in the order",
    "same_item_sizes": lambda v: f"{int(v)} sizes of the same item",
    "past_orders_90d": lambda v: f"{int(v)} orders in the last 90 days",
    "past_return_rate_90d": lambda v: f"Returned {v:.0%} of recent orders",
    "account_age_days": lambda v: f"Account is {int(v)} days old",
    "discount_pct": lambda v: f"{v:.0f}% discount",
    "is_sale_event": lambda v: "Bought during a sale" if v else "Not a sale purchase",
    "category": lambda v: f"Category: {v}",
    "payment_type": lambda v: "Cash on delivery" if v == "cod" else "Prepaid",
    "pincode_risk": lambda v: f"Delivery area risk: {v}",
}
ACTION_TEXT = {
    "ALLOW": "Normal free return",
    "INSPECT": "Refund only after the returned item is checked",
    "RESTRICT": "Prepaid only / no free return for this order",
}


class ReturnsModelNotReady(RuntimeError):
    pass


class ReturnsScorer:
    def __init__(self, out_dir: Path = OUT):
        if not (out_dir / "model.cbm").is_file():
            raise ReturnsModelNotReady("Returns model not trained. Run scripts/train_returns_model.py")
        self.metadata = json.loads((out_dir / "model_metadata.json").read_text())
        self.model = CatBoostClassifier()
        self.model.load_model(str(out_dir / "model.cbm"))
        self.features = self.metadata["features"]
        self.categorical = self.metadata["categorical_features"]
        self.inspect_t = self.metadata["thresholds"]["inspect"]
        self.restrict_t = self.metadata["thresholds"]["restrict"]

    def score(self, order: dict) -> dict:
        pool = Pool(pd.DataFrame([{f: order[f] for f in self.features}]), cat_features=self.categorical)
        risk = float(self.model.predict_proba(pool)[0, 1])
        action = "RESTRICT" if risk >= self.restrict_t else "INSPECT" if risk >= self.inspect_t else "ALLOW"
        shap = self.model.get_feature_importance(pool, type="ShapValues")[0][:-1]
        top = sorted(zip(self.features, shap), key=lambda p: abs(p[1]), reverse=True)[:3]
        return {
            "return_risk": round(risk, 4), "action": action, "action_text": ACTION_TEXT[action],
            "thresholds": {"inspect": self.inspect_t, "restrict": self.restrict_t},
            "top_reasons": [{"feature": f, "description": EXPLAIN[f](order[f]),
                             "effect": "raises risk" if v > 0 else "lowers risk", "impact": round(float(v), 3)}
                            for f, v in top],
        }


@lru_cache
def get_returns_scorer() -> ReturnsScorer:
    return ReturnsScorer()
