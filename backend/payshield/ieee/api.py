"""HTTP endpoints for the real-data track (read-only: the pipeline itself runs from `make`)."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from payshield.ieee import analysis

router = APIRouter(prefix="/api/ieee", tags=["real data (IEEE-CIS)"])
REPORTS = {"data-check": "data_check", "eda": "eda", "split": "temporal_split", "experiments": "experiments",
           "selected": "selected_model", "final": "final_test_metrics", "failure-analysis": "failure_analysis",
           "held-out-record": "held_out_test_access"}


@router.get("/status")
def status():
    """Which pipeline steps have run, and the held-out test record."""
    return analysis.status()


@router.get("/transactions")
def transactions(decision: Literal["APPROVE", "REVIEW", "BLOCK"] | None = None, errors_only: bool = False,
                 product: str | None = None, truth: Literal["fraud", "legit"] | None = None,
                 sort: Literal["risk", "cost", "amount", "time"] = "risk",
                 limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    """Real validation transactions with labels, decisions, cost and MODEL ERROR flags."""
    try:
        return analysis.transactions(decision=decision, errors_only=errors_only, product=product, truth=truth,
                                     sort=sort, limit=limit, offset=offset)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/reports/{name}")
def report(name: str):
    if name not in REPORTS:
        raise HTTPException(status_code=404, detail=f"Unknown report. Options: {', '.join(REPORTS)}")
    data = analysis.report(REPORTS[name])
    if data is None:
        raise HTTPException(status_code=404, detail=f"Report '{name}' has not been created yet")
    return data
