"""Small fake files with the SAME columns as the real IEEE-CIS data, so tests never need Kaggle."""
import numpy as np
import pandas as pd


def write_fake_ieee(folder, n: int = 6000, seed: int = 3) -> None:
    rng = np.random.default_rng(seed)
    fraud = (rng.random(n) < 0.04).astype(int)
    product = np.where(fraud == 1, rng.choice(["C", "W", "H"], n, p=[.5, .3, .2]), rng.choice(["W", "C", "R", "H", "S"], n, p=[.7, .1, .08, .07, .05]))
    tx = pd.DataFrame({
        "TransactionID": np.arange(2_987_000, 2_987_000 + n), "isFraud": fraud,
        "TransactionDT": np.sort(rng.integers(86_400, 86_400 * 180, n)),
        "TransactionAmt": np.round(rng.lognormal(4 + 0.5 * fraud, 1.0), 2), "ProductCD": product,
        "card1": rng.integers(1000, 18000, n), "card2": rng.choice([np.nan, *range(100, 600)], n),
        "card4": rng.choice(["visa", "mastercard", "american express", "discover", None], n, p=[.6, .3, .05, .03, .02]),
        "card6": np.where(fraud == 1, rng.choice(["credit", "debit"], n, p=[.6, .4]), rng.choice(["credit", "debit"], n, p=[.25, .75])),
        "addr1": rng.choice([np.nan, *range(100, 500)], n), "dist1": rng.choice([np.nan, *range(0, 300)], n),
        "P_emaildomain": rng.choice(["gmail.com", "yahoo.com", "hotmail.com", "anonymous.com", "protonmail.com", None], n),
        "R_emaildomain": rng.choice(["gmail.com", "hotmail.com", None], n, p=[.2, .1, .7]),
        "M4": rng.choice(["M0", "M1", "M2", None], n), "M6": rng.choice(["T", "F", None], n),
    })
    for i in range(1, 15):
        tx[f"C{i}"] = rng.poisson(1 + 3 * fraud * (i <= 5), n).astype(float)
    for i in (1, 2, 3, 4, 10, 15):
        d = rng.integers(0, 400, n).astype(float) * np.where(fraud == 1, 0.2, 1)
        d[rng.random(n) < 0.3] = np.nan
        tx[f"D{i}"] = d
    tx["V1"] = rng.random(n)                                  # an unused column, like the real file's V1-V339
    has_id = rng.random(n) < np.where(fraud == 1, 0.6, 0.22)
    identity = pd.DataFrame({"TransactionID": tx.TransactionID[has_id],
                             "DeviceType": rng.choice(["desktop", "mobile"], has_id.sum()),
                             "DeviceInfo": rng.choice(["Windows", "iOS Device", "MacOS", "SM-G960U"], has_id.sum()),
                             "id_01": rng.random(has_id.sum())})
    folder.mkdir(parents=True, exist_ok=True)
    tx.to_csv(folder / "train_transaction.csv", index=False)
    identity.to_csv(folder / "train_identity.csv", index=False)
