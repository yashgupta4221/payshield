"""HTTP endpoints for Fraud Pulse."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from payshield.risk import pulse
from payshield.risk.api import scorer_dependency
from payshield.risk.scorer import RiskScorer

router = APIRouter(prefix="/api/pulse", tags=["fraud pulse"])


class UploadIn(BaseModel):
    csv: str = Field(max_length=2_000_000)
    window_hours: int = Field(default=24, ge=1, le=168)
    z_threshold: float = Field(default=3.0, ge=1, le=10)


@router.get("/replay")
def replay(window_hours: int = Query(24, ge=1, le=168), z_threshold: float = Query(3.0, ge=1, le=10),
           inject_attack: bool = False, scorer: RiskScorer = Depends(scorer_dependency)):
    """Replay the test period window by window and report fraud spikes."""
    return pulse.replay(scorer, window_hours, z_threshold, inject_attack)


@router.post("/upload")
def upload(body: UploadIn, scorer: RiskScorer = Depends(scorer_dependency)):
    """Score your own CSV of payments and look for spikes. Nothing is saved."""
    try:
        return pulse.analyze_csv(scorer, body.csv, body.window_hours, body.z_threshold)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/sample-csv")
def sample_csv(rows: int = Query(300, ge=10, le=2000)):
    """A ready-to-upload example CSV, so you can see the expected columns."""
    from payshield.risk.synthetic import FEATURES, generate_payments

    df = generate_payments(n=rows, seed=321)
    return {"csv": df[["created_at", *FEATURES]].to_csv(index=False)}
