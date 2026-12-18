"""Score one payment: probability -> decision -> merchant rules -> reasons."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool

from payshield.core.config import get_settings
from payshield.risk.cost import decide
from payshield.risk.rules import fired_rules, load_rules, strictest

# Plain-English wording for each feature, used to explain decisions
EXPLAIN = {
    "amount": lambda v: f"Amount ₹{v:,.0f}",
    "hour": lambda v: f"Payment at {int(v):02d}:00",
    "account_age_days": lambda v: f"Account is {int(v)} days old",
    "txn_count_24h": lambda v: f"{int(v)} payments in the last 24h",
    "distinct_cards_24h": lambda v: f"{int(v)} different cards in the last 24h",
    "failed_attempts_24h": lambda v: f"{int(v)} failed attempts in the last 24h",
    "prior_chargebacks": lambda v: f"{int(v)} previous chargebacks",
    "is_new_device": lambda v: "New device" if v else "Known device",
    "ip_country_mismatch": lambda v: "IP country differs from card" if v else "IP country matches card",
    "billing_shipping_mismatch": lambda v: "Billing and shipping differ" if v else "Billing and shipping match",
    "email_domain_risk": lambda v: f"Email domain risk: {v}",
    "payment_method": lambda v: f"Paid by {str(v).replace('_', ' ')}",
}


class ModelNotReady(RuntimeError):
    pass


class RiskScorer:
    def __init__(self, artifacts_dir: str | Path, rules_path: str | Path):
        artifacts = Path(artifacts_dir)
        self.artifacts_dir = artifacts
        meta_path = artifacts / "model_metadata.json"
        if not (artifacts / "model.cbm").is_file() or not meta_path.is_file():
            raise ModelNotReady("Model not trained. Run scripts/train_model.py then scripts/choose_thresholds.py")
        self.metadata = json.loads(meta_path.read_text())
        if "thresholds" not in self.metadata:
            raise ModelNotReady("Thresholds not chosen. Run scripts/choose_thresholds.py")
        self.model = CatBoostClassifier()
        self.model.load_model(str(artifacts / "model.cbm"))
        self.features = self.metadata["features"]
        self.categorical = self.metadata["categorical_features"]
        self.review_threshold = self.metadata["thresholds"]["review"]
        self.block_threshold = self.metadata["thresholds"]["block"]
        self.rules = load_rules(rules_path)

    def score(self, payment: dict[str, Any]) -> dict[str, Any]:
        row = pd.DataFrame([{name: payment[name] for name in self.features}])
        pool = Pool(row, cat_features=self.categorical)
        risk = float(self.model.predict_proba(pool)[0, 1])
        model_decision = str(decide(np.array([risk]), self.review_threshold, self.block_threshold)[0])

        hits = fired_rules(payment, self.rules)
        decision = strictest(model_decision, *[rule.action for rule in hits])

        # SHAP values: how much each feature pushed THIS payment's risk up or down
        shap = self.model.get_feature_importance(pool, type="ShapValues")[0][:-1]
        top = sorted(zip(self.features, shap), key=lambda pair: abs(pair[1]), reverse=True)[:3]

        return {
            "risk_score": round(risk, 4),
            "decision": decision,
            "model_decision": model_decision,
            "thresholds": {"review": self.review_threshold, "block": self.block_threshold},
            "rules_fired": [{"id": r.id, "name": r.name, "action": r.action, "reason": r.reason} for r in hits],
            "top_reasons": [
                {"feature": name, "description": EXPLAIN[name](payment[name]),
                 "effect": "raises risk" if value > 0 else "lowers risk", "impact": round(float(value), 3)}
                for name, value in top
            ],
        }


@lru_cache
def get_scorer() -> RiskScorer:
    settings = get_settings()
    return RiskScorer(settings.artifacts_dir, settings.rules_path)
