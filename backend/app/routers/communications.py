"""Communication drafts. A person reviews, approves and (optionally) sends. Nothing is ever sent automatically."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import ai, ratelimit
from ..intelligence import features
from .. import schemas as s
from ..common import PageParams, page_out, paginate
from ..db import get_db
from ..deps import Ctx, get_owned, log, require
from ..scope import comm_clause
from ..models import Communication, MaintenanceRequest, Unit, WorkOrder, utcnow
from ..services import email as mail
from ..services.workflow import label

router = APIRouter(prefix="/api", tags=["communications"])
ENTRY = {True: "granted", False: "not granted"}


def conflict(msg: str):
    raise HTTPException(status.HTTP_409_CONFLICT, msg)


def _out(c: Communication) -> dict:
    return s.comm_out(c)


def _template(rtype: str, r: MaintenanceRequest, wo: Optional[WorkOrder], first: str) -> tuple[str, str]:
    prop, unit = r.unit.property.name, r.unit.unit_number
    when = f" on {wo.scheduled_for:%A, %B %d at %I:%M %p} UTC" if wo and wo.scheduled_for else ""
    if rtype == "tenant":
        subject = f"Update on your maintenance request: {r.title}"
        body = (f"Hello {first or 'there'},\n\nThis is an update on your maintenance request \"{r.title}\" for {prop}, "
                f"unit {unit}. Its current status is {label(r.status)}.{(' A visit is planned' + when + '.') if when else ''}\n\n"
                "Please reply if anything has changed or if you have questions.\n\nThank you,\nProperty management team")
    else:
        subject = f"Work request: {r.title} at {prop}, unit {unit}"
        body = (f"Hello {wo.vendor.contact_name or wo.vendor.name if wo and wo.vendor else 'there'},\n\n"
                f"We would like your help with: {r.title}\nProperty: {prop}, unit {unit}\n"
                f"Priority: {r.priority or 'to be confirmed'}\nEntry permission: {ENTRY[r.entry_permission]}\n"
                f"Details: {r.description}\n{('Proposed schedule' + when + chr(10)) if when else ''}\n"
                "Please confirm availability and an estimate.\n\nThank you,\nProperty management team")
    return subject, body


@router.get("/communications")
def list_comms(status_: Optional[str] = Query(None, alias="status"), request_id: Optional[int] = None,
               recipient_type: Optional[str] = None, pp: PageParams = Depends(),
               ctx: Ctx = Depends(require("comms.draft")), db: Session = Depends(get_db)):
    stmt = select(Communication).where(Communication.org_id == ctx.org_id)
    _c = comm_clause(db, ctx)
    if _c is not None:
        stmt = stmt.where(_c)
    if status_:
        stmt = stmt.where(Communication.status == status_)
    if request_id:
        stmt = stmt.where(Communication.request_id == request_id)
    if recipient_type:
        stmt = stmt.where(Communication.recipient_type == recipient_type)
    total, rows = paginate(db, stmt.order_by(Communication.id.desc()), pp,
                           (selectinload(Communication.created_by), selectinload(Communication.approved_by)))
    return page_out([_out(c) for c in rows], total, pp)


@router.post("/communications/draft", status_code=201)
def draft(body: s.DraftIn, ctx: Ctx = Depends(require("comms.draft")), db: Session = Depends(get_db),
          _rl=Depends(ratelimit.limiter("ai", "AI_RATE_LIMIT_PER_MINUTE"))):
    r = get_owned(db, MaintenanceRequest, body.request_id, ctx, "Request")
    wo = get_owned(db, WorkOrder, body.work_order_id, ctx, "Work order") if body.work_order_id else None
    if wo and wo.request_id != r.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "That work order belongs to a different request")
    if body.recipient_type == "tenant":
        if r.tenant is None:
            conflict("This request has no tenant to write to")
        first, to_email, tid, vid = r.tenant.full_name.split(" ")[0], r.tenant.email, r.tenant_id, None
    else:
        wo = wo or next((w for w in reversed(r.work_orders) if w.vendor_id), None)
        if wo is None or wo.vendor is None:
            conflict("Assign a vendor before drafting a message to one")
        first, to_email, tid, vid = "", wo.vendor.email, None, wo.vendor_id
    source = "template"
    if body.use_ai:
        if not features.enabled(db, ctx.org_id, "drafts"):
            raise HTTPException(status.HTTP_409_CONFLICT, {"code": "switched_off", "message": "AI drafting is switched off for this organization. Use the template, or switch it on in the AI Control Center."})
        facts = {"issue": r.title, "details": r.description, "property": r.unit.property.name,
                 "unit": r.unit.unit_number, "status": label(r.status), "priority": r.priority,
                 "recipient_first_name": first or None,
                 "scheduled_for": wo.scheduled_for if wo else None,
                 "entry_permission": r.entry_permission if body.recipient_type == "vendor" else None}
        try:
            res = ai.draft_message(body.recipient_type, facts).result
        except ai.AIError as e:
            code = status.HTTP_503_SERVICE_UNAVAILABLE if e.code == "not_configured" else status.HTTP_502_BAD_GATEWAY
            raise HTTPException(code, {"code": e.code, "message": e.message})
        subject, text, source = res.subject, res.body, "ai"
    else:
        subject, text = _template(body.recipient_type, r, wo, first)
    c = Communication(org_id=ctx.org_id, request_id=r.id, work_order_id=wo.id if wo else None, tenant_id=tid,
                      vendor_id=vid, recipient_type=body.recipient_type, to_email=to_email, subject=subject[:300],
                      body=text, source=source, created_by_id=ctx.user.id)
    db.add(c)
    db.flush()
    log(db, ctx, "comm.drafted", "communication", c.id, f"Drafted {source} message to {body.recipient_type} for '{r.title}'")
    db.commit()
    return _out(db.get(Communication, c.id))


def _get(db: Session, cid: int, ctx: Ctx) -> Communication:
    return get_owned(db, Communication, cid, ctx, "Message")


@router.put("/communications/{cid}")
def edit(cid: int, body: s.CommUpdateIn, ctx: Ctx = Depends(require("comms.draft")), db: Session = Depends(get_db)):
    c = _get(db, cid, ctx)
    if c.status != "draft":
        conflict("Only drafts can be edited")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(c, k, v)
    log(db, ctx, "comm.edited", "communication", c.id, "Edited a message draft")
    db.commit()
    return _out(db.get(Communication, cid))


@router.delete("/communications/{cid}", status_code=204)
def discard(cid: int, ctx: Ctx = Depends(require("comms.draft")), db: Session = Depends(get_db)):
    c = _get(db, cid, ctx)
    if c.status not in ("draft", "failed"):
        conflict("Only drafts can be discarded")
    log(db, ctx, "comm.discarded", "communication", c.id, "Discarded a message draft")
    db.delete(c)
    db.commit()


@router.post("/communications/{cid}/approve")
def approve(cid: int, ctx: Ctx = Depends(require("comms.send")), db: Session = Depends(get_db)):
    c = _get(db, cid, ctx)
    if c.status not in ("draft", "failed"):
        conflict("Only a draft can be approved")
    c.status, c.approved_by_id, c.approved_at, c.error = "approved", ctx.user.id, utcnow(), None
    log(db, ctx, "comm.approved", "communication", c.id, "Approved a message for sending")
    db.commit()
    return _out(db.get(Communication, cid))


@router.post("/communications/{cid}/send")
def send(cid: int, ctx: Ctx = Depends(require("comms.send")), db: Session = Depends(get_db)):
    c = _get(db, cid, ctx)
    if c.status != "approved":
        conflict("Approve the message before sending it")
    if not mail.configured():
        conflict("Email sending is not configured on this server. Copy the message and send it from your own email, "
                 "then click 'Mark as sent manually'")
    if not c.to_email:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "to_email: This message has no recipient email address")
    try:
        mail.send_email(c.to_email, c.subject, c.body)
    except mail.EmailError as e:
        c.status, c.error = "failed", str(e)
        log(db, ctx, "comm.failed", "communication", c.id, "Email delivery failed")
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e))
    c.status, c.delivery_method, c.sent_at, c.error = "sent", "smtp", utcnow(), None
    log(db, ctx, "comm.sent", "communication", c.id, f"Sent email to {c.recipient_type}")
    db.commit()
    return _out(db.get(Communication, cid))


@router.post("/communications/{cid}/mark-copied")
def mark_copied(cid: int, ctx: Ctx = Depends(require("comms.send")), db: Session = Depends(get_db)):
    c = _get(db, cid, ctx)
    if c.status != "approved":
        conflict("Approve the message first")
    c.status, c.delivery_method, c.sent_at = "copied", "manual", utcnow()
    log(db, ctx, "comm.copied", "communication", c.id, "Marked a message as sent manually")
    db.commit()
    return _out(db.get(Communication, cid))
