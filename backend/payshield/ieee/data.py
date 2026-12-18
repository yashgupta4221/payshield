"""Load, check, describe and split the raw IEEE-CIS files."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from payshield.core.config_files import load
from payshield.ieee.paths import PATHS, IEEEPaths

TRANSACTION_FILE = "train_transaction.csv"   # the only file with fraud labels (isFraud)
IDENTITY_FILE = "train_identity.csv"         # device / browser info for ~24% of transactions
ID, TIME, LABEL, AMOUNT = "TransactionID", "TransactionDT", "isFraud", "TransactionAmt"
IDENTITY_COLUMNS = ["DeviceType", "DeviceInfo"]
DAY = 86_400                                  # TransactionDT is seconds from an unknown start date


def settings() -> dict:
    return load("training")["ieee"]


def needed_transaction_columns() -> list[str]:
    """Only the columns some feature set uses (keeps memory low: 25 of 394 columns)."""
    cols = {ID, TIME, LABEL, AMOUNT}
    for fs in load("feature_sets")["ieee"].values():
        cols |= set(fs["numeric"]) | set(fs.get("categorical", []))
    return sorted(cols - set(IDENTITY_COLUMNS) - {"identity_available"})


def _write(path, payload: dict) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str))
    return payload


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- 1. data check
def check(paths: IEEEPaths = PATHS) -> dict:
    """Is the raw data complete and sane? Every check is listed with pass/fail."""
    checks = []

    def add(name: str, ok: bool, detail: str):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    tx_path, id_path = paths.raw / TRANSACTION_FILE, paths.raw / IDENTITY_FILE
    add("transaction file present", tx_path.is_file(), str(tx_path))
    add("identity file present", id_path.is_file(), str(id_path))
    if not tx_path.is_file():
        return _write(paths.report("data_check"), {"created_at": _stamp(), "passed": False, "checks": checks})

    header = pd.read_csv(tx_path, nrows=0).columns
    missing = [c for c in needed_transaction_columns() if c not in header]
    add("required columns present", not missing, "missing: " + ", ".join(missing) if missing else f"{len(header)} columns in file")
    if missing:
        return _write(paths.report("data_check"), {"created_at": _stamp(), "passed": False, "checks": checks})

    tx = pd.read_csv(tx_path, usecols=[ID, TIME, LABEL, AMOUNT])
    add("row count", len(tx) > 1000, f"{len(tx):,} transactions")
    add("TransactionID is unique", tx[ID].is_unique, f"{tx[ID].duplicated().sum():,} duplicates")
    add("isFraud is only 0 or 1", tx[LABEL].isin([0, 1]).all(), f"values: {sorted(tx[LABEL].unique().tolist())}")
    rate = float(tx[LABEL].mean())
    add("fraud rate is plausible (0.5% - 20%)", 0.005 <= rate <= 0.20, f"{rate:.2%}")
    add("no missing time or amount", tx[[TIME, AMOUNT]].notna().all().all(),
        f"{int(tx[[TIME, AMOUNT]].isna().sum().sum())} missing values")
    add("amounts are positive", (tx[AMOUNT] > 0).all(), f"min {tx[AMOUNT].min():.2f}, max {tx[AMOUNT].max():,.2f}")
    span = (tx[TIME].max() - tx[TIME].min()) / DAY
    add("time span is long enough to split by time", span > 30, f"{span:.0f} days")
    if id_path.is_file():
        ids = pd.read_csv(id_path, usecols=[ID])
        unknown = ~ids[ID].isin(tx[ID])
        add("every identity row matches a transaction", not unknown.any(), f"{unknown.sum():,} unmatched")
        add("identity coverage", True, f"{tx[ID].isin(ids[ID]).mean():.1%} of transactions have identity data")
    return _write(paths.report("data_check"), {
        "created_at": _stamp(), "passed": all(c["passed"] for c in checks),
        "rows": len(tx), "fraud_rate": round(rate, 4), "checks": checks})


# ---------------------------------------------------------------- 2. prepare + split
def prepare(paths: IEEEPaths = PATHS) -> dict:
    """Raw CSVs -> one table sorted by time -> train / validation / test parquet files."""
    paths.ensure()
    cfg = settings()
    tx = pd.read_csv(paths.raw / TRANSACTION_FILE, usecols=needed_transaction_columns())
    identity = pd.read_csv(paths.raw / IDENTITY_FILE, usecols=[ID, *IDENTITY_COLUMNS])
    df = tx.merge(identity, on=ID, how="left")
    df["identity_available"] = df[ID].isin(identity[ID]).astype(int)
    df["amount_inr"] = (df[AMOUNT] * cfg["data"]["amount_to_inr"]).round(2)   # costs are in INR
    df = df.sort_values([TIME, ID]).reset_index(drop=True)

    n = len(df)
    a = int(n * cfg["split"]["train"])
    b = int(n * (cfg["split"]["train"] + cfg["split"]["validation"]))
    parts = {"train": df.iloc[:a], "validation": df.iloc[a:b], "test": df.iloc[b:]}
    for name, part in parts.items():
        part.to_parquet(paths.split(name), index=False)
    return {"rows": n, **{k: len(v) for k, v in parts.items()}}


def read_split(name: str, paths: IEEEPaths = PATHS) -> pd.DataFrame:
    if name == "test":
        raise PermissionError("The held-out test split is only opened by payshield.ieee.final.evaluate()")
    return pd.read_parquet(paths.split(name))


# ---------------------------------------------------------------- 3. split report
def split_report(paths: IEEEPaths = PATHS) -> dict:
    """How the 70/15/15 time split looks. Only counts are read from TEST, never features."""
    rows = []
    for name in ("train", "validation", "test"):
        df = pd.read_parquet(paths.split(name), columns=[TIME, LABEL, AMOUNT])
        rows.append({
            "split": name, "rows": len(df), "fraud": int(df[LABEL].sum()),
            "fraud_rate": round(float(df[LABEL].mean()), 4),
            "first_day": int(df[TIME].min() // DAY), "last_day": int(df[TIME].max() // DAY),
            "median_amount": round(float(df[AMOUNT].median()), 2),
        })
    for earlier, later in zip(rows, rows[1:]):
        assert earlier["last_day"] <= later["first_day"], "splits overlap in time"
    return _write(paths.report("temporal_split"), {
        "created_at": _stamp(), "rule": "sorted by TransactionDT: oldest 70% train, next 15% validation, newest 15% test",
        "why": "random splits leak future fraud patterns into training; a time split mimics deploying on next month's payments",
        "splits": rows})


# ---------------------------------------------------------------- 4. EDA
def eda(paths: IEEEPaths = PATHS) -> dict:
    """What the TRAIN data looks like (validation and test are not looked at here)."""
    df = read_split("train", paths)
    fraud = df[df[LABEL] == 1]
    legit = df[df[LABEL] == 0]
    week = (df[TIME] // (7 * DAY)).astype(int)
    by_week = df.groupby(week)[LABEL].agg(["size", "mean"]).reset_index()

    def by_category(col: str, top: int = 8) -> list[dict]:
        g = df.groupby(df[col].fillna("missing"))[LABEL].agg(["size", "mean"]).sort_values("size", ascending=False).head(top)
        return [{"value": str(k), "rows": int(r["size"]), "fraud_rate": round(float(r["mean"]), 4)} for k, r in g.iterrows()]

    feature_cols = [c for c in df.columns if c not in {ID, TIME, LABEL, "amount_inr"}]
    missing = df[feature_cols].isna().mean().sort_values(ascending=False)
    return _write(paths.report("eda"), {
        "created_at": _stamp(), "split": "train",
        "rows": len(df), "fraud": int(len(fraud)), "fraud_rate": round(float(df[LABEL].mean()), 4),
        "days": int((df[TIME].max() - df[TIME].min()) // DAY),
        "amount": {
            "fraud": {q: round(float(fraud[AMOUNT].quantile(p)), 2) for q, p in (("p25", .25), ("median", .5), ("p75", .75), ("p99", .99))},
            "legit": {q: round(float(legit[AMOUNT].quantile(p)), 2) for q, p in (("p25", .25), ("median", .5), ("p75", .75), ("p99", .99))},
        },
        "fraud_rate_by_week": [{"week": int(r[TIME]), "rows": int(r["size"]), "fraud_rate": round(float(r["mean"]), 4)}
                               for _, r in by_week.iterrows()],
        "by_category": {c: by_category(c) for c in ("ProductCD", "card4", "card6", "P_emaildomain", "DeviceType") if c in df},
        "missing_share": [{"column": c, "missing": round(float(v), 4)} for c, v in missing.items()],
        "identity_available_rate": round(float(df["identity_available"].mean()), 4),
        "notes": [
            "Fraud is rare, so accuracy is useless (predicting 'never fraud' is ~96.5% accurate). Use PR-AUC.",
            "Columns like C1-C14 and D1-D15 are masked by Vesta: we use them but never invent business meanings.",
        ],
    })
