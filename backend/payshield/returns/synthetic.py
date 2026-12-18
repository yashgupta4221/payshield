"""Synthetic e-commerce orders with a hidden label: will this order end in an ABUSIVE return?

Return abuse is different from payment fraud: the payment is real, but the
customer games the returns policy. Four realistic patterns (about 6% of orders):

  1. serial_returner - returns most of what they buy (high past return rate)
  2. bracketing      - orders the same item in several sizes, keeps one
  3. wardrobing      - buys expensive fashion during a sale, wears it once, returns it
  4. cod_refusal     - cash-on-delivery order refused at the door (courier cost wasted)

Normal customers also return things sometimes, so the classes overlap.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

NUMERIC_FEATURES = [
    "order_value",            # INR
    "items_in_order",
    "same_item_sizes",        # how many sizes of the same product are in the order
    "past_orders_90d",
    "past_return_rate_90d",   # share of the customer's last-90-day orders that were returned
    "account_age_days",
    "discount_pct",
    "is_sale_event",          # 1 = bought during a big sale
]
CATEGORICAL_FEATURES = ["category", "payment_type", "pincode_risk"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

CATEGORIES = ["fashion", "electronics", "home", "beauty", "books"]
PAYMENT_TYPES = ["prepaid", "cod"]
PINCODE_RISK = ["low", "medium", "high"]
PATTERNS = ["serial_returner", "bracketing", "wardrobing", "cod_refusal"]


def _normal(rng, n):
    return {
        "order_value": rng.lognormal(np.log(1500), 0.9, n),
        "items_in_order": 1 + rng.poisson(0.6, n),
        "same_item_sizes": 1 + (rng.random(n) < 0.12).astype(int),
        "past_orders_90d": rng.poisson(3, n),
        "past_return_rate_90d": np.clip(rng.beta(1.5, 6, n), 0, 1),
        "account_age_days": rng.exponential(500, n),
        "discount_pct": np.clip(rng.normal(15, 12, n), 0, 80),
        "is_sale_event": (rng.random(n) < 0.28).astype(int),
        "category": rng.choice(CATEGORIES, n, p=[0.35, 0.15, 0.2, 0.15, 0.15]),
        "payment_type": rng.choice(PAYMENT_TYPES, n, p=[0.65, 0.35]),
        "pincode_risk": rng.choice(PINCODE_RISK, n, p=[0.6, 0.3, 0.1]),
    }


def _serial_returner(rng, n):
    d = _normal(rng, n)
    d["past_orders_90d"] = 2 + rng.poisson(4, n)
    d["past_return_rate_90d"] = np.clip(rng.beta(2.6, 4, n), 0, 1)
    return d


def _bracketing(rng, n):
    d = _normal(rng, n)
    d["category"] = np.full(n, "fashion", dtype=object)
    d["same_item_sizes"] = 1 + (rng.random(n) < 0.75).astype(int) + rng.poisson(0.3, n)
    d["items_in_order"] = d["same_item_sizes"] + rng.poisson(0.5, n)
    d["past_return_rate_90d"] = np.clip(rng.beta(2, 5, n), 0, 1)
    return d


def _wardrobing(rng, n):
    d = _normal(rng, n)
    d["category"] = rng.choice(["fashion", "electronics"], n, p=[0.8, 0.2])
    d["order_value"] = rng.lognormal(np.log(3800), 0.85, n)
    d["is_sale_event"] = (rng.random(n) < 0.55).astype(int)
    d["discount_pct"] = np.clip(rng.normal(26, 13, n), 0, 80)
    d["past_return_rate_90d"] = np.clip(rng.beta(2, 5, n), 0, 1)
    return d


def _cod_refusal(rng, n):
    d = _normal(rng, n)
    d["payment_type"] = np.full(n, "cod", dtype=object)
    d["pincode_risk"] = rng.choice(PINCODE_RISK, n, p=[0.35, 0.35, 0.30])
    d["account_age_days"] = rng.exponential(180, n)
    d["past_orders_90d"] = rng.poisson(1.8, n)
    return d


_MAKERS = {"normal": _normal, "serial_returner": _serial_returner, "bracketing": _bracketing,
           "wardrobing": _wardrobing, "cod_refusal": _cod_refusal}


def generate_orders(n: int = 40_000, seed: int = 11, start: datetime | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    start = start or datetime(2026, 1, 1)
    abusive = rng.random(n) < 0.06
    pattern = np.where(abusive, rng.choice(PATTERNS, n, p=[0.3, 0.3, 0.25, 0.15]), "normal")
    cols = {f: np.empty(n, dtype=object) for f in FEATURES}
    for kind, make in _MAKERS.items():
        mask = pattern == kind
        if mask.any():
            for f, v in make(rng, int(mask.sum())).items():
                cols[f][mask] = v
    df = pd.DataFrame({
        "order_id": [f"ord_{seed}_{i:06d}" for i in range(n)],
        "created_at": [start + timedelta(minutes=int(m)) for m in np.sort(rng.integers(0, 60 * 24 * 300, n))],
        **cols,
        "abuse_pattern": pattern,
        "is_abusive_return": abusive.astype(int),
    })
    df["order_value"] = np.round(np.clip(df["order_value"].astype(float), 99, 200_000), 2)
    df["past_return_rate_90d"] = np.round(df["past_return_rate_90d"].astype(float), 3)
    df["discount_pct"] = np.round(df["discount_pct"].astype(float), 1)
    for f in ("items_in_order", "same_item_sizes", "past_orders_90d", "account_age_days", "is_sale_event"):
        df[f] = np.round(df[f].astype(float)).astype(int)
    return df
