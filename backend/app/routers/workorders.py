"""Work orders, vendor assignment, spend approvals and completion verification."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import schemas as s
from ..common import PageParams, like, page_out, paginate
from ..db import get_db
from ..deps import Ctx, get_owned, log, org_of, require
from ..scope import assert_allowed, narrow, property_clause, scope_of


def _wo_clause(db, ctx, col):
    sc = scope_of(db, ctx)
    if sc is None:
        return None
    return col.in_(select(WorkOrder.id).join(MaintenanceRequest, WorkOrder.request_id == MaintenanceRequest.id)
                   .join(Unit, MaintenanceRequest.unit_id == Unit.id).where(Unit.property_id.in_(sc)))
from ..models import Approval, MaintenanceRequest, Unit, Vendor, WorkOrder, WorkOrderEvent, utcnow
from ..services import verification as ver
from ..services import workflow as wf
from ..services.notify import notify_capability, notify_user

router = APIRouter(prefix="/api", tags=["work-orders"])

WO_LOAD = (selectinload(WorkOrder.request).selectinload(MaintenanceRequest.unit).selectinload(Unit.property),
           selectinload(WorkOrder.request).selectinload(MaintenanceRequest.tenant),
           selectinload(WorkOrder.vendor), selectinload(WorkOrder.verified_by),
           selectinload(WorkOrder.events).selectinload(WorkOrderEvent.actor))
APPROVAL_LOAD = (selectinload(Approval.work_order).selectinload(WorkOrder.request)
                 .selectinload(MaintenanceRequest.unit).selectinload(Unit.property),
                 selectinload(Approval.requested_by), selectinload(Approval.decided_by))


def conflict(msg: str):
    raise HTTPException(status.HTTP_409_CONFLICT, msg)


def load_wo(db: Session, wid: int, ctx: Ctx) -> WorkOrder:
    w = db.scalar(select(WorkOrder).where(WorkOrder.id == wid, WorkOrder.org_id == ctx.org_id).options(*WO_LOAD)
                  .execution_options(populate_existing=True))
    if w is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Work order not found")
    assert_allowed(db, ctx, w, "Work order")
    return w


def out(db: Session, w: WorkOrder, ctx: Ctx) -> dict:
    d = s.work_order_out(w, detail=True, pii=ctx.can("tenant.pii"))
    ap = db.scalar(select(Approval).where(Approval.work_order_id == w.id, Approval.org_id == ctx.org_id,
                                          Approval.status == "pending"))
    d["pending_approval_id"] = ap.id if ap else None
    return d


def wo_event(db: Session, ctx: Ctx, w: WorkOrder, old: Optional[str], new: str, note: str = "", kind: str = "status") -> None:
    db.add(WorkOrderEvent(org_id=w.org_id, work_order_id=w.id, from_status=old, to_status=new, note=note,
                          actor_id=ctx.user.id, kind=kind))


def move(db: Session, ctx: Ctx, w: WorkOrder, new: str, note: str = "", kind: str = "status") -> None:
    old = w.status
    w.status = new
    wo_event(db, ctx, w, old, new, note, kind)
    wf.sync_from_work_order(db, ctx, w.request, w, note)


# ---------------------------------------------------------------- list / read
@router.get("/work-orders")
def list_work_orders(q: Optional[str] = None, status_: Optional[str] = Query(None, alias="status"),
                     vendor_id: Optional[int] = None, property_id: Optional[int] = None,
                     request_id: Optional[int] = None, pp: PageParams = Depends(),
                     ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    stmt = (select(WorkOrder).where(WorkOrder.org_id == ctx.org_id)
            .join(MaintenanceRequest, WorkOrder.request_id == MaintenanceRequest.id)
            .join(Unit, MaintenanceRequest.unit_id == Unit.id))
    stmt = narrow(stmt, db, ctx, property_clause, Unit.property_id)
    if q:
        lk = like(q)
        stmt = stmt.where(or_(func.lower(MaintenanceRequest.title).like(lk, escape="\\"),
                              func.lower(Unit.unit_number).like(lk, escape="\\")))
    if status_:
        stmt = stmt.where(WorkOrder.status.in_(status_.split(",")))
    if vendor_id:
        stmt = stmt.where(WorkOrder.vendor_id == vendor_id)
    if property_id:
        stmt = stmt.where(Unit.property_id == property_id)
    if request_id:
        stmt = stmt.where(WorkOrder.request_id == request_id)
    total, rows = paginate(db, stmt.order_by(WorkOrder.id.desc()), pp, WO_LOAD)
    return page_out([s.work_order_out(w) for w in rows], total, pp)


@router.get("/work-orders/{wid}")
def get_work_order(wid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    return out(db, load_wo(db, wid, ctx), ctx)


# ---------------------------------------------------------------- create / assign
@router.post("/requests/{rid}/work-orders", status_code=201)
def create_work_order(rid: int, body: s.WorkOrderIn, ctx: Ctx = Depends(require("workorder.manage")),
                      db: Session = Depends(get_db)):
    r = get_owned(db, MaintenanceRequest, rid, ctx, "Request")
    if r.status != "approved":
        conflict("A work order can only be raised for an approved request that has none in progress")
    if db.scalar(select(WorkOrder.id).where(WorkOrder.request_id == r.id, WorkOrder.status.in_(wf.ACTIVE_WO))):
        conflict("This request already has an active work order")
    w = WorkOrder(org_id=ctx.org_id, request_id=r.id, status="open", instructions=body.instructions,
                  estimated_cost_cents=body.estimated_cost_cents, created_by_id=ctx.user.id)
    db.add(w)
    db.flush()
    wo_event(db, ctx, w, None, "open", "Work order created")
    wf.add_event(db, ctx, r, "work_order", f"Work order #{w.id} created")
    log(db, ctx, "workorder.created", "work_order", w.id, f"Created work order #{w.id} for '{r.title}'")
    db.commit()
    return out(db, load_wo(db, w.id, ctx), ctx)


@router.post("/work-orders/{wid}/assign")
def assign_vendor(wid: int, body: s.AssignIn, ctx: Ctx = Depends(require("workorder.manage")),
                  db: Session = Depends(get_db)):
    w = load_wo(db, wid, ctx)
    if w.status not in ("open", "assigned"):
        conflict("A vendor can only be assigned while the work order is open or assigned but not started")
    v = get_owned(db, Vendor, body.vendor_id, ctx, "Vendor")
    if v.archived_at or not v.is_active:
        conflict("That vendor is inactive or archived")
    threshold = org_of(db, ctx).settings.approval_threshold_cents
    payload = {"vendor_id": v.id, "vendor_name": v.name, "estimated_cost_cents": body.estimated_cost_cents,
               "scheduled_for": body.scheduled_for.isoformat() if body.scheduled_for else None, "note": body.note,
               "threshold_cents": threshold}
    w.estimated_cost_cents = body.estimated_cost_cents
    if body.estimated_cost_cents >= threshold:
        ap = Approval(org_id=ctx.org_id, kind="vendor_assignment", work_order_id=w.id, payload=payload,
                      reason=f"Estimated cost ${body.estimated_cost_cents / 100:,.2f} is at or above the "
                             f"${threshold / 100:,.2f} approval threshold",
                      requested_by_id=ctx.user.id)
        db.add(ap)
        w.vendor_id = None
        move(db, ctx, w, "pending_approval", f"Assignment to {v.name} awaits approval")
        db.flush()
        log(db, ctx, "approval.requested", "approval", ap.id,
            f"Requested approval to assign {v.name} to work order #{w.id} (${body.estimated_cost_cents / 100:,.2f})")
        notify_capability(db, ctx.org_id, "spend.approve", "approval", "Approval needed",
                          f"{v.name} for '{w.request.title}' (${body.estimated_cost_cents / 100:,.2f})",
                          "/approvals", exclude_user_id=ctx.user.id, dedupe_key=f"approval:{ap.id}",
                          property_id=w.request.unit.property_id)
    else:
        w.vendor_id = v.id
        w.scheduled_for = body.scheduled_for
        move(db, ctx, w, "assigned", f"Assigned to {v.name}" + (f". {body.note}" if body.note else ""))
        log(db, ctx, "workorder.assigned", "work_order", w.id, f"Assigned {v.name} to work order #{w.id}")
    db.commit()
    return out(db, load_wo(db, wid, ctx), ctx)


# ---------------------------------------------------------------- status
@router.post("/work-orders/{wid}/status")
def change_status(wid: int, body: s.StatusIn, ctx: Ctx = Depends(require("workorder.manage")),
                  db: Session = Depends(get_db)):
    w = load_wo(db, wid, ctx)
    if body.status not in wf.WO_TRANSITIONS.get(w.status, set()):
        conflict(f"A work order that is {wf.label(w.status)} cannot move to {wf.label(body.status)}")
    if body.status == "scheduled" and not (body.scheduled_for or w.scheduled_for):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "scheduled_for: Choose a scheduled date")
    if body.status == "completed" and not (body.completion_notes or w.completion_notes):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "completion_notes: Describe the work that was completed")
    if body.status == "cancelled" and not body.note:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "note: Give a reason for cancelling")
    if body.scheduled_for:
        w.scheduled_for = body.scheduled_for
    if body.work_description:
        w.work_description = body.work_description
    if body.status == "completed":
        w.completion_notes = body.completion_notes or w.completion_notes
        w.actual_cost_cents = body.actual_cost_cents if body.actual_cost_cents is not None else w.actual_cost_cents
        w.completed_at = utcnow()
        w.completed_by_id = ctx.user.id
        w.info_requested_at, w.info_request_note = None, ""
    move(db, ctx, w, body.status, body.note or body.completion_notes)
    log(db, ctx, f"workorder.{body.status}", "work_order", w.id,
        f"Work order #{w.id} marked {wf.label(body.status)}")
    if body.status == "completed":
        notify_capability(db, ctx.org_id, "workorder.verify", "info", "Work ready to verify",
                          f"'{w.request.title}' was marked completed and is waiting for a person to verify it.",
                          "/verification", exclude_user_id=ctx.user.id, dedupe_key=f"verify-ready:{w.id}:{w.completed_at:%Y%m%d%H%M%S}",
                          property_id=w.request.unit.property_id)
    db.commit()
    return out(db, load_wo(db, wid, ctx), ctx)


@router.post("/work-orders/{wid}/verify")
def verify(wid: int, body: s.VerifyIn, ctx: Ctx = Depends(require("workorder.verify")), db: Session = Depends(get_db)):
    """A person decides on completed work: approve, reject (back to in progress) or request more information.

    Approval is blocked while the organization's verification policy requires evidence that is missing, unless the
    verifier gives an explicit override reason (audited). The evidence checks as the verifier saw them are stored.
    """
    w = load_wo(db, wid, ctx)
    if w.status != "completed":
        conflict("Only completed work can be verified")
    policy = ver.policy_of(org_of(db, ctx).settings)
    chk = ver.checks(db, w, policy, verifier_id=ctx.user.id)
    snapshot = {"at": utcnow().isoformat(), "by": ctx.user.id, "checks": {i["key"]: i["met"] for i in chk["items"]},
                "required_failed": chk["required_failed"], "flags": chk["flags"]}
    if body.decision == "reject":
        if len(body.note) < 5:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "note: Say what still needs to be fixed")
        w.completed_at = None
        w.info_requested_at, w.info_request_note = None, ""
        w.verification_snapshot = snapshot
        move(db, ctx, w, "in_progress", f"Verification rejected: {body.note}", "verification_rejected")
        log(db, ctx, "workorder.verification_rejected", "work_order", w.id, f"Sent work order #{w.id} back to in progress")
        if w.completed_by_id and w.completed_by_id != ctx.user.id:
            notify_user(db, ctx.org_id, w.completed_by_id, "info", "Completed work was sent back",
                        f"'{w.request.title}': {body.note}", f"/work-orders/{w.id}", dedupe_key=f"verify-reject:{w.id}:{utcnow():%Y%m%d%H%M%S}")
    elif body.decision == "request_info":
        if len(body.note) < 5:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "note: Say what information or evidence is missing")
        w.info_requested_at, w.info_request_note = utcnow(), body.note
        wo_event(db, ctx, w, "completed", "completed", f"More information requested: {body.note}", "info_requested")
        log(db, ctx, "workorder.info_requested", "work_order", w.id, f"Requested more information on work order #{w.id}")
        if w.completed_by_id and w.completed_by_id != ctx.user.id:
            notify_user(db, ctx.org_id, w.completed_by_id, "info", "More information requested",
                        f"'{w.request.title}': {body.note}", f"/work-orders/{w.id}", dedupe_key=f"verify-info:{w.id}:{utcnow():%Y%m%d%H%M%S}")
    else:
        if w.info_requested_at:
            conflict("More information was requested and has not been provided yet")
        overridden = False
        if chk["required_failed"]:
            if len(body.override_reason.strip()) < 10:
                raise HTTPException(status.HTTP_409_CONFLICT, detail={
                    "code": "evidence_required", "message": "Required evidence is missing: " + ", ".join(chk["required_failed"]) +
                    ". Request more information, or approve with an override reason (at least 10 characters).",
                    "required_failed": chk["required_failed"]})
            overridden = True
        snapshot["override_reason"] = body.override_reason.strip() if overridden else ""
        w.verification_snapshot = snapshot
        w.verified_by_id, w.verified_at, w.verification_note = ctx.user.id, utcnow(), body.note
        move(db, ctx, w, "verified", body.note + (f" [override: {body.override_reason.strip()}]" if overridden else ""), "verified")
        log(db, ctx, "workorder.verified", "work_order", w.id,
            f"Verified work order #{w.id}" + (f" with override (missing: {', '.join(chk['required_failed'])})" if overridden else ""))
    db.commit()
    return out(db, load_wo(db, wid, ctx), ctx)


# ---------------------------------------------------------------- approvals
@router.get("/approvals")
def list_approvals(status_: Optional[str] = Query(None, alias="status", pattern="^(pending|approved|rejected)$"),
                   pp: PageParams = Depends(), ctx: Ctx = Depends(require("records.view")),
                   db: Session = Depends(get_db)):
    stmt = select(Approval).where(Approval.org_id == ctx.org_id)
    stmt = narrow(stmt, db, ctx, _wo_clause, Approval.work_order_id)
    if status_:
        stmt = stmt.where(Approval.status == status_)
    total, rows = paginate(db, stmt.order_by(Approval.id.desc()), pp, APPROVAL_LOAD)
    return page_out([s.approval_out(a) for a in rows], total, pp)


@router.post("/approvals/{aid}/decide")
def decide(aid: int, body: s.DecisionIn, ctx: Ctx = Depends(require("spend.approve")), db: Session = Depends(get_db)):
    a = db.scalar(select(Approval).where(Approval.id == aid, Approval.org_id == ctx.org_id).options(*APPROVAL_LOAD)
                  .execution_options(populate_existing=True))
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval not found")
    assert_allowed(db, ctx, a, "Approval")
    if a.status != "pending":
        conflict("This approval has already been decided")
    if body.decision == "approve" and a.requested_by_id == ctx.user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot approve a spend you requested yourself")
    if body.decision == "reject" and len(body.note) < 5:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "note: Give a reason for rejecting")
    w = load_wo(db, a.work_order_id, ctx)
    p = a.payload
    a.status = "approved" if body.decision == "approve" else "rejected"
    a.decided_by_id, a.decided_at, a.decision_note = ctx.user.id, utcnow(), body.note
    if body.decision == "approve":
        v = db.get(Vendor, p["vendor_id"])
        if v is None or v.org_id != ctx.org_id or v.archived_at or not v.is_active:
            conflict("The vendor on this approval is no longer available. Reject it and assign another vendor")
        w.vendor_id = v.id
        w.estimated_cost_cents = p["estimated_cost_cents"]
        if p.get("scheduled_for"):
            from datetime import datetime
            w.scheduled_for = datetime.fromisoformat(p["scheduled_for"])
        move(db, ctx, w, "assigned", f"Approved by {ctx.user.name}: {v.name}")
        log(db, ctx, "approval.approved", "approval", a.id, f"Approved assignment of {v.name} to work order #{w.id}")
    else:
        move(db, ctx, w, "open", f"Rejected by {ctx.user.name}: {body.note}")
        log(db, ctx, "approval.rejected", "approval", a.id, f"Rejected vendor assignment for work order #{w.id}")
    notify_user(db, ctx.org_id, a.requested_by_id, "approval",
                f"Assignment {a.status}", f"'{w.request.title}' - {body.note}".strip(" -"), f"/work-orders/{w.id}",
                dedupe_key=f"approval-decision:{a.id}")
    db.commit()
    a = db.scalar(select(Approval).where(Approval.id == aid).options(*APPROVAL_LOAD).execution_options(populate_existing=True))
    return s.approval_out(a)
