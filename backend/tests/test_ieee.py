"""The real-data pipeline, end to end, on a small fake file with the IEEE-CIS columns."""
import json

import pytest

from payshield.ieee import analysis, data, experiments, final
from payshield.ieee.paths import IEEEPaths
from tests.ieee_fake import write_fake_ieee


@pytest.fixture(scope="module")
def paths(tmp_path_factory, monkeypatch_module):
    p = IEEEPaths(tmp_path_factory.mktemp("ieee"))
    write_fake_ieee(p.raw)
    small = [  # a few quick experiments instead of the full list
        {"id": "lr-core-balanced", "model": "logistic_regression", "feature_set": "core", "class_weight": "balanced", "max_iter": 1000},
        {"id": "lr-counts-1it", "model": "logistic_regression", "feature_set": "core_counts", "class_weight": "balanced", "max_iter": 1},
        {"id": "cb-counts", "model": "catboost", "feature_set": "core_counts", "iterations": 60},
        {"id": "cb-counts-sqrt", "model": "catboost", "feature_set": "core_counts", "class_weight": "SqrtBalanced", "iterations": 60},
    ]
    original = data.settings()
    monkeypatch_module.setattr("payshield.ieee.data.settings", lambda: {**original, "experiments": small})
    monkeypatch_module.setattr("payshield.ieee.experiments.settings", lambda: {**original, "experiments": small})
    monkeypatch_module.setattr("payshield.ieee.analysis.PATHS", p)
    return p


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def test_full_pipeline(paths):
    assert data.check(paths)["passed"]
    sizes = data.prepare(paths)
    assert sizes["train"] + sizes["validation"] + sizes["test"] == sizes["rows"] == 6000

    split = data.split_report(paths)["splits"]
    assert split[0]["last_day"] <= split[1]["first_day"] <= split[2]["first_day"]      # no time overlap
    assert data.eda(paths)["rows"] == sizes["train"]
    with pytest.raises(PermissionError):
        data.read_split("test", paths)                                                  # test is sealed

    log = experiments.run_experiments(paths)
    assert len(log) == 4 and not log.set_index("experiment_id").loc["lr-counts-1it", "converged"]
    selected = experiments.choose_thresholds(paths)
    assert selected["experiment_id"] != "lr-counts-1it"                                 # unconverged never wins
    assert selected["thresholds"]["review"] < selected["thresholds"]["block"]

    result = final.evaluate(paths)
    assert result["transactions"] == sizes["test"] and 0 <= result["pr_auc"] <= 1
    record = json.loads(paths.report("held_out_test_access").read_text())
    assert record["status"] == "complete" and record["model_sha256"] == selected["model_sha256"]
    with pytest.raises(final.HeldOutAlreadyUsed):
        final.evaluate(paths)                                                           # only once

    findings = analysis.failure_analysis(paths)["findings"]
    assert any("did not converge" in f["title"] for f in findings)


def test_api(paths, client):
    status = client.get("/api/ieee/status").json()
    assert all(s["done"] for s in status["steps"][1:])
    tx = client.get("/api/ieee/transactions", params={"errors_only": True, "limit": 5}).json()
    assert tx["summary"]["errors"] == tx["summary"]["missed_fraud"] + tx["summary"]["good_blocked"]
    assert all(r["error"] for r in tx["rows"])
    assert client.get("/api/ieee/reports/final").json()["split"].startswith("test")
    assert client.get("/api/ieee/reports/nope").status_code == 404
