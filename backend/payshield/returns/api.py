"""HTTP endpoints for returns-abuse risk."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from payshield.returns.scorer import ReturnsModelNotReady, ReturnsScorer, get_returns_scorer

router = APIRouter(prefix="/api/returns", tags=["returns risk"])


class OrderIn(BaseModel):
    order_value: float = Field(gt=0, le=1_000_000, examples=[8500])
    items_in_order: int = Field(ge=1, le=50, examples=[3])
    same_item_sizes: int = Field(ge=1, le=10, examples=[3])
    past_orders_90d: int = Field(ge=0, examples=[6])
    past_return_rate_90d: float = Field(ge=0, le=1, examples=[0.5])
    account_age_days: int = Field(ge=0, examples=[200])
    discount_pct: float = Field(ge=0, le=100, examples=[30])
    is_sale_event: Literal[0, 1] = Field(examples=[1])
    category: Literal["fashion", "electronics", "home", "beauty", "books"] = Field(examples=["fashion"])
    payment_type: Literal["prepaid", "cod"] = Field(examples=["prepaid"])
    pincode_risk: Literal["low", "medium", "high"] = Field(examples=["low"])


def returns_scorer_dependency() -> ReturnsScorer:
    try:
        return get_returns_scorer()
    except ReturnsModelNotReady as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/score")
def score(order: OrderIn, scorer: ReturnsScorer = Depends(returns_scorer_dependency)):
    """Return-abuse risk for one order, the action to take, and the top reasons."""
    return scorer.score(order.model_dump())


@router.get("/model")
def model(scorer: ReturnsScorer = Depends(returns_scorer_dependency)):
    m = scorer.metadata
    return {k: m[k] for k in ("model", "trained_at", "data", "validation", "test", "thresholds",
                              "test_cost", "test_cost_allow_all", "assumptions")}


class ReturnsBatchIn(BaseModel):
    csv: str = Field(max_length=2_000_000)


@router.post("/score-batch")
def score_batch(body: ReturnsBatchIn, scorer: ReturnsScorer = Depends(returns_scorer_dependency)):
    """Score a CSV of up to 2,000 orders. Add an is_abusive_return column to also check the results."""
    from payshield.returns.batch import score_batch as run
    try:
        return run(scorer, body.csv)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/sample-csv")
def sample_csv():
    from payshield.returns.batch import sample_csv as make
    return {"csv": make()}
