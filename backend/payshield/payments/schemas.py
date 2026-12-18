"""API shapes for payments and reviews."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from payshield.risk.schemas import PaymentIn


class PaymentCreate(PaymentIn):
    customer_id: str = Field(default="cust_demo", max_length=64, examples=["cust_00042"])


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    customer_id: str
    amount: float
    payment_method: str
    risk_score: float
    model_decision: str
    decision: str
    status: str
    rules_fired: list
    top_reasons: list
    features: dict
    review_outcome: str | None = None
    reviewed_by: str | None = None
    review_note: str | None = None
    reviewed_at: datetime | None = None
    simulated_is_fraud: int | None = None   # only for simulated traffic: the hidden answer


class ReviewIn(BaseModel):
    action: Literal["approve", "block"]
    analyst: str = Field(min_length=1, max_length=64, examples=["analyst_priya"])
    note: str | None = Field(default=None, max_length=500)


class SimulateIn(BaseModel):
    count: int = Field(default=200, ge=1, le=5000)
    seed: int | None = None


class PaymentStats(BaseModel):
    total: int
    by_decision: dict[str, int]
    by_status: dict[str, int]
    amount_by_status: dict[str, float]
    review_queue: int
    avg_risk_score: float
