"""HTTP endpoints for model insights, batch scoring and threshold search."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from payshield.risk import insights
from payshield.risk.api import scorer_dependency
from payshield.risk.cost import CostAssumptions
from payshield.risk.scorer import RiskScorer

router = APIRouter(prefix="/api/risk", tags=["risk"])


class BatchIn(BaseModel):
    csv: str = Field(max_length=1_000_000)


@router.get("/insights")
def model_insights(scorer: RiskScorer = Depends(scorer_dependency)):
    """Feature importance, calibration and detection by fraud pattern (test split)."""
    return insights.insights(scorer)


@router.post("/score-batch")
def score_batch(body: BatchIn, scorer: RiskScorer = Depends(scorer_dependency)):
    """Score a CSV of up to 1,000 payments. Add an is_fraud column to also check the results."""
    try:
        return insights.score_batch(scorer, body.csv)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/optimal-thresholds")
def optimal(max_review_rate: float = Query(0.05, ge=0.0, le=0.5),
            margin_rate: float = Query(0.20, ge=0, le=1), chargeback_fee: float = Query(500, ge=0),
            review_cost: float = Query(150, ge=0),
    review_catch_rate: float = Query(0.90, ge=0, le=1), review_dropout_rate: float = Query(0.05, ge=0, le=1), scorer: RiskScorer = Depends(scorer_dependency)):
    """Cheapest thresholds on validation for a given analyst capacity and cost assumptions."""
    a = CostAssumptions(margin_rate=margin_rate, chargeback_fee=chargeback_fee, review_cost=review_cost,
                        review_catch_rate=review_catch_rate, review_dropout_rate=review_dropout_rate)
    try:
        return insights.optimal_thresholds(scorer, max_review_rate, a)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
