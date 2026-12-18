"""Shared test setup.

Tests always use a throwaway SQLite file - never the real Postgres database.
This runs before any test module imports PayShield code.
"""
import json
import os
from pathlib import Path

import pytest

os.environ["DATABASE_URL"] = "sqlite:///./test.db"

RULES = Path(__file__).resolve().parents[1] / "rules" / "merchant_rules.yaml"


@pytest.fixture(scope="session")
def trained_scorer(tmp_path_factory):
    """A small model trained into a temp folder, so tests never touch real artifacts."""
    import pandas as pd

    from payshield.risk.cost import search_thresholds
    from payshield.risk.scorer import RiskScorer
    from payshield.risk.train import run_training

    out = tmp_path_factory.mktemp("artifacts")
    run_training(n=10_000, iterations=80, out_dir=out)
    val = pd.read_csv(out / "validation_scores.csv")
    best, _ = search_thresholds(val.is_fraud.values, val.amount.values, val.risk_score.values)
    meta = json.loads((out / "model_metadata.json").read_text())
    meta["thresholds"] = {"review": best["review_threshold"], "block": best["block_threshold"]}
    (out / "model_metadata.json").write_text(json.dumps(meta))
    return RiskScorer(out, RULES)


@pytest.fixture()
def client(trained_scorer):
    """API client with the test model plugged in and an empty database."""
    from fastapi.testclient import TestClient

    from payshield.core.database import Base, engine
    from payshield.main import app
    from payshield.risk.api import scorer_dependency

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[scorer_dependency] = lambda: trained_scorer
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
