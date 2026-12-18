"""Train the returns-abuse model.  Usage: python scripts/train_returns_model.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from payshield.returns.train import train_returns  # noqa: E402

print("Training returns-abuse models ... (about 20 seconds)")
m = train_returns()
print(f"\n{'VALIDATION':<22}{'PR-AUC':>8}{'ROC-AUC':>9}{'Prec@1%':>9}")
for name, r in m["validation"].items():
    print(f"{name:<22}{r['pr_auc']:>8}{r['roc_auc']:>9}{r['precision_top_1pct']:>9}")
print(f"\nAbuse rate (random model PR-AUC): {m['test']['fraud_rate']}")
t, c, a = m["thresholds"], m["test_cost"], m["test_cost_allow_all"]
print(f"Thresholds (chosen on validation): INSPECT >= {t['inspect']}, RESTRICT >= {t['restrict']}")
print(f"TEST: PR-AUC {m['test']['pr_auc']} | cost ₹{c['total_cost']:,.0f} vs ₹{a['total_cost']:,.0f} allowing every return "
      f"({1 - c['total_cost'] / a['total_cost']:.0%} lower) | abuse caught {c['abuse_caught_rate']:.0%} | "
      f"inspect {c['inspect_rate']:.1%} restrict {c['restrict_rate']:.1%}")
print("Saved artifacts/returns/model.cbm")
