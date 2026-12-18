"""HTTP endpoints for chargebacks."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from payshield.chargebacks import rules, service
from payshield.chargebacks.models import Chargeback, EvidenceFile
from payshield.chargebacks.schemas import (
    ChargebackCreate, ChargebackOut, FileIn, FileOut, ResolveIn, SimulateIn, SubmitIn,
)
from payshield.core.database import get_db
from payshield.payments.models import Payment

router = APIRouter(prefix="/api/chargebacks", tags=["chargebacks"])


def _case(db: Session, cb_id: str) -> Chargeback:
    cb = db.get(Chargeback, cb_id)
    if cb is None:
        raise HTTPException(status_code=404, detail=f"Chargeback {cb_id} not found")
    return cb


def _guard(fn, *args):
    try:
        return fn(*args)
    except service.ChargebackError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def _detail(db: Session, cb: Chargeback) -> dict:
    payment = db.get(Payment, cb.payment_id)
    assessment = service.assess(db, cb, payment)
    return {
        "chargeback": ChargebackOut.model_validate(cb).model_dump(),
        "reason_label": rules.REASONS[cb.reason]["label"],
        "payment": {"id": payment.id, "amount": payment.amount, "customer_id": payment.customer_id,
                    "payment_method": payment.payment_method, "risk_score": payment.risk_score,
                    "decision": payment.decision, "created_at": payment.created_at,
                    "top_reasons": payment.top_reasons},
        "checklist": assessment["checklist"],
        "completeness": assessment["completeness"],
        "win_chance": assessment["win_chance"],
        "recommendation": assessment["recommendation"],
        "files": [FileOut.model_validate(f).model_dump() for f in assessment["files"]],
        "draft": cb.response_text or service.draft_response(cb, payment, assessment),
    }


@router.get("/reasons")
def reasons():
    return {k: {"label": v["label"], "needs": [{"item": i, **rules.EVIDENCE_ITEMS[i]} for i in v["needs"]]}
            for k, v in rules.REASONS.items()}


@router.get("")
def list_chargebacks(status: str | None = None, db: Session = Depends(get_db)):
    query = select(Chargeback).order_by(Chargeback.due_by)
    if status:
        query = query.where(Chargeback.status == status)
    return {"stats": service.stats(db),
            "items": [ChargebackOut.model_validate(c).model_dump() for c in db.scalars(query.limit(300))]}


@router.post("", status_code=201)
def create(body: ChargebackCreate, db: Session = Depends(get_db)):
    payment = db.get(Payment, body.payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail=f"Payment {body.payment_id} not found")
    return _detail(db, _guard(service.open_chargeback, db, payment, body.reason))


@router.post("/simulate")
def simulate(body: SimulateIn, db: Session = Depends(get_db)):
    opened = service.simulate(db, body.count, body.seed)
    return {"opened": opened, "stats": service.stats(db)}


@router.get("/{cb_id}")
def detail(cb_id: str, db: Session = Depends(get_db)):
    return _detail(db, _case(db, cb_id))


@router.patch("/{cb_id}/evidence")
def update_evidence(cb_id: str, values: dict, db: Session = Depends(get_db)):
    cb = _guard(service.update_evidence, db, _case(db, cb_id), values)
    return _detail(db, cb)


@router.post("/{cb_id}/files", status_code=201)
def upload(cb_id: str, body: FileIn, db: Session = Depends(get_db)):
    _guard(service.add_file, db, _case(db, cb_id), body.evidence_item, body.filename, body.content_type,
           body.data_base64)
    return _detail(db, _case(db, cb_id))


@router.get("/{cb_id}/files/{file_id}")
def download(cb_id: str, file_id: str, db: Session = Depends(get_db)):
    record = db.get(EvidenceFile, file_id)
    if record is None or record.chargeback_id != cb_id:
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(record.storage_path, media_type=record.content_type, filename=record.filename)


@router.post("/{cb_id}/submit")
def submit(cb_id: str, body: SubmitIn, db: Session = Depends(get_db)):
    return _detail(db, _guard(service.submit, db, _case(db, cb_id), body.response_text))


@router.post("/{cb_id}/accept")
def accept(cb_id: str, db: Session = Depends(get_db)):
    return _detail(db, _guard(service.accept, db, _case(db, cb_id)))


@router.post("/{cb_id}/resolve")
def resolve(cb_id: str, body: ResolveIn, db: Session = Depends(get_db)):
    return _detail(db, _guard(service.resolve, db, _case(db, cb_id), body.outcome))
