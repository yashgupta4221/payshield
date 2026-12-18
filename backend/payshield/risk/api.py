"""HTTP endpoints for the fraud engine."""
from fastapi import APIRouter, Depends, HTTPException

from payshield.risk.schemas import PaymentIn, RiskResult
from payshield.risk.scorer import ModelNotReady, RiskScorer, get_scorer

router = APIRouter(prefix="/api/risk", tags=["risk"])


def scorer_dependency() -> RiskScorer:
    try:
        return get_scorer()
    except ModelNotReady as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/score", response_model=RiskResult)
def score_payment(payment: PaymentIn, scorer: RiskScorer = Depends(scorer_dependency)):
    """Score one payment and return APPROVE / REVIEW / BLOCK with reasons. Nothing is saved."""
    return scorer.score(payment.model_dump())


@router.get("/model")
def model_info(scorer: RiskScorer = Depends(scorer_dependency)):
    """Which model is live, its thresholds and its validation/test metrics."""
    m = scorer.metadata
    return {
        "model": m["model"], "trained_at": m["trained_at"], "data": m["data"],
        "thresholds": m["thresholds"], "validation": m["validation"], "test": m["test"],
        "rules": [{"id": r.id, "name": r.name, "action": r.action} for r in scorer.rules],
    }
