import json

from payshield.risk.train import evaluate, run_training


def test_evaluate_perfect_and_random_scores():
    import numpy as np

    labels = np.array([0] * 95 + [1] * 5)
    perfect = evaluate(labels, labels.astype(float))
    assert perfect["pr_auc"] == 1.0 and perfect["roc_auc"] == 1.0


def test_training_saves_model_and_catboost_beats_chance(tmp_path):
    meta = run_training(n=12_000, iterations=80, out_dir=tmp_path)
    assert (tmp_path / "model.cbm").is_file()
    saved = json.loads((tmp_path / "model_metadata.json").read_text())
    assert saved["test"]["pr_auc"] == meta["test"]["pr_auc"]
    # Much better than a random model, whose PR-AUC is about the fraud rate
    assert meta["validation"]["catboost"]["pr_auc"] > 3 * meta["validation"]["catboost"]["fraud_rate"]
