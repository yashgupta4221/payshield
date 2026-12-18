"""The `payments` table: every payment PayShield has scored, and what happened to it."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from payshield.core.database import Base


def _new_id() -> str:
    return f"pay_{uuid.uuid4().hex[:12]}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    customer_id: Mapped[str] = mapped_column(String(64), index=True)
    amount: Mapped[float] = mapped_column(Float)
    payment_method: Mapped[str] = mapped_column(String(32))
    features: Mapped[dict] = mapped_column(JSON)              # everything the model saw

    # Fraud engine output
    risk_score: Mapped[float] = mapped_column(Float, index=True)
    model_decision: Mapped[str] = mapped_column(String(16))   # from thresholds only
    decision: Mapped[str] = mapped_column(String(16), index=True)  # after merchant rules
    rules_fired: Mapped[list] = mapped_column(JSON, default=list)
    top_reasons: Mapped[list] = mapped_column(JSON, default=list)

    # Lifecycle: approved | in_review | blocked   (more states arrive with recovery)
    status: Mapped[str] = mapped_column(String(24), index=True)

    # Analyst review (only for decision == REVIEW)
    review_outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)  # approve | block
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Only for simulated traffic: the hidden truth, used to measure the system.
    # Real payments never know this at decision time.
    simulated_is_fraud: Mapped[int | None] = mapped_column(Integer, nullable=True)
