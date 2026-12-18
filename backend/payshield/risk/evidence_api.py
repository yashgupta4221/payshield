"""HTTP endpoints for model evidence (scenarios, sensitivity, errors, cases, curves, speed)."""
from fastapi import APIRouter, Depends, HTTPException, Query

from payshield.risk import evidence
from payshield.risk.api import scorer_dependency
from payshield.risk.scorer import RiskScorer

router = APIRouter(prefix="/api/evidence", tags=["model evidence"])


@router.get("/scenarios")
def scenarios():
    """Three typical merchants (A low-margin, B moderate, C high-margin) and their cost assumptions."""
    return evidence.scenarios()


@router.get("/sensitivity")
def sensitivity(review: float = Query(..., ge=0, le=1), block: float = Query(..., ge=0, le=1),
                max_review_rate: float = Query(0.05, ge=0, le=0.5), scorer: RiskScorer = Depends(scorer_dependency)):
    if review >= block:
        raise HTTPException(status_code=422, detail="review threshold must be below block threshold")
    return evidence.sensitivity(scorer, review, block, max_review_rate)


@router.get("/errors")
def errors(segment: str = "payment_method", scorer: RiskScorer = Depends(scorer_dependency)):
    try:
        return evidence.error_analysis(scorer, segment)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/cases")
def cases(scorer: RiskScorer = Depends(scorer_dependency)):
    return evidence.interesting_cases(scorer)


@router.get("/pr-curves")
def pr_curves(scorer: RiskScorer = Depends(scorer_dependency)):
    return evidence.pr_curves(scorer)


@router.post("/benchmark")
def benchmark(runs: int = Query(200, ge=20, le=1000), scorer: RiskScorer = Depends(scorer_dependency)):
    return evidence.benchmark(scorer, runs)
