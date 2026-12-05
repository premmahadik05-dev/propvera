"""Maintenance requests: create, review (with AI suggestion), approve/cancel, notes, priority, due dates, close."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import ai, ratelimit
from ..intelligence import features
from .. import schemas as s
from ..common import PageParams, like, page_out, paginate
from ..db import get_db
from ..deps import Ctx, get_owned, log, org_of, require
from ..scope import assert_allowed, narrow, property_clause
from ..models import (MaintenanceRequest, Membership, OrganizationSettings, RequestEvent, Tenant, Unit, User,
                      WorkOrder, utcnow)
from ..services import workflow as wf
from ..services.notify import notify_capability

router = APIRouter(prefix="/api", tags=["requests"])

REQ_LOAD = (selectinload(MaintenanceRequest.unit).selectinload(Unit.property),
            selectinload(MaintenanceRequest.tenant), selectinload(MaintenanceRequest.assigned_staff),
            selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor))
PRIORITY_ORDER = {"emergency": 0, "high": 1, "normal": 2, "low": 3}


def conflict(msg: str):
    raise HTTPException(status.HTTP_409_CONFLICT, msg)


def unprocessable(msg: str):
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, msg)


def load_request(db: Session, rid: int, ctx: Ctx) -> MaintenanceRequest:
    r = db.scalar(select(MaintenanceRequest).where(MaintenanceRequest.id == rid, MaintenanceRequest.org_id == ctx.org_id)
                  .options(*REQ_LOAD).execution_options(populate_existing=True))
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    assert_allowed(db, ctx, r, "Request")
    return r


def detail(db: Session, r: MaintenanceRequest, ctx: Ctx) -> dict:
    out = s.request_out(r, detail=True, pii=ctx.can("tenant.pii"))
    events = db.scalars(select(RequestEvent).where(RequestEvent.request_id == r.id, RequestEvent.org_id == ctx.org_id)
                        .options(selectinload(RequestEvent.actor)).order_by(RequestEvent.id)).all()
    out["timeline"] = [s.timeline_out(e) for e in events]
    return out


def _settings(db: Session, ctx: Ctx) -> OrganizationSettings:
    return org_of(db, ctx).settings


# ---------------------------------------------------------------- list / create / read / edit
@router.get("/requests")
def list_requests(q: Optional[str] = None, status_: Optional[str] = Query(None, alias="status"),
                  priority: Optional[str] = None, category: Optional[str] = None, property_id: Optional[int] = None,
                  unit_id: Optional[int] = None, tenant_id: Optional[int] = None, overdue: Optional[bool] = None,
                  assigned_staff_id: Optional[int] = None, vendor_id: Optional[int] = None,
                  date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
                  sort: str = Query("newest", pattern="^(newest|oldest|priority|due)$"),
                  pp: PageParams = Depends(), ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    stmt = (select(MaintenanceRequest).where(MaintenanceRequest.org_id == ctx.org_id)
            .join(Unit, MaintenanceRequest.unit_id == Unit.id)
            .outerjoin(Tenant, MaintenanceRequest.tenant_id == Tenant.id))
    stmt = narrow(stmt, db, ctx, property_clause, Unit.property_id)
    if q:
        lk = like(q)
        conds = [func.lower(MaintenanceRequest.title).like(lk, escape="\\"),
                 func.lower(MaintenanceRequest.description).like(lk, escape="\\"),
                 func.lower(Tenant.full_name).like(lk, escape="\\"),
                 func.lower(Unit.unit_number).like(lk, escape="\\")]
        if q.strip().isdigit() and len(q.strip()) < 10:
            conds.append(MaintenanceRequest.id == int(q.strip()))
        stmt = stmt.where(or_(*conds))
    if status_:
        stmt = stmt.where(MaintenanceRequest.status.in_(status_.split(",")))
    if priority:
        stmt = stmt.where(MaintenanceRequest.priority == priority)
    if category:
        stmt = stmt.where(MaintenanceRequest.category == category)
    if property_id:
        stmt = stmt.where(Unit.property_id == property_id)
    if unit_id:
        stmt = stmt.where(MaintenanceRequest.unit_id == unit_id)
    if tenant_id:
        stmt = stmt.where(MaintenanceRequest.tenant_id == tenant_id)
    if assigned_staff_id:
        stmt = stmt.where(MaintenanceRequest.assigned_staff_id == assigned_staff_id)
    if vendor_id:
        stmt = stmt.where(MaintenanceRequest.id.in_(select(WorkOrder.request_id).where(
            WorkOrder.vendor_id == vendor_id, WorkOrder.status != "cancelled")))
    if date_from:
        stmt = stmt.where(MaintenanceRequest.created_at >= date_from)
    if date_to:
        stmt = stmt.where(MaintenanceRequest.created_at <= date_to)
    if overdue:
        stmt = stmt.where(MaintenanceRequest.due_date < utcnow(), MaintenanceRequest.status.in_(wf.OPEN_FOR_OVERDUE))
    order = {"newest": [MaintenanceRequest.created_at.desc(), MaintenanceRequest.id.desc()],
             "oldest": [MaintenanceRequest.created_at.asc(), MaintenanceRequest.id.asc()],
             "due": [MaintenanceRequest.due_date.asc().nulls_last(), MaintenanceRequest.id.desc()],
             "priority": [case(PRIORITY_ORDER, value=MaintenanceRequest.priority, else_=9).asc(),
                          MaintenanceRequest.created_at.desc()]}[sort]
    total, rows = paginate(db, stmt.order_by(*order), pp, REQ_LOAD)
    pii = ctx.can("tenant.pii")
    return page_out([s.request_out(r, pii=pii) for r in rows], total, pp)


@router.post("/requests", status_code=201)
def create_request(body: s.RequestIn, ctx: Ctx = Depends(require("request.write")), db: Session = Depends(get_db)):
    unit = get_owned(db, Unit, body.unit_id, ctx, "Unit")
    if unit.archived_at:
        conflict("That unit is archived")
    if body.tenant_id is not None:
        tenant = get_owned(db, Tenant, body.tenant_id, ctx, "Tenant")
        if tenant.unit_id != unit.id:
            unprocessable("That tenant is not registered to this unit")
    r = MaintenanceRequest(org_id=ctx.org_id, created_by_id=ctx.user.id, status="new", **body.model_dump())
    db.add(r)
    db.flush()
    wf.add_event(db, ctx, r, "created", f"Request logged via {body.source}", None, "new")
    log(db, ctx, "request.created", "request", r.id, f"Logged request '{r.title}' for unit {unit.unit_number}")
    db.commit()
    return detail(db, load_request(db, r.id, ctx), ctx)


@router.get("/requests/{rid}")
def get_request(rid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    return detail(db, load_request(db, rid, ctx), ctx)


@router.put("/requests/{rid}")
def update_request(rid: int, body: s.RequestUpdateIn, ctx: Ctx = Depends(require("request.write")),
                   db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    data = body.model_dump(exclude_unset=True)
    content_fields = {"title", "description", "entry_permission", "tenant_id"} & set(data)
    if content_fields and r.status not in ("new", "under_review"):
        conflict("The request text can only be edited before it is approved. Add an internal note instead")
    if r.status in ("closed", "cancelled", "verified"):
        conflict("This request is closed and can no longer be changed")
    if data.get("tenant_id") is not None:
        t = get_owned(db, Tenant, data["tenant_id"], ctx, "Tenant")
        if t.unit_id != r.unit_id:
            unprocessable("That tenant is not registered to this unit")
    if data.get("assigned_staff_id") is not None:
        mem = db.scalar(select(Membership).where(Membership.user_id == data["assigned_staff_id"],
                                                 Membership.org_id == ctx.org_id, Membership.status == "active"))
        if mem is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Staff member not found")
    changed = []
    for k, v in data.items():
        if getattr(r, k) != v:
            changed.append(k)
            setattr(r, k, v)
    if "description" in changed or "title" in changed:
        r.ai_status, r.ai_result, r.ai_error = "not_run", None, None  # the old suggestion no longer matches the text
        r.ai_provider = r.ai_model = r.ai_ran_at = None
    if changed:
        wf.add_event(db, ctx, r, "note", "Edited: " + ", ".join(c.replace("_", " ") for c in changed))
    log(db, ctx, "request.updated", "request", r.id, f"Edited request '{r.title}' ({', '.join(changed) or 'no changes'})")
    db.commit()
    return detail(db, load_request(db, rid, ctx), ctx)


# ---------------------------------------------------------------- review workflow
@router.post("/requests/{rid}/start-review")
def start_review(rid: int, ctx: Ctx = Depends(require("request.review")), db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    if r.status != "new":
        conflict("Only a new request can be moved to review")
    wf.set_request_status(db, ctx, r, "under_review")
    log(db, ctx, "request.under_review", "request", r.id, f"Started review of '{r.title}'")
    db.commit()
    return detail(db, load_request(db, rid, ctx), ctx)


@router.post("/requests/{rid}/classify")
def classify_request(rid: int, ctx: Ctx = Depends(require("request.review")), db: Session = Depends(get_db),
                     _rl=Depends(ratelimit.limiter("ai", "AI_RATE_LIMIT_PER_MINUTE"))):
    r = load_request(db, rid, ctx)
    if r.status not in ("new", "under_review"):
        conflict("AI can only run on requests that are still awaiting review")
    if not features.enabled(db, ctx.org_id, "classification"):
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "switched_off", "message": "AI classification is switched off for this organization. Classify by hand, or switch it on in the AI Control Center."})
    p = r.unit.property
    context = f"{p.name}, {p.city} {p.region}; unit {r.unit.unit_number}"
    try:
        outcome = ai.classify(r.title, r.description, context)
    except ai.AIError as e:
        if e.code == "not_configured":
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {"code": e.code, "message": e.message})
        r.ai_status, r.ai_error, r.ai_ran_at = "failed", e.message, utcnow()
        wf.add_event(db, ctx, r, "ai", f"AI classification failed: {e.message}")
        log(db, ctx, "request.ai_failed", "request", r.id, f"AI classification failed: {e.code}")
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, {"code": e.code, "message": e.message})
    res = outcome.result
    r.ai_status, r.ai_error, r.ai_ran_at = "succeeded", None, utcnow()
    r.ai_provider, r.ai_model, r.ai_result = outcome.provider, outcome.model, res.model_dump()
    tag = "TEST STUB" if outcome.provider == "stub" else "AI"
    wf.add_event(db, ctx, r, "ai", f"{tag} suggested {res.category} / {res.suggested_priority}"
                 + (" (flagged: " + res.flag_explanation + ")" if res.flagged else ""))
    if r.status == "new":
        wf.set_request_status(db, ctx, r, "under_review")
    log(db, ctx, "request.ai_classified", "request", r.id,
        f"{tag} suggested {res.category} / {res.suggested_priority} for '{r.title}'")
    db.commit()
    return detail(db, load_request(db, rid, ctx), ctx)


def _needs_downgrade_note(r: MaintenanceRequest, chosen: str) -> bool:
    """A person may overrule the AI, but lowering an urgent/safety-flagged request needs a written reason."""
    ai_res = r.ai_result if r.ai_status == "succeeded" else None
    flagged_urgent = bool(ai_res and (ai_res.get("suggested_priority") == "emergency" or ai_res.get("safety_concern")))
    return flagged_urgent and chosen != "emergency"


@router.post("/requests/{rid}/review")
def review_request(rid: int, body: s.ReviewIn, ctx: Ctx = Depends(require("request.review")), db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    if r.status not in ("new", "under_review"):
        conflict("This request has already been reviewed")
    suggestion = r.ai_result if r.ai_status == "succeeded" else None
    category = body.category or (suggestion or {}).get("category")
    priority = body.priority or (suggestion or {}).get("suggested_priority")
    if not category or not priority:
        unprocessable("Choose a category and priority before approving")
    if _needs_downgrade_note(r, priority) and len(body.note) < 10:
        unprocessable("note: The AI flagged this request as urgent or a safety concern. "
                      "Explain in the review note (at least 10 characters) why you are setting a lower priority")
    now = utcnow()
    r.category, r.priority, r.reviewed_by_id, r.reviewed_at, r.review_note = category, priority, ctx.user.id, now, body.note
    r.ai_overridden = None if suggestion is None else (
        category != suggestion["category"] or priority != suggestion["suggested_priority"])
    if r.due_date is None:
        r.due_date = wf.due_date_for(_settings(db, ctx), priority, now)
    wf.set_request_status(db, ctx, r, "approved", f"Approved as {category.replace('_', ' ')} / {priority}"
                          + (f". {body.note}" if body.note else ""))
    wf.add_event(db, ctx, r, "review", f"Reviewed by {ctx.user.name}: {category} / {priority}"
                 + (" (changed the AI suggestion)" if r.ai_overridden else ""))
    log(db, ctx, "request.approved", "request", r.id, f"Approved request '{r.title}' as {category} / {priority}")
    if priority == "emergency":
        notify_capability(db, ctx.org_id, "workorder.manage", "emergency", f"Emergency: {r.title}",
                          f"{r.unit.property.name} unit {r.unit.unit_number} is approved as an emergency.",
                          f"/requests/{r.id}", exclude_user_id=ctx.user.id, dedupe_key=f"emergency:{r.id}",
                          property_id=r.unit.property_id)
    db.commit()
    return detail(db, load_request(db, rid, ctx), ctx)


@router.post("/requests/{rid}/cancel")
def cancel_request(rid: int, body: s.CancelIn, ctx: Ctx = Depends(require("request.review")), db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    active = [w for w in r.work_orders if w.status in wf.ACTIVE_WO]
    if r.status in ("closed", "cancelled", "verified", "completed") or active:
        conflict("This request cannot be cancelled in its current state. Cancel its active work order first")
    r.cancel_reason = body.reason
    wf.set_request_status(db, ctx, r, "cancelled", body.reason)
    log(db, ctx, "request.cancelled", "request", r.id, f"Cancelled request '{r.title}': {body.reason}")
    db.commit()
    return detail(db, load_request(db, rid, ctx), ctx)


@router.post("/requests/{rid}/notes", status_code=201)
def add_note(rid: int, body: s.NoteIn, ctx: Ctx = Depends(require("request.write")), db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    wf.add_event(db, ctx, r, "note", body.body)
    log(db, ctx, "request.note", "request", r.id, f"Added an internal note to '{r.title}'")
    db.commit()
    return detail(db, load_request(db, rid, ctx), ctx)


@router.post("/requests/{rid}/priority")
def change_priority(rid: int, body: s.PriorityIn, ctx: Ctx = Depends(require("request.review")), db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    if r.status in ("new", "under_review"):
        unprocessable("Set the priority in the review form before approving")
    if r.status in ("closed", "cancelled", "verified", "completed"):
        conflict("This request is finished; its priority can no longer change")
    if r.priority == body.priority:
        return detail(db, r, ctx)
    if (r.priority == "emergency" or _needs_downgrade_note(r, body.priority)) and body.priority != "emergency" and len(body.note) < 10:
        unprocessable("note: Explain (at least 10 characters) why this urgent request is being given a lower priority")
    old = r.priority
    r.priority = body.priority
    if PRIORITY_ORDER[body.priority] < PRIORITY_ORDER.get(old or "low", 9):  # more urgent: tighten the due date
        new_due = wf.due_date_for(_settings(db, ctx), body.priority)
        if r.due_date is None or new_due < r.due_date:
            r.due_date = new_due
    wf.add_event(db, ctx, r, "priority", f"Priority changed {old} -> {body.priority}" + (f". {body.note}" if body.note else ""))
    log(db, ctx, "request.priority", "request", r.id, f"Priority of '{r.title}' changed {old} -> {body.priority}")
    if body.priority == "emergency":
        notify_capability(db, ctx.org_id, "workorder.manage", "emergency", f"Emergency: {r.title}",
                          f"Priority raised to emergency by {ctx.user.name}.", f"/requests/{r.id}",
                          exclude_user_id=ctx.user.id, dedupe_key=f"emergency:{r.id}", property_id=r.unit.property_id)
    db.commit()
    return detail(db, load_request(db, rid, ctx), ctx)


@router.post("/requests/{rid}/close")
def close_request(rid: int, body: s.CloseIn, ctx: Ctx = Depends(require("request.close")), db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    if r.status != "verified":
        conflict("A request can only be closed after its completed work has been verified")
    if body.resolution_notes:
        r.resolution_notes = body.resolution_notes
    wf.set_request_status(db, ctx, r, "closed", body.resolution_notes)
    log(db, ctx, "request.closed", "request", r.id, f"Closed request '{r.title}'")
    db.commit()
    return detail(db, load_request(db, rid, ctx), ctx)
