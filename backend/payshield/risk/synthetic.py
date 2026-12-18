"""Synthetic payment generator for training the fraud model.

Every row is one payment attempt. A hidden label `is_fraud` says whether it was
fraud (about 3-4% of rows). Fraud comes in three realistic patterns, each with
its own fingerprint:

  1. card_testing      - stolen card numbers tried with many small payments
  2. account_takeover  - a real, OLD account hijacked: new device, foreign IP,
                         late night, large amount
  3. new_account_fraud - a freshly created fake account: risky email domain,
                         billing/shipping mismatch, high amount

Because the patterns point in opposite directions (small vs large amounts, old
vs new accounts), no single straight line separates fraud from normal payments.
Normal payments also sometimes look odd (travel, new phone, gifts), so the
classes overlap like real data.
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
FRAUD_PATTERNS = ["card_testing", "account_takeover", "new_account_fraud"]


def _normal(rng: np.random.Generator, n: int) -> dict:
    """Ordinary customers - with some innocent oddities mixed in."""
    traveling = rng.random(n) < 0.07      # abroad: foreign IP, maybe new device
    new_phone = rng.random(n) < 0.14      # just changed phone
    return {
        "amount": rng.lognormal(np.log(1800), 1.05, n),
        "hour": np.clip(rng.normal(14, 4.5, n), 0, 23),
        "account_age_days": rng.exponential(600, n),
        "txn_count_24h": rng.poisson(1.3, n),
        "distinct_cards_24h": 1 + rng.poisson(0.25, n),
        "failed_attempts_24h": rng.poisson(0.45, n),
        "prior_chargebacks": rng.binomial(3, 0.01, n),
        "is_new_device": (new_phone | (traveling & (rng.random(n) < 0.4))).astype(int),
        "ip_country_mismatch": (traveling | (rng.random(n) < 0.02)).astype(int),
        "billing_shipping_mismatch": (rng.random(n) < 0.12).astype(int),  # gifts
        "email_domain_risk": rng.choice(EMAIL_RISK_LEVELS, n, p=[0.74, 0.20, 0.06]),
        "payment_method": rng.choice(PAYMENT_METHODS, n, p=[0.25, 0.25, 0.35, 0.08, 0.07]),
    }


def _card_testing(rng: np.random.Generator, n: int) -> dict:
    return {
        "amount": rng.lognormal(np.log(450), 1.0, n),           # small test charges
        "hour": rng.integers(0, 24, n),
        "account_age_days": rng.exponential(300, n),
        "txn_count_24h": 1 + rng.poisson(1.8, n),              # bursts
        "distinct_cards_24h": 1 + rng.poisson(0.9, n),         # several cards
        "failed_attempts_24h": rng.poisson(1.2, n),            # more declines
        "prior_chargebacks": rng.binomial(3, 0.03, n),
        "is_new_device": (rng.random(n) < 0.35).astype(int),
        "ip_country_mismatch": (rng.random(n) < 0.15).astype(int),
        "billing_shipping_mismatch": (rng.random(n) < 0.15).astype(int),
        "email_domain_risk": rng.choice(EMAIL_RISK_LEVELS, n, p=[0.55, 0.30, 0.15]),
        "payment_method": rng.choice(PAYMENT_METHODS, n, p=[0.55, 0.30, 0.05, 0.05, 0.05]),
    }


def _account_takeover(rng: np.random.Generator, n: int) -> dict:
    night = rng.random(n) < 0.35
    return {
        "amount": rng.lognormal(np.log(5000), 1.0, n),          # cash out fast
        "hour": np.where(night, rng.integers(0, 6, n), rng.integers(6, 24, n)),
        "account_age_days": 200 + rng.exponential(900, n),     # OLD, trusted account
        "txn_count_24h": rng.poisson(1.6, n),
        "distinct_cards_24h": 1 + rng.poisson(0.2, n),
        "failed_attempts_24h": rng.poisson(0.8, n),
        "prior_chargebacks": rng.binomial(3, 0.01, n),
        "is_new_device": (rng.random(n) < 0.55).astype(int),
        "ip_country_mismatch": (rng.random(n) < 0.25).astype(int),
        "billing_shipping_mismatch": (rng.random(n) < 0.30).astype(int),
        "email_domain_risk": rng.choice(EMAIL_RISK_LEVELS, n, p=[0.75, 0.20, 0.05]),
        "payment_method": rng.choice(PAYMENT_METHODS, n, p=[0.30, 0.15, 0.30, 0.10, 0.15]),
    }


def _new_account_fraud(rng: np.random.Generator, n: int) -> dict:
    return {
        "amount": rng.lognormal(np.log(3500), 1.0, n),
        "hour": np.clip(rng.normal(15, 6, n), 0, 23),
        "account_age_days": rng.exponential(25, n),             # days old
        "txn_count_24h": rng.poisson(2.0, n),
        "distinct_cards_24h": 1 + rng.poisson(0.5, n),
        "failed_attempts_24h": rng.poisson(0.6, n),
        "prior_chargebacks": np.zeros(n, dtype=int),
        "is_new_device": (rng.random(n) < 0.50).astype(int),
        "ip_country_mismatch": (rng.random(n) < 0.15).astype(int),
        "billing_shipping_mismatch": (rng.random(n) < 0.35).astype(int),
        "email_domain_risk": rng.choice(EMAIL_RISK_LEVELS, n, p=[0.45, 0.32, 0.23]),
        "payment_method": rng.choice(PAYMENT_METHODS, n, p=[0.35, 0.15, 0.25, 0.05, 0.20]),
    }


_GENERATORS = {"normal": _normal, "card_testing": _card_testing,
               "account_takeover": _account_takeover, "new_account_fraud": _new_account_fraud}


def generate_payments(n: int = 60_000, seed: int = 7, start: datetime | None = None) -> pd.DataFrame:
    """Return `n` synthetic payments, oldest first."""
    rng = np.random.default_rng(seed)
    start = start or datetime(2026, 1, 1)

    # Fraud rate slowly rises over time (3% -> 4%): a realistic "drift"
    progress = np.linspace(0, 1, n)
    is_fraud = rng.random(n) < (0.03 + 0.01 * progress)
    pattern = np.where(is_fraud, rng.choice(FRAUD_PATTERNS, n, p=[0.35, 0.35, 0.30]), "normal")

    columns = {name: np.empty(n, dtype=object) for name in FEATURES}
    for kind, make in _GENERATORS.items():
        mask = pattern == kind
        if mask.any():
            for name, values in make(rng, int(mask.sum())).items():
                columns[name][mask] = values

    minutes = np.sort(rng.integers(0, 60 * 24 * 300, n))  # spread over ~300 days
    df = pd.DataFrame({
        "payment_id": [f"pay_{seed}_{i:06d}" for i in range(n)],
        "created_at": [start + timedelta(minutes=int(m)) for m in minutes],
        "customer_id": [f"cust_{c:05d}" for c in rng.integers(0, 15_000, n)],
        **columns,
        "fraud_pattern": pattern,   # for analysis only - never a model feature
        "is_fraud": is_fraud.astype(int),
    })
    df["amount"] = np.round(np.clip(df["amount"].astype(float), 49, 250_000), 2)
    for name in NUMERIC_FEATURES:
        if name != "amount":
            df[name] = np.round(df[name].astype(float)).astype(int)
    return df


def split_by_time(df: pd.DataFrame, train: float = 0.70, validation: float = 0.15):
    """Oldest 70% -> train, next 15% -> validation, newest 15% -> test.

    Splitting by time (not randomly) stops 'future' payments leaking into
    training, so test scores reflect how the model would do in production.
    """
    df = df.sort_values("created_at").reset_index(drop=True)
    cut1, cut2 = int(len(df) * train), int(len(df) * (train + validation))
    return df.iloc[:cut1], df.iloc[cut1:cut2], df.iloc[cut2:]
