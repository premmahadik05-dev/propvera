"""Status rules for maintenance requests and work orders. One place so API, dashboard and reports agree."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from ..deps import Ctx
from ..models import MaintenanceRequest, OrganizationSettings, RequestEvent, WorkOrder, utcnow

# Work order status -> the request status that mirrors it
WO_TO_REQUEST = {
    "open": "approved",
    "pending_approval": "waiting_for_approval",
    "assigned": "assigned",
    "scheduled": "scheduled",
    "in_progress": "in_progress",
    "waiting_for_parts": "waiting_for_parts",
    "completed": "completed",
    "verified": "verified",
    "cancelled": "approved",  # the request stays open so a new work order can be raised
}

# Manual work order status changes (pending_approval only leaves via an approval decision;
# completed -> verified/in_progress only via the verification endpoint)
WO_TRANSITIONS = {
    "open": {"cancelled"},
    "pending_approval": set(),
    "assigned": {"scheduled", "in_progress", "waiting_for_parts", "cancelled"},
    "scheduled": {"in_progress", "waiting_for_parts", "cancelled"},
    "in_progress": {"waiting_for_parts", "completed", "cancelled"},
    "waiting_for_parts": {"scheduled", "in_progress", "cancelled"},
    "completed": set(),
    "verified": set(),
    "cancelled": set(),
}
ACTIVE_WO = ("open", "pending_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts", "completed")
OPEN_FOR_OVERDUE = ("new", "under_review", "approved", "assigned", "scheduled", "in_progress", "waiting_for_parts",
                    "waiting_for_approval")


def label(s: str) -> str:
    return s.replace("_", " ")


def add_event(db: Session, ctx: Ctx | None, req: MaintenanceRequest, kind: str, body: str = "",
              from_status: Optional[str] = None, to_status: Optional[str] = None) -> None:
    db.add(RequestEvent(org_id=req.org_id, request_id=req.id, kind=kind, body=body, from_status=from_status,
                        to_status=to_status, actor_id=ctx.user.id if ctx else None))


def set_request_status(db: Session, ctx: Ctx, req: MaintenanceRequest, new: str, note: str = "") -> bool:
    if req.status == new:
        return False
    old = req.status
    req.status = new
    now = utcnow()
    if new == "completed":
        req.completed_at = now
    if new == "verified":
        req.verified_at = now
    if new == "closed":
        req.closed_at = now
    add_event(db, ctx, req, "status", note, old, new)
    return True


def sync_from_work_order(db: Session, ctx: Ctx, req: MaintenanceRequest, wo: WorkOrder, note: str = "") -> None:
    set_request_status(db, ctx, req, WO_TO_REQUEST[wo.status], note)


def due_date_for(settings: Optional[OrganizationSettings], priority: str, base: Optional[datetime] = None) -> datetime:
    hours = {"emergency": 4, "high": 48, "normal": 168, "low": 336}
    if settings and settings.due_hours:
        hours.update({k: int(v) for k, v in settings.due_hours.items() if k in hours})
    return (base or utcnow()) + timedelta(hours=hours[priority])


def is_overdue(req: MaintenanceRequest, now: Optional[datetime] = None) -> bool:
    return bool(req.due_date and req.status in OPEN_FOR_OVERDUE and req.due_date < (now or utcnow()))
