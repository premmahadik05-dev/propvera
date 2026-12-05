"""Dashboard metrics. Every number is computed from recorded data; empty data gives zeros, not placeholders."""
from __future__ import annotations

from collections import Counter
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..deps import Ctx, require
from .. import schemas as s
from ..scope import is_restricted, narrow, property_clause
from ..models import (ActivityLog, Approval, MaintenanceRequest, Unit, Vendor, WorkOrder, utcnow)
from ..services import workflow as wf

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def dashboard(property_id: Optional[int] = None, days: int = Query(30, ge=1, le=365),
              ctx: Ctx = Depends(require("reports.view")), db: Session = Depends(get_db)):
    now = utcnow()
    since = now - timedelta(days=days)
    rq = (select(MaintenanceRequest).join(Unit, MaintenanceRequest.unit_id == Unit.id)
          .where(MaintenanceRequest.org_id == ctx.org_id)
          .options(selectinload(MaintenanceRequest.unit).selectinload(Unit.property),
                   selectinload(MaintenanceRequest.tenant), selectinload(MaintenanceRequest.assigned_staff),
                   selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor)))
    rq = narrow(rq, db, ctx, property_clause, Unit.property_id)
    if property_id:
        rq = rq.where(Unit.property_id == property_id)
    reqs = db.scalars(rq).unique().all()
    open_reqs = [r for r in reqs if r.status in wf.OPEN_FOR_OVERDUE or r.status in ("completed",)]
    overdue = [r for r in reqs if wf.is_overdue(r, now)]
    emergencies = [r for r in reqs if r.priority == "emergency" and r.status in wf.OPEN_FOR_OVERDUE]
    in_period = [r for r in reqs if r.created_at >= since]
    resolved = [r for r in reqs if r.closed_at and r.closed_at >= since or (r.verified_at and r.verified_at >= since)]
    hours = [((r.verified_at or r.closed_at) - r.created_at).total_seconds() / 3600
             for r in resolved if (r.verified_at or r.closed_at)]
    wo_q = select(WorkOrder).join(MaintenanceRequest, WorkOrder.request_id == MaintenanceRequest.id).join(
        Unit, MaintenanceRequest.unit_id == Unit.id).where(WorkOrder.org_id == ctx.org_id).options(
        selectinload(WorkOrder.vendor))
    wo_q = narrow(wo_q, db, ctx, property_clause, Unit.property_id)
    if property_id:
        wo_q = wo_q.where(Unit.property_id == property_id)
    wos = db.scalars(wo_q).all()
    pending_approvals = len([w for w in wos if w.status == "pending_approval"]) if is_restricted(db, ctx) else (
        db.scalar(select(func.count()).select_from(Approval).where(
            Approval.org_id == ctx.org_id, Approval.status == "pending")) or 0)
    uq = select(Unit.occupancy_status, func.count()).where(Unit.org_id == ctx.org_id, Unit.archived_at.is_(None))
    uq = narrow(uq, db, ctx, property_clause, Unit.property_id)
    if property_id:
        uq = uq.where(Unit.property_id == property_id)
    occ = dict(db.execute(uq.group_by(Unit.occupancy_status)).all())
    vendors: dict[int, dict] = {}
    for w in wos:
        if not w.vendor:
            continue
        v = vendors.setdefault(w.vendor.id, {"id": w.vendor.id, "name": w.vendor.name, "active": 0, "completed": 0})
        if w.status in ("assigned", "scheduled", "in_progress", "waiting_for_parts"):
            v["active"] += 1
        if w.status in ("completed", "verified") and w.completed_at and w.completed_at >= since:
            v["completed"] += 1
    per_day = Counter(r.created_at.date().isoformat() for r in in_period)
    trend = [{"date": (since + timedelta(days=i + 1)).date().isoformat(),
              "count": per_day.get((since + timedelta(days=i + 1)).date().isoformat(), 0)} for i in range(min(days, 90))] \
        if days <= 90 else [{"date": d, "count": c} for d, c in sorted(per_day.items())]
    alerts = []
    for r in emergencies[:5]:
        alerts.append({"kind": "emergency", "title": r.title, "detail": f"{r.unit.property.name} unit {r.unit.unit_number}",
                       "link": f"/requests/{r.id}"})
    for r in overdue[:5]:
        if r.priority != "emergency":
            alerts.append({"kind": "overdue", "title": r.title, "detail": f"Due {r.due_date:%b %d}, {wf.label(r.status)}",
                           "link": f"/requests/{r.id}"})
    flagged = [r for r in reqs if r.status in ("new", "under_review") and r.ai_result
               and (r.ai_result.get("safety_concern") or r.ai_result.get("flagged"))]
    for r in flagged[:5]:
        alerts.append({"kind": "ai_flag", "title": r.title, "detail": "AI flagged this for careful review",
                       "link": f"/requests/{r.id}"})
    # the audit feed is organization-wide and not property-tagged, so property-restricted members do not get it
    recent = [] if is_restricted(db, ctx) else db.scalars(select(ActivityLog).where(ActivityLog.org_id == ctx.org_id).options(
        selectinload(ActivityLog.actor)).order_by(ActivityLog.id.desc()).limit(8)).all()
    return {
        "period_days": days,
        "totals": {
            "open_requests": len(open_reqs), "awaiting_review": sum(r.status in ("new", "under_review") for r in reqs),
            "overdue": len(overdue), "emergencies": len(emergencies), "pending_approvals": pending_approvals,
            "active_work_orders": sum(w.status in ("open", "assigned", "scheduled", "in_progress", "waiting_for_parts",
                                                   "pending_approval") for w in wos),
            "awaiting_verification": sum(w.status == "completed" for w in wos),
            "created_in_period": len(in_period), "resolved_in_period": len(resolved),
            "avg_resolution_hours": round(sum(hours) / len(hours), 1) if hours else None,
        },
        "by_status": dict(Counter(r.status for r in reqs)),
        "by_priority": dict(Counter(r.priority or "unassigned" for r in open_reqs)),
        "by_category": dict(Counter(r.category or "uncategorized" for r in open_reqs)),
        "occupancy": {"occupied": occ.get("occupied", 0), "vacant": occ.get("vacant", 0),
                      "unavailable": occ.get("unavailable", 0), "total": sum(occ.values())},
        "vendor_activity": sorted(vendors.values(), key=lambda v: (-v["active"], -v["completed"]))[:6],
        "trend": trend, "alerts": alerts,
        "recent_activity": [s.activity_out(a) for a in recent],
    }
