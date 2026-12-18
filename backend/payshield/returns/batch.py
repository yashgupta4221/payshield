"""Score many orders at once from a CSV (nothing is saved)."""
from __future__ import annotations

import io

import numpy as np
import pandas as pd
from catboost import Pool

from payshield.returns.scorer import ReturnsScorer

MAX_ROWS = 2_000
LABEL = "is_abusive_return"


def score_batch(scorer: ReturnsScorer, csv_text: str) -> dict:
    try:
        df = pd.read_csv(io.StringIO(csv_text))
    except Exception as exc:
        raise ValueError(f"Could not read CSV: {exc}") from exc
    if len(df) == 0 or len(df) > MAX_ROWS:
        raise ValueError(f"CSV must have between 1 and {MAX_ROWS:,} rows (it has {len(df):,})")
    missing = [c for c in scorer.features if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(missing)}")
    if df[scorer.features].isna().any().any():
        raise ValueError("Some values are empty")
    for c in scorer.categorical:
        df[c] = df[c].astype(str)
    risk = scorer.model.predict_proba(Pool(df[scorer.features], cat_features=scorer.categorical))[:, 1]
    action = np.where(risk >= scorer.restrict_t, "RESTRICT", np.where(risk >= scorer.inspect_t, "INSPECT", "ALLOW"))
    ids = df["order_id"].astype(str) if "order_id" in df.columns else pd.Series([f"row {i + 1}" for i in range(len(df))])
    rows = []
    for i in range(len(df)):
        row = {"row": i + 1, "order_id": ids.iloc[i], "order_value": float(df.order_value.iloc[i]),
               "category": df.category.iloc[i], "return_risk": round(float(risk[i]), 4), "action": str(action[i])}
        if LABEL in df.columns:
            row["is_abusive_return"] = int(df[LABEL].iloc[i])
        rows.append(row)
    result = {"rows": rows, "counts": {a: int((action == a).sum()) for a in ("ALLOW", "INSPECT", "RESTRICT")},
              "value_flagged": round(float(df.order_value[action != "ALLOW"].sum()), 2)}
    if LABEL in df.columns:
        labels, flagged = df[LABEL].values, action != "ALLOW"
        result["check"] = {"abuse_in_file": int(labels.sum()), "abuse_caught": int((flagged & (labels == 1)).sum()),
                           "false_alarms": int((flagged & (labels == 0)).sum())}
    return result


def sample_csv(n: int = 300) -> str:
    """Fresh synthetic orders (different seed from training) with the true label included."""
    from payshield.returns.synthetic import FEATURES, generate_orders
    df = generate_orders(n=n, seed=2027)
    return df[["order_id", *FEATURES, LABEL]].to_csv(index=False)
