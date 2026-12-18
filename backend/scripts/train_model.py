"""Train the fraud model and print the comparison.

Run:  docker compose exec api python scripts/train_model.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from payshield.risk.train import run_training  # noqa: E402

print("Training Logistic Regression and CatBoost ... (about 30 seconds)")
meta = run_training()

print(f"\n{'VALIDATION':<22}{'PR-AUC':>8}{'ROC-AUC':>9}{'Prec@1%':>9}{'Recall@1%':>11}")
for name, m in meta["validation"].items():
    print(f"{name:<22}{m['pr_auc']:>8}{m['roc_auc']:>9}{m['precision_top_1pct']:>9}{m['recall_top_1pct']:>11}")
print(f"\nFraud rate (random model PR-AUC): {meta['validation']['catboost']['fraud_rate']}")
print(f"Validation winner: {meta['validation_winner']}")
t = meta["test"]
print(f"\nTEST (newest payments, used once): PR-AUC {t['pr_auc']} | ROC-AUC {t['roc_auc']} | "
      f"top-1% precision {t['precision_top_1pct']} | top-1% recall {t['recall_top_1pct']}")
print("\nSaved artifacts/model.cbm and artifacts/model_metadata.json")
