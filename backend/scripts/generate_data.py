"""Create the synthetic payments file and print a quick summary.

Run:  docker compose exec api python scripts/generate_data.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from payshield.risk.synthetic import generate_payments, split_by_time  # noqa: E402

out = Path("data/payments.csv")
out.parent.mkdir(exist_ok=True)

df = generate_payments()
df.to_csv(out, index=False)
train, val, test = split_by_time(df)

print(f"Saved {len(df):,} payments to {out}")
print(f"Overall fraud rate: {df.is_fraud.mean():.2%}")
for name, part in [("train", train), ("validation", val), ("test", test)]:
    print(f"  {name:<10} {len(part):>6,} rows | fraud {part.is_fraud.mean():.2%} | "
          f"{part.created_at.min():%d %b} -> {part.created_at.max():%d %b}")
print("\nAverage values, normal vs fraud:")
print(df.groupby("is_fraud")[["amount", "account_age_days", "txn_count_24h",
                              "distinct_cards_24h", "is_new_device", "ip_country_mismatch"]]
      .mean().round(2).rename(index={0: "normal", 1: "fraud"}).to_string())
print("\nFirst 5 rows:")
print(df.head().to_string())
