"""Choose Approve/Review/Block thresholds by lowest rupee cost.

Thresholds are picked on VALIDATION scores, then checked ONCE on TEST.
Run:  docker compose exec api python scripts/choose_thresholds.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from payshield.core.config_files import load  # noqa: E402
from payshield.risk.cost import (  # noqa: E402
    CostAssumptions, baseline_policies, cost_breakdown, decide, search_thresholds,
)

ARTIFACTS = Path("artifacts")
assumptions = CostAssumptions()
val = pd.read_csv(ARTIFACTS / "validation_scores.csv")
test = pd.read_csv(ARTIFACTS / "test_scores.csv")


def cols(df):
    return df.is_fraud.values, df.amount.values, df.risk_score.values


best, grid = search_thresholds(*cols(val), assumptions)
review_t, block_t = best["review_threshold"], best["block_threshold"]
test_result = cost_breakdown(test.is_fraud.values, test.amount.values,
                             decide(test.risk_score.values, review_t, block_t), assumptions)
baselines = baseline_policies(*cols(test), assumptions)


def show(name, r):
    print(f"{name:<28} total ₹{r['total_cost']:>11,.0f} | fraud loss ₹{r['fraud_loss']:>10,.0f} | "
          f"false declines ₹{r['false_decline_cost']:>8,.0f} | reviews ₹{r['review_cost']:>7,.0f} | "
          f"review {r['review_rate']:.1%} block {r['block_rate']:.1%} | fraud caught {r['fraud_caught_rate']:.0%}")


print(f"Searched {len(grid)} threshold pairs on VALIDATION (review capacity from config/training.yaml)")
print(f"Chosen: REVIEW if score >= {review_t}, BLOCK if score >= {block_t}\n")
print("TEST split (newest payments), rupee cost of each policy:")
show("approve everything", baselines["approve_everything"])
show("block if score > 0.5", baselines["block_if_score_over_0.5"])
show("PayShield cost-optimal", test_result)
saved = baselines["approve_everything"]["total_cost"] - test_result["total_cost"]
print(f"\nSaving vs approving everything: ₹{saved:,.0f} "
      f"({saved / baselines['approve_everything']['total_cost']:.0%} lower cost)")

thresholds = {
    "review": review_t, "block": block_t, "selected_on": "validation",
    "max_review_rate": load("training")["fraud_model"]["thresholds"]["max_review_rate"], "assumptions": assumptions.to_dict(),
    "test_result": test_result, "test_baselines": baselines,
}
(ARTIFACTS / "thresholds.json").write_text(json.dumps(thresholds, indent=2))
meta_path = ARTIFACTS / "model_metadata.json"
meta = json.loads(meta_path.read_text())
meta["thresholds"] = {"review": review_t, "block": block_t}
meta_path.write_text(json.dumps(meta, indent=2))
print("Saved artifacts/thresholds.json")
