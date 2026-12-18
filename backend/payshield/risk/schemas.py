"""Request/response shapes for the risk API. Pydantic rejects bad input with a clear 422 error."""
from typing import Literal

from pydantic import BaseModel, Field


class PaymentIn(BaseModel):
    amount: float = Field(gt=0, le=1_000_000, examples=[12500])
    hour: int = Field(ge=0, le=23, examples=[2])
    account_age_days: int = Field(ge=0, examples=[900])
    txn_count_24h: int = Field(ge=0, examples=[1])
    distinct_cards_24h: int = Field(ge=1, examples=[1])
    failed_attempts_24h: int = Field(ge=0, examples=[1])
    prior_chargebacks: int = Field(ge=0, examples=[0])
    is_new_device: Literal[0, 1] = Field(examples=[1])
    ip_country_mismatch: Literal[0, 1] = Field(examples=[1])
    billing_shipping_mismatch: Literal[0, 1] = Field(examples=[1])
    email_domain_risk: Literal["low", "medium", "high"] = Field(examples=["low"])
    payment_method: Literal["credit_card", "debit_card", "upi", "net_banking", "wallet"] = Field(
        examples=["credit_card"])


class Reason(BaseModel):
    feature: str
    description: str
    effect: str
    impact: float


class RuleHit(BaseModel):
    id: str
    name: str
    action: str
    reason: str


class RiskResult(BaseModel):
    risk_score: float
    decision: Literal["APPROVE", "REVIEW", "BLOCK"]
    model_decision: Literal["APPROVE", "REVIEW", "BLOCK"]
    thresholds: dict[str, float]
    rules_fired: list[RuleHit]
    top_reasons: list[Reason]
