"""HTTP endpoints for the fraud engine."""
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from payshield.risk.cost import CostAssumptions, cost_breakdown, decide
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


@lru_cache(maxsize=4)
def _validation_scores(path: str) -> pd.DataFrame:
    return pd.read_csv(path)


@router.get("/cost-lab")
def cost_lab(
    review: float = Query(..., ge=0, le=1),
    block: float = Query(..., ge=0, le=1),
    margin_rate: float = Query(0.20, ge=0, le=1),
    chargeback_fee: float = Query(500, ge=0),
    review_cost: float = Query(150, ge=0),
    review_catch_rate: float = Query(0.90, ge=0, le=1), review_dropout_rate: float = Query(0.05, ge=0, le=1),
    scorer: RiskScorer = Depends(scorer_dependency),
):
    """What-if: the rupee cost of ANY thresholds and cost assumptions.

    Uses the VALIDATION payments (the split thresholds are tuned on), and compares
    against approving everything and against the live thresholds.
    """
    if review >= block:
        raise HTTPException(status_code=422, detail="review threshold must be below block threshold")
    df = _validation_scores(str(Path(scorer.artifacts_dir) / "validation_scores.csv"))
    labels, amounts, scores = df.is_fraud.values, df.amount.values, df.risk_score.values
    a = CostAssumptions(margin_rate=margin_rate, chargeback_fee=chargeback_fee, review_cost=review_cost,
                        review_catch_rate=review_catch_rate, review_dropout_rate=review_dropout_rate)
    live = scorer.metadata["thresholds"]
    return {
        "split": "validation",
        "payments": len(df),
        "assumptions": a.to_dict(),
        "chosen": cost_breakdown(labels, amounts, decide(scores, review, block), a),
        "live_thresholds": {**live, **cost_breakdown(labels, amounts, decide(scores, live["review"], live["block"]), a)},
        "approve_everything": cost_breakdown(labels, amounts, decide(scores, 0.9999, 1.0), a),
    }
