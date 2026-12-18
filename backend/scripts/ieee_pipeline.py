"""Run the real-data pipeline.   python scripts/ieee_pipeline.py <step> [<step> ...]

Steps: check prepare eda experiments thresholds evaluate analysis all
"all" runs everything EXCEPT evaluate - the held-out test is a separate, deliberate, one-time step.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from payshield.ieee import analysis, data, experiments, final  # noqa: E402


def run(step: str) -> None:
    start = time.perf_counter()
    print(f"\n== {step} ==")
    if step == "check":
        r = data.check()
        for c in r["checks"]:
            print(f"  [{'ok' if c['passed'] else 'FAIL'}] {c['check']}: {c['detail']}")
        if not r["passed"]:
            sys.exit("Data check failed - fix the files before continuing")
    elif step == "prepare":
        print("  reading 590k rows (about 1 minute) ...")
        print("  ", data.prepare())
    elif step == "eda":
        e, s = data.eda(), data.split_report()
        print(f"  train: {e['rows']:,} rows, fraud rate {e['fraud_rate']:.2%}, {e['days']} days")
        for row in s["splits"]:
            print(f"  {row['split']:<11} {row['rows']:>7,} rows  fraud {row['fraud_rate']:.2%}  days {row['first_day']}-{row['last_day']}")
    elif step == "experiments":
        print("  training every experiment in config/training.yaml (several minutes) ...")
        log = experiments.run_experiments()
        print(f"\n  selected: {log.loc[log[log.converged].pr_auc.idxmax(), 'experiment_id']}")
    elif step == "thresholds":
        s = experiments.choose_thresholds()
        t, c, a = s["thresholds"], s["validation_cost"], s["validation_cost_approve_all"]
        print(f"  REVIEW >= {t['review']}  BLOCK >= {t['block']}  (chosen on validation)")
        print(f"  validation cost ₹{c['total_cost']:,.0f} vs ₹{a['total_cost']:,.0f} approving everything")
    elif step == "evaluate":
        r = final.evaluate()
        print(json.dumps({k: v for k, v in r.items() if k not in ("curve", "validation_same_thresholds", "cost_approve_all")}, indent=2))
    elif step == "analysis":
        for f in analysis.failure_analysis()["findings"]:
            print(f"  - {f['title']}: {f['evidence']}")
    else:
        sys.exit(f"Unknown step '{step}'")
    print(f"  ({time.perf_counter() - start:.0f}s)")


steps = sys.argv[1:] or ["all"]
if steps == ["all"]:
    steps = ["check", "prepare", "eda", "experiments", "thresholds", "analysis"]
for s in steps:
    run(s)
