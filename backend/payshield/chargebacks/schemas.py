"""API shapes for chargebacks."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChargebackCreate(BaseModel):
    payment_id: str
    reason: Literal["fraud", "not_received", "not_as_described", "duplicate", "cancelled"]


class ChargebackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    payment_id: str
    reason: str
    amount: float
    status: str
    opened_at: datetime
    due_by: datetime
    evidence: dict
    response_text: str | None = None
    submitted_at: datetime | None = None
    resolved_at: datetime | None = None


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    evidence_item: str
    filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime


class FileIn(BaseModel):
    evidence_item: str
    filename: str = Field(max_length=200)
    content_type: str
    data_base64: str = Field(max_length=3_000_000)


class SubmitIn(BaseModel):
    response_text: str = Field(min_length=20, max_length=20_000)


class ResolveIn(BaseModel):
    outcome: Literal["won", "lost"]


class SimulateIn(BaseModel):
    count: int = Field(default=15, ge=1, le=200)
    seed: int | None = None


class ApproveIn(BaseModel):
    response_text: str = Field(min_length=20, max_length=20_000)
    approved_by: str = Field(min_length=2, max_length=60)
