"""HTTP endpoints for payments and the analyst review queue."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from payshield.core.database import get_db
from payshield.payments import service
from payshield.payments.models import Payment
from payshield.payments.schemas import PaymentCreate, PaymentOut, PaymentStats, ReviewIn, SimulateIn
from payshield.risk.api import scorer_dependency
from payshield.risk.scorer import RiskScorer

router = APIRouter(prefix="/api", tags=["payments"])


def _get_or_404(db: Session, payment_id: str) -> Payment:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail=f"Payment {payment_id} not found")
    return payment


@router.post("/payments", response_model=PaymentOut, status_code=201)
def create_payment(body: PaymentCreate, db: Session = Depends(get_db),
                   scorer: RiskScorer = Depends(scorer_dependency)):
    """Score a payment, save it, and return the decision."""
    return service.create_payment(db, scorer, body.model_dump(), body.customer_id)


@router.get("/payments", response_model=list[PaymentOut])
def list_payments(status: str | None = None, decision: str | None = None,
                  limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                  db: Session = Depends(get_db)):
    query = select(Payment).order_by(Payment.created_at.desc())
    if status:
        query = query.where(Payment.status == status)
    if decision:
        query = query.where(Payment.decision == decision.upper())
    return db.scalars(query.limit(limit).offset(offset)).all()


@router.get("/payments/stats", response_model=PaymentStats)
def stats(db: Session = Depends(get_db)):
    return service.payment_stats(db)


@router.get("/payments/{payment_id}", response_model=PaymentOut)
def get_payment(payment_id: str, db: Session = Depends(get_db)):
    return _get_or_404(db, payment_id)


@router.get("/reviews/queue", response_model=list[PaymentOut])
def review_queue(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    """Payments waiting for an analyst - riskiest first."""
    query = (select(Payment).where(Payment.status == "in_review")
             .order_by(Payment.risk_score.desc()).limit(limit))
    return db.scalars(query).all()


@router.post("/payments/{payment_id}/review", response_model=PaymentOut)
def review(payment_id: str, body: ReviewIn, db: Session = Depends(get_db)):
    payment = _get_or_404(db, payment_id)
    try:
        return service.review_payment(db, payment, body.action, body.analyst, body.note)
    except service.ReviewNotAllowed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/simulate", response_model=PaymentStats)
def simulate(body: SimulateIn, db: Session = Depends(get_db),
             scorer: RiskScorer = Depends(scorer_dependency)):
    """Generate fresh synthetic payments and push them through the fraud engine."""
    service.simulate_traffic(db, scorer, body.count, body.seed)
    return service.payment_stats(db)
