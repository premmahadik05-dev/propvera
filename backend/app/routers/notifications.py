"""In-app notification inbox. Overdue alerts are generated on demand (there is no background scheduler)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..db import get_db
from .. import schemas as s
from ..scope import request_clause
from ..deps import Ctx, current_ctx
from ..models import MaintenanceRequest, Notification, Unit, utcnow
from ..services import workflow as wf
from ..services.notify import notify_capability

router = APIRouter(prefix="/api", tags=["notifications"])


def generate_overdue(db: Session, ctx: Ctx) -> int:
    now = utcnow()
    rows = db.scalars(select(MaintenanceRequest).where(
        MaintenanceRequest.org_id == ctx.org_id, MaintenanceRequest.due_date < now,
        *([c] if (c := request_clause(db, ctx)) is not None else []),
        MaintenanceRequest.status.in_(wf.OPEN_FOR_OVERDUE)).order_by(MaintenanceRequest.due_date).limit(100)).all()
    n = 0
    for r in rows:
        n += notify_capability(db, ctx.org_id, "workorder.manage", "overdue", f"Overdue: {r.title}",
                               f"Due {r.due_date:%b %d} and still {wf.label(r.status)}.", f"/requests/{r.id}",
                               dedupe_key=f"overdue:{r.id}:{r.due_date:%Y%m%d}", property_id=r.unit.property_id)
    if n:
        db.commit()
    return n


@router.get("/notifications")
def inbox(unread_only: bool = False, ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)):
    generate_overdue(db, ctx)
    base = select(Notification).where(Notification.user_id == ctx.user.id, Notification.org_id == ctx.org_id)
    if unread_only:
        base = base.where(Notification.read_at.is_(None))
    rows = db.scalars(base.order_by(Notification.id.desc()).limit(50)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == ctx.user.id, Notification.org_id == ctx.org_id, Notification.read_at.is_(None)))
    return {"unread": unread, "items": [s.notification_out(n) for n in rows]}


@router.post("/notifications/{nid}/read")
def mark_read(nid: int, ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)):
    n = db.scalar(select(Notification).where(Notification.id == nid, Notification.user_id == ctx.user.id,
                                             Notification.org_id == ctx.org_id))
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.read_at = n.read_at or utcnow()
    db.commit()
    return s.notification_out(n)


@router.post("/notifications/read-all")
def read_all(ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == ctx.user.id, Notification.org_id == ctx.org_id,
                                          Notification.read_at.is_(None)).values(read_at=utcnow()))
    db.commit()
    return {"ok": True}
