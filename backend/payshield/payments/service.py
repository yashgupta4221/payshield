"""Business logic for payments: score -> save -> review. The API layer stays thin."""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from payshield.payments.models import Payment
from payshield.risk.scorer import RiskScorer
from payshield.risk.synthetic import FEATURES, generate_payments

STATUS_FOR_DECISION = {"APPROVE": "approved", "REVIEW": "in_review", "BLOCK": "blocked"}


class ReviewNotAllowed(Exception):
    pass


def create_payment(db: Session, scorer: RiskScorer, data: dict, customer_id: str,
                   simulated_is_fraud: int | None = None, commit: bool = True) -> Payment:
    features = {name: data[name] for name in FEATURES}
    result = scorer.score(features)
    payment = Payment(
        customer_id=customer_id,
        amount=float(features["amount"]),
        payment_method=features["payment_method"],
        features=features,
        risk_score=result["risk_score"],
        model_decision=result["model_decision"],
        decision=result["decision"],
        rules_fired=result["rules_fired"],
        top_reasons=result["top_reasons"],
        status=STATUS_FOR_DECISION[result["decision"]],
        simulated_is_fraud=simulated_is_fraud,
    )
    db.add(payment)
    if commit:
        db.commit()
        db.refresh(payment)
    return payment


def review_payment(db: Session, payment: Payment, action: str, analyst: str, note: str | None) -> Payment:
    """An analyst settles a REVIEW payment. Only payments waiting in the queue can be reviewed."""
    if payment.status != "in_review":
        raise ReviewNotAllowed(f"Payment {payment.id} is '{payment.status}', not waiting for review")
    payment.review_outcome = action
    payment.reviewed_by = analyst
    payment.review_note = note
    payment.reviewed_at = datetime.now(timezone.utc)
    payment.status = "approved" if action == "approve" else "blocked"
    db.commit()
    db.refresh(payment)
    return payment


def simulate_traffic(db: Session, scorer: RiskScorer, count: int, seed: int | None = None) -> list[Payment]:
    """Push fresh synthetic payments through the fraud engine (for demos and the dashboard).

    Uses a different seed from training, so these are payments the model has never seen.
    """
    seed = int(seed if seed is not None else np.random.default_rng().integers(1_000, 1_000_000))
    df = generate_payments(n=count, seed=seed)
    payments = [
        create_payment(db, scorer, row, row["customer_id"], int(row["is_fraud"]), commit=False)
        for row in df.to_dict(orient="records")
    ]
    db.commit()
    return payments


def payment_stats(db: Session) -> dict:
    def grouped(column, value=func.count(Payment.id)):
        return {key: val for key, val in db.execute(select(column, value).group_by(column)).all()}

    total = db.scalar(select(func.count(Payment.id))) or 0
    by_status = grouped(Payment.status)
    return {
        "total": total,
        "by_decision": grouped(Payment.decision),
        "by_status": by_status,
        "amount_by_status": {k: round(float(v or 0), 2) for k, v in grouped(Payment.status, func.sum(Payment.amount)).items()},
        "review_queue": by_status.get("in_review", 0),
        "avg_risk_score": round(float(db.scalar(select(func.avg(Payment.risk_score))) or 0), 4),
    }
