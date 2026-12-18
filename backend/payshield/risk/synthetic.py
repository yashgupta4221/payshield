"""Synthetic payment generator for training the fraud model.

Every row is one payment attempt. A hidden label `is_fraud` says whether it was
fraud (about 3-4% of rows). Fraud and normal payments come from OVERLAPPING
distributions: no single feature gives the answer away, the model has to
combine many weak signals - just like real payment data.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

NUMERIC_FEATURES = [
    "amount",                     # payment amount in INR
    "hour",                       # hour of day (0-23)
    "account_age_days",           # how old the customer account is
    "txn_count_24h",              # payments by this customer in the last 24h
    "distinct_cards_24h",         # different cards tried in the last 24h
    "failed_attempts_24h",        # failed payments in the last 24h
    "prior_chargebacks",          # past chargebacks on this customer
    "is_new_device",              # 1 = first time we see this device
    "ip_country_mismatch",        # 1 = IP country differs from card country
    "billing_shipping_mismatch",  # 1 = billing and shipping addresses differ
]
CATEGORICAL_FEATURES = ["email_domain_risk", "payment_method"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

PAYMENT_METHODS = ["credit_card", "debit_card", "upi", "net_banking", "wallet"]
EMAIL_RISK_LEVELS = ["low", "medium", "high"]


def generate_payments(n: int = 60_000, seed: int = 7, start: datetime | None = None) -> pd.DataFrame:
    """Return `n` synthetic payments, oldest first."""
    rng = np.random.default_rng(seed)
    start = start or datetime(2026, 1, 1)

    # Fraud rate slowly rises over time (3% -> 4%): a realistic "drift"
    progress = np.linspace(0, 1, n)
    fraud = rng.random(n) < (0.03 + 0.01 * progress)

    def flag(p_normal: float, p_fraud: float) -> np.ndarray:
        """A 0/1 feature that is more likely to be 1 for fraud."""
        return (rng.random(n) < np.where(fraud, p_fraud, p_normal)).astype(int)

    def by_label(fraud_values: np.ndarray, normal_values: np.ndarray) -> np.ndarray:
        return np.where(fraud, fraud_values, normal_values)

    amount = by_label(rng.lognormal(np.log(2900), 1.0, n), rng.lognormal(np.log(1800), 0.95, n))
    is_night = rng.random(n) < by_label(np.full(n, 0.20), np.full(n, 0.08))
    hour = np.where(is_night, rng.integers(0, 6, n), np.clip(rng.normal(14, 4.5, n), 6, 23))

    minutes = np.sort(rng.integers(0, 60 * 24 * 300, n))  # spread over ~300 days
    payments = pd.DataFrame({
        "payment_id": [f"pay_{seed}_{i:06d}" for i in range(n)],
        "created_at": [start + timedelta(minutes=int(m)) for m in minutes],
        "customer_id": [f"cust_{c:05d}" for c in rng.integers(0, 15_000, n)],
        "amount": np.round(np.clip(amount, 49, 250_000), 2),
        "hour": hour.astype(int),
        "account_age_days": np.round(by_label(rng.exponential(220, n), rng.exponential(600, n))).astype(int),
        "txn_count_24h": by_label(rng.poisson(2.0, n), rng.poisson(1.3, n)),
        "distinct_cards_24h": 1 + by_label(rng.poisson(0.55, n), rng.poisson(0.2, n)),
        "failed_attempts_24h": by_label(rng.poisson(0.6, n), rng.poisson(0.25, n)),
        "prior_chargebacks": by_label(rng.binomial(3, 0.035, n), rng.binomial(3, 0.01, n)),
        "is_new_device": flag(0.15, 0.38),
        "ip_country_mismatch": flag(0.05, 0.16),
        "billing_shipping_mismatch": flag(0.12, 0.26),
        "email_domain_risk": by_label(
            rng.choice(EMAIL_RISK_LEVELS, n, p=[0.56, 0.28, 0.16]),
            rng.choice(EMAIL_RISK_LEVELS, n, p=[0.74, 0.20, 0.06])),
        "payment_method": by_label(
            rng.choice(PAYMENT_METHODS, n, p=[0.36, 0.20, 0.26, 0.06, 0.12]),
            rng.choice(PAYMENT_METHODS, n, p=[0.25, 0.25, 0.35, 0.08, 0.07])),
        "is_fraud": fraud.astype(int),
    })
    return payments


def split_by_time(df: pd.DataFrame, train: float = 0.70, validation: float = 0.15):
    """Oldest 70% -> train, next 15% -> validation, newest 15% -> test.

    Splitting by time (not randomly) stops 'future' payments leaking into
    training, so test scores reflect how the model would do in production.
    """
    df = df.sort_values("created_at").reset_index(drop=True)
    cut1, cut2 = int(len(df) * train), int(len(df) * (train + validation))
    return df.iloc[:cut1], df.iloc[cut1:cut2], df.iloc[cut2:]
