"""Chargeback (dispute) tables.

A chargeback happens AFTER a payment was approved: the customer tells their bank
"I did not make / did not get this", and the bank pulls the money back. The
merchant has a few days to send evidence and win the money back.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from payshield.core.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Chargeback(Base):
    __tablename__ = "chargebacks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: f"cb_{uuid.uuid4().hex[:10]}")
    payment_id: Mapped[str] = mapped_column(String(32), ForeignKey("payments.id"), index=True)
    reason: Mapped[str] = mapped_column(String(32))
    amount: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24), default="open", index=True)  # open | submitted | won | lost | accepted
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    due_by: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)   # checklist item -> value
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvidenceFile(Base):
    __tablename__ = "chargeback_files"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: f"file_{uuid.uuid4().hex[:10]}")
    chargeback_id: Mapped[str] = mapped_column(String(32), ForeignKey("chargebacks.id"), index=True)
    evidence_item: Mapped[str] = mapped_column(String(48))       # which checklist item it proves
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(400))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ChargebackApproval(Base):
    """A human signed off on the exact reply text. Kept in its own table so nothing old changes."""
    __tablename__ = "chargeback_approvals"

    chargeback_id: Mapped[str] = mapped_column(String(32), ForeignKey("chargebacks.id"), primary_key=True)
    response_text: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[str] = mapped_column(String(60))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
