"""Evidence-based completion and the human verification queue."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import schemas as s
from ..common import PageParams, page_out, paginate
from ..db import get_db
from ..deps import Ctx, log, org_of, require
from ..models import MaintenanceRequest, Unit, WorkOrder, WorkOrderEvent, utcnow
from ..scope import narrow, property_clause
from ..services import verification as ver
from ..services import workflow as wf
from ..services.notify import notify_capability
from .workorders import WO_LOAD, _wo_clause, load_wo, move, wo_event

router = APIRouter(prefix="/api", tags=["verification"])
VERIFY_KINDS = ("report_submitted", "info_requested", "info_provided", "verified", "verification_rejected", "reopened")


def _conflict(msg: str):
    raise HTTPException(status.HTTP_409_CONFLICT, msg)


def _item(db: Session, w: WorkOrder, policy: dict, now) -> dict:
    chk = ver.checks(db, w, policy)
    return {**s.work_order_out(w), "completed_by_id": w.completed_by_id,
            "waiting_hours": round((now - w.completed_at).total_seconds() / 3600, 1) if w.completed_at else None,
            "info_requested_at": w.info_requested_at, "info_request_note": w.info_request_note,
            "checks_met": sum(i["met"] for i in chk["items"]), "checks_total": len(chk["items"]),
            "required_failed": chk["required_failed"], "flags": chk["flags"], "photo_count": chk["photo_count"]}


@router.get("/verification/queue")
def queue(view: Literal["awaiting", "info_requested", "recent"] = "awaiting", property_id: Optional[int] = None,
          vendor_id: Optional[int] = None, pp: PageParams = Depends(),
          ctx: Ctx = Depends(require("workorder.verify")), db: Session = Depends(get_db)):
    """Completed work waiting for a person. 'recent' lists work verified or sent back lately."""
    now = utcnow()
    policy = ver.policy_of(org_of(db, ctx).settings)
    base = (select(WorkOrder).where(WorkOrder.org_id == ctx.org_id)
            .join(MaintenanceRequest, WorkOrder.request_id == MaintenanceRequest.id)
            .join(Unit, MaintenanceRequest.unit_id == Unit.id))
    base = narrow(base, db, ctx, property_clause, Unit.property_id)
    if property_id:
        base = base.where(Unit.property_id == property_id)
    if vendor_id:
        base = base.where(WorkOrder.vendor_id == vendor_id)
    counts = {}
    for key, cond in (("awaiting", (WorkOrder.status == "completed", WorkOrder.info_requested_at.is_(None))),
                      ("info_requested", (WorkOrder.status == "completed", WorkOrder.info_requested_at.is_not(None)))):
        counts[key] = len(db.scalars(base.with_only_columns(WorkOrder.id).where(*cond)).all())
    if view == "recent":
        stmt = base.where(WorkOrder.verified_at.is_not(None)).order_by(WorkOrder.verified_at.desc())
    elif view == "info_requested":
        stmt = base.where(WorkOrder.status == "completed", WorkOrder.info_requested_at.is_not(None)).order_by(WorkOrder.completed_at)
    else:
        stmt = base.where(WorkOrder.status == "completed", WorkOrder.info_requested_at.is_(None)).order_by(WorkOrder.completed_at)
    total, rows = paginate(db, stmt, pp, WO_LOAD)
    out = page_out([_item(db, w, policy, now) for w in rows], total, pp)
    out["counts"] = counts
    out["policy"] = policy
    return out


@router.get("/work-orders/{wid}/verification")
def verification_detail(wid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    w = load_wo(db, wid, ctx)
    policy = ver.policy_of(org_of(db, ctx).settings)
    chk = ver.checks(db, w, policy, verifier_id=ctx.user.id)
    files = ver.evidence_files(db, w)
    hist = [e for e in w.events if e.kind in VERIFY_KINDS or e.to_status in ("completed", "verified")]
    return {
        "work_order": s.work_order_out(w, detail=True, pii=ctx.can("tenant.pii")),
        "checks": chk, "comparison": ver.compare(w),
        "evidence": [s.attachment_out(a) for a in files],
        "history": [s.event_out(e) for e in hist],
        "completed_by_name": next((e.actor.name for e in reversed(w.events) if e.to_status == "completed" and e.kind == "status"), None),
        "can_verify": ctx.can("workorder.verify") and w.status == "completed",
        "snapshot": w.verification_snapshot or {},
        "limits": ["Checks are rules over recorded data. They do not prove the work was done well.",
                   "No AI is used for these checks. A person decides to approve, reject or request more information."],
    }


@router.post("/work-orders/{wid}/completion-report")
def submit_report(wid: int, body: s.CompletionReportIn, ctx: Ctx = Depends(require("workorder.manage")),
                  db: Session = Depends(get_db)):
    w = load_wo(db, wid, ctx)
    if w.status not in ("in_progress", "completed"):
        _conflict("A completion report can be recorded while work is in progress or completed")
    if w.status == "verified":
        _conflict("Verified work cannot be changed. Reopen it first")
    w.completion_report = {**body.model_dump(), "submitted_by_id": ctx.user.id, "submitted_at": utcnow().isoformat()}
    wo_event(db, ctx, w, w.status, w.status, f"Completion report recorded by {body.performed_by}", "report_submitted")
    log(db, ctx, "workorder.report_submitted", "work_order", w.id, f"Recorded completion report on work order #{w.id}")
    db.commit()
    return verification_detail(wid, ctx, db)


@router.post("/work-orders/{wid}/provide-info")
def provide_info(wid: int, body: s.ProvideInfoIn, ctx: Ctx = Depends(require("workorder.manage")),
                 db: Session = Depends(get_db)):
    w = load_wo(db, wid, ctx)
    if w.status != "completed" or not w.info_requested_at:
        _conflict("No information request is open on this work order")
    w.info_requested_at, w.info_request_note = None, ""
    wo_event(db, ctx, w, "completed", "completed", f"Information provided: {body.note}", "info_provided")
    log(db, ctx, "workorder.info_provided", "work_order", w.id, f"Provided requested information on work order #{w.id}")
    notify_capability(db, ctx.org_id, "workorder.verify", "info", "Requested information provided",
                      f"'{w.request.title}' is ready to verify again.", "/verification", exclude_user_id=ctx.user.id,
                      dedupe_key=f"verify-info-back:{w.id}:{utcnow():%Y%m%d%H%M%S}", property_id=w.request.unit.property_id)
    db.commit()
    return verification_detail(wid, ctx, db)


@router.post("/work-orders/{wid}/reopen")
def reopen(wid: int, body: s.ReopenIn, ctx: Ctx = Depends(require("workorder.verify")), db: Session = Depends(get_db)):
    """Verified work turned out not to be fixed: reopen it. The earlier verification stays in the history."""
    w = load_wo(db, wid, ctx)
    if w.status != "verified":
        _conflict("Only verified work can be reopened")
    prev = f"previously verified {w.verified_at:%Y-%m-%d %H:%M} UTC"
    w.verified_at = w.verified_by_id = None
    w.verification_note = ""
    w.completed_at = None
    w.reopen_count = (w.reopen_count or 0) + 1
    req = w.request
    if req.status in ("closed", "verified"):
        req.closed_at = None
        req.verified_at = None
        req.completed_at = None
    move(db, ctx, w, "in_progress", f"Reopened ({prev}): {body.reason}", "reopened")
    log(db, ctx, "workorder.reopened", "work_order", w.id, f"Reopened work order #{w.id} ({prev})")
    notify_capability(db, ctx.org_id, "workorder.manage", "info", "Work order reopened",
                      f"'{req.title}': {body.reason}", f"/work-orders/{w.id}", exclude_user_id=ctx.user.id,
                      dedupe_key=f"reopen:{w.id}:{w.reopen_count}", property_id=req.unit.property_id)
    db.commit()
    return verification_detail(wid, ctx, db)
