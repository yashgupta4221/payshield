"""Chargeback business logic: open, collect evidence, draft the reply, resolve."""
from __future__ import annotations

import base64
import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from payshield.chargebacks import rules
from payshield.chargebacks.models import Chargeback, EvidenceFile
from payshield.payments.models import Payment

EVIDENCE_DIR = Path("data/evidence")
ALLOWED_TYPES = {"application/pdf", "image/png", "image/jpeg", "text/plain"}
MAX_FILE_BYTES = 2 * 1024 * 1024
RESPONSE_DAYS = 7


class ChargebackError(Exception):
    pass


def open_chargeback(db: Session, payment: Payment, reason: str, commit: bool = True) -> Chargeback:
    if reason not in rules.REASONS:
        raise ChargebackError(f"Unknown reason '{reason}'")
    if payment.status != "approved":
        raise ChargebackError("Only approved payments can be charged back (the money never moved otherwise)")
    if db.scalar(select(Chargeback).where(Chargeback.payment_id == payment.id)):
        raise ChargebackError(f"Payment {payment.id} already has a chargeback")
    now = datetime.now(timezone.utc)
    cb = Chargeback(payment_id=payment.id, reason=reason, amount=payment.amount, opened_at=now,
                    due_by=now + timedelta(days=RESPONSE_DAYS),
                    evidence=rules.prefill(reason, payment.features))
    db.add(cb)
    if commit:
        db.commit()
        db.refresh(cb)
    return cb


def simulate(db: Session, count: int, seed: int | None = None) -> int:
    """Open disputes on approved simulated payments.

    Fraud the model let through turns into real 'fraud' chargebacks; a few honest
    payments get 'friendly fraud' disputes (customer got the item but still disputes).
    """
    rng = random.Random(seed)
    taken = select(Chargeback.payment_id)
    base = select(Payment).where(Payment.status == "approved", Payment.id.not_in(taken),
                                 Payment.simulated_is_fraud.is_not(None))
    fraud = list(db.scalars(base.where(Payment.simulated_is_fraud == 1).limit(count)))
    honest = list(db.scalars(base.where(Payment.simulated_is_fraud == 0).order_by(Payment.amount.desc()).limit(200)))
    rng.shuffle(honest)
    opened = 0
    for p in fraud + honest[: max(0, count - len(fraud))]:
        reason = "fraud" if p.simulated_is_fraud == 1 else rng.choice(["not_received", "not_as_described", "duplicate", "cancelled"])
        open_chargeback(db, p, reason, commit=False)
        opened += 1
    db.commit()
    return opened


def update_evidence(db: Session, cb: Chargeback, values: dict) -> Chargeback:
    if cb.status != "open":
        raise ChargebackError("Evidence can only be changed while the case is open")
    allowed = set(rules.REASONS[cb.reason]["needs"])
    unknown = set(values) - allowed
    if unknown:
        raise ChargebackError(f"Not needed for this reason: {', '.join(sorted(unknown))}")
    cb.evidence = {**cb.evidence, **values}     # new dict so SQLAlchemy notices the change
    db.commit()
    db.refresh(cb)
    return cb


def _safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)[:120] or "file"


def add_file(db: Session, cb: Chargeback, evidence_item: str, filename: str, content_type: str,
             data_base64: str) -> EvidenceFile:
    if cb.status != "open":
        raise ChargebackError("Files can only be added while the case is open")
    if evidence_item not in rules.REASONS[cb.reason]["needs"]:
        raise ChargebackError(f"'{evidence_item}' is not needed for this reason")
    if content_type not in ALLOWED_TYPES:
        raise ChargebackError("Only PDF, PNG, JPG or TXT files are allowed")
    try:
        raw = base64.b64decode(data_base64, validate=True)
    except Exception as exc:
        raise ChargebackError("File data is not valid base64") from exc
    if not raw or len(raw) > MAX_FILE_BYTES:
        raise ChargebackError("File must be between 1 byte and 2 MB")
    folder = EVIDENCE_DIR / cb.id
    folder.mkdir(parents=True, exist_ok=True)
    record = EvidenceFile(chargeback_id=cb.id, evidence_item=evidence_item, filename=_safe_name(filename),
                          content_type=content_type, size_bytes=len(raw), storage_path="")
    db.add(record)
    db.flush()                                    # gives record.id
    path = folder / f"{record.id}_{record.filename}"
    path.write_bytes(raw)
    record.storage_path = str(path)
    db.commit()
    db.refresh(record)
    return record


def files_for(db: Session, cb: Chargeback) -> list[EvidenceFile]:
    return list(db.scalars(select(EvidenceFile).where(EvidenceFile.chargeback_id == cb.id)
                           .order_by(EvidenceFile.uploaded_at)))


def assess(db: Session, cb: Chargeback, payment: Payment) -> dict:
    files = files_for(db, cb)
    items = rules.checklist(cb.reason, cb.evidence or {}, {f.evidence_item for f in files})
    complete = rules.completeness(items)
    chance = rules.win_chance(cb.reason, complete, payment.risk_score)
    return {"checklist": items, "completeness": round(complete, 3), "win_chance": chance,
            "recommendation": rules.recommendation(cb.amount, chance), "files": files}


def draft_response(cb: Chargeback, payment: Payment, assessment: dict, merchant: str = "PayShield Demo Store") -> str:
    """A ready-to-edit letter to the bank built from the evidence we have."""
    provided = [i for i in assessment["checklist"] if i["provided"]]
    missing = [i for i in assessment["checklist"] if not i["provided"]]
    lines = [
        f"Subject: Response to chargeback {cb.id} ({rules.REASONS[cb.reason]['label']})",
        "",
        "To the Disputes Team,",
        "",
        f"{merchant} contests chargeback {cb.id} for payment {payment.id} of ₹{cb.amount:,.2f} "
        f"made on {payment.created_at:%d %b %Y} by customer {payment.customer_id} using "
        f"{payment.payment_method.replace('_', ' ')}.",
        "",
        "We believe this transaction was valid. Our evidence:",
    ]
    for i in provided:
        value = i["value"]
        detail = "Yes" if value is True else (value or "")
        attached = " (document attached)" if i["has_file"] else ""
        lines.append(f"  - {i['label']}" + (f": {detail}" if detail else "") + attached)
    if cb.reason == "fraud":
        lines += ["", f"Our fraud screening scored this payment {payment.risk_score:.3f} (low risk) and approved it."]
    lines += ["", "We request that the chargeback be reversed.", "", "Regards,", f"{merchant} Disputes Team"]
    if missing:
        lines += ["", "-- INTERNAL NOTE (remove before sending) --",
                  "Still missing: " + "; ".join(i["label"] for i in missing)]
    return "\n".join(lines)


def submit(db: Session, cb: Chargeback, response_text: str) -> Chargeback:
    if cb.status != "open":
        raise ChargebackError(f"Case is '{cb.status}', not open")
    if "INTERNAL NOTE" in response_text:
        raise ChargebackError("Remove the internal note before sending")
    approval = get_approval(db, cb)
    if approval is None:
        raise ChargebackError("A person must approve the reply before sending")
    if approval.response_text != response_text:
        raise ChargebackError("The reply was edited after approval - approve it again")
    cb.response_text = response_text
    cb.status = "submitted"
    cb.submitted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cb)
    return cb


def accept(db: Session, cb: Chargeback) -> Chargeback:
    """Don't fight: refund the customer and close the case (saves handling cost)."""
    if cb.status != "open":
        raise ChargebackError(f"Case is '{cb.status}', not open")
    cb.status = "accepted"
    cb.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cb)
    return cb


def resolve(db: Session, cb: Chargeback, outcome: str) -> Chargeback:
    """The bank's final decision after we submitted evidence."""
    if cb.status != "submitted":
        raise ChargebackError("Only submitted cases can be resolved")
    cb.status = outcome
    cb.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cb)
    return cb


def stats(db: Session) -> dict:
    rows = db.execute(select(Chargeback.status, func.count(Chargeback.id), func.sum(Chargeback.amount))
                      .group_by(Chargeback.status)).all()
    by_status = {s: {"count": c, "amount": round(float(a or 0), 2)} for s, c, a in rows}
    won = by_status.get("won", {}).get("count", 0)
    lost = by_status.get("lost", {}).get("count", 0)
    return {
        "by_status": by_status,
        "total": sum(v["count"] for v in by_status.values()),
        "open_amount": by_status.get("open", {}).get("amount", 0.0),
        "recovered_amount": by_status.get("won", {}).get("amount", 0.0),
        "win_rate": round(won / (won + lost), 3) if won + lost else None,
    }


# ---------------------------------------------------------------------------
# Human approval of the draft + export of the evidence pack
# ---------------------------------------------------------------------------
def get_approval(db: Session, cb: Chargeback):
    from payshield.chargebacks.models import ChargebackApproval
    return db.get(ChargebackApproval, cb.id)


def approval_info(db: Session, cb: Chargeback) -> dict | None:
    a = get_approval(db, cb)
    return None if a is None else {"approved_by": a.approved_by, "approved_at": a.approved_at,
                                   "response_text": a.response_text}


def approve(db: Session, cb: Chargeback, response_text: str, approved_by: str):
    """A person reads the draft and signs off on this EXACT text (editing it later needs a new approval)."""
    from payshield.chargebacks.models import ChargebackApproval
    if cb.status != "open":
        raise ChargebackError(f"Case is '{cb.status}', not open")
    if "INTERNAL NOTE" in response_text:
        raise ChargebackError("Remove the internal note before approving")
    a = get_approval(db, cb) or ChargebackApproval(chargeback_id=cb.id)
    a.response_text, a.approved_by = response_text, approved_by.strip()
    a.approved_at = datetime.now(timezone.utc)
    db.add(a)
    db.commit()
    return a


def export_pack(db: Session, cb: Chargeback, payment: Payment) -> bytes:
    """ZIP for the bank: the approved letter, an evidence summary and every attached file."""
    import io
    import zipfile
    a = get_approval(db, cb)
    if a is None:
        raise ChargebackError("A person must approve the reply before it can be exported")
    assessment = assess(db, cb, payment)
    summary = [f"Chargeback {cb.id} · payment {payment.id} · ₹{cb.amount:,.2f} · {rules.REASONS[cb.reason]['label']}",
               f"Approved by {a.approved_by} on {a.approved_at:%d %b %Y %H:%M} UTC", "", "Evidence provided:"]
    for item in assessment["checklist"]:
        mark = "[x]" if item["provided"] else "[ ]"
        summary.append(f"  {mark} {item['label']}" + (" (file attached)" if item["has_file"] else ""))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("response_letter.txt", a.response_text)
        z.writestr("evidence_summary.txt", "\n".join(summary))
        for f in assessment["files"]:
            if Path(f.storage_path).is_file():
                z.write(f.storage_path, f"evidence/{f.evidence_item}/{f.filename}")
    return buffer.getvalue()
