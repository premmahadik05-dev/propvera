"""Reports with CSV export. CSV cells are neutralised against spreadsheet formula injection."""
from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..deps import Ctx, log, require
from ..models import MaintenanceRequest, Property, Unit, Vendor, WorkOrder
from ..scope import narrow, property_clause, request_clause
from ..services import workflow as wf

router = APIRouter(prefix="/api", tags=["reports"])
KINDS = ("requests", "work_orders", "vendors", "properties")


def csv_safe(v) -> str:
    """Excel/Sheets treat cells starting with = + - @ (or tab/CR) as formulas. Prefix an apostrophe."""
    if v is None:
        return ""
    t = v.isoformat() if isinstance(v, datetime) else str(v)
    return "'" + t if t[:1] in ("=", "+", "-", "@", "\t", "\r") else t


def _money(c):
    return None if c is None else f"{c / 100:.2f}"


def build(db: Session, ctx: Ctx, kind: str, property_id, d_from, d_to) -> tuple[list[str], list[list]]:
    org = ctx.org_id
    if kind == "requests":
        q = (select(MaintenanceRequest).join(Unit, MaintenanceRequest.unit_id == Unit.id)
             .where(MaintenanceRequest.org_id == org).options(
            selectinload(MaintenanceRequest.unit).selectinload(Unit.property),
            selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor)))
        q = narrow(q, db, ctx, property_clause, Unit.property_id)
        if property_id:
            q = q.where(Unit.property_id == property_id)
        if d_from:
            q = q.where(MaintenanceRequest.created_at >= d_from)
        if d_to:
            q = q.where(MaintenanceRequest.created_at <= d_to)
        rows = db.scalars(q.order_by(MaintenanceRequest.id)).unique().all()
        head = ["ID", "Title", "Property", "Unit", "Status", "Priority", "Category", "Created", "Due", "Overdue",
                "Closed", "Vendor"]
        return head, [[r.id, r.title, r.unit.property.name, r.unit.unit_number, r.status, r.priority, r.category,
                       r.created_at, r.due_date, "yes" if wf.is_overdue(r) else "no", r.closed_at,
                       next((w.vendor.name for w in reversed(r.work_orders) if w.vendor), None)] for r in rows]
    if kind == "work_orders":
        q = (select(WorkOrder).join(MaintenanceRequest, WorkOrder.request_id == MaintenanceRequest.id)
             .join(Unit, MaintenanceRequest.unit_id == Unit.id).where(WorkOrder.org_id == org).options(
            selectinload(WorkOrder.request).selectinload(MaintenanceRequest.unit).selectinload(Unit.property),
            selectinload(WorkOrder.vendor)))
        q = narrow(q, db, ctx, property_clause, Unit.property_id)
        if property_id:
            q = q.where(Unit.property_id == property_id)
        if d_from:
            q = q.where(WorkOrder.created_at >= d_from)
        if d_to:
            q = q.where(WorkOrder.created_at <= d_to)
        rows = db.scalars(q.order_by(WorkOrder.id)).all()
        head = ["Work order", "Request", "Property", "Unit", "Status", "Vendor", "Estimated cost", "Actual cost",
                "Created", "Completed", "Verified"]
        return head, [[w.id, w.request.title, w.request.unit.property.name, w.request.unit.unit_number, w.status,
                       w.vendor.name if w.vendor else None, _money(w.estimated_cost_cents), _money(w.actual_cost_cents),
                       w.created_at, w.completed_at, w.verified_at] for w in rows]
    if kind == "vendors":
        vs = db.scalars(select(Vendor).where(Vendor.org_id == org).options(selectinload(Vendor.trades))
                        .order_by(Vendor.name)).all()
        wq = select(WorkOrder).where(WorkOrder.org_id == org, WorkOrder.vendor_id.is_not(None))
        _rc = request_clause(db, ctx, WorkOrder.request_id)
        wos = db.scalars(wq if _rc is None else wq.where(_rc)).all()
        head = ["Vendor", "Trades", "Active", "Work orders", "Completed", "Actual spend"]
        out = []
        for v in vs:
            mine = [w for w in wos if w.vendor_id == v.id and w.status != "cancelled"]
            done = [w for w in mine if w.status in ("completed", "verified")]
            out.append([v.name, ", ".join(t.trade for t in v.trades), "yes" if v.is_active and not v.archived_at else "no",
                        len(mine), len(done), _money(sum(w.actual_cost_cents or 0 for w in done))])
        return head, out
    ps = db.scalars(narrow(select(Property).where(Property.org_id == org), db, ctx, property_clause, Property.id)
                    .order_by(Property.name)).all()
    head = ["Property", "City", "Units", "Occupied", "Open requests"]
    out = []
    for p in ps:
        units = db.scalars(select(Unit).where(Unit.property_id == p.id, Unit.archived_at.is_(None))).all()
        open_n = len(db.scalars(select(MaintenanceRequest.id).join(Unit, MaintenanceRequest.unit_id == Unit.id).where(
            Unit.property_id == p.id, MaintenanceRequest.status.in_(wf.OPEN_FOR_OVERDUE))).all())
        out.append([p.name, p.city, len(units), sum(u.occupancy_status == "occupied" for u in units), open_n])
    return head, out


@router.get("/reports/{kind}")
def report(kind: Literal["requests", "work_orders", "vendors", "properties"], fmt: Literal["json", "csv"] = Query("json", alias="format"),
           property_id: Optional[int] = None, date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
           ctx: Ctx = Depends(require("reports.view")), db: Session = Depends(get_db)):
    if fmt == "csv" and not ctx.can("reports.export"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot export reports")
    head, rows = build(db, ctx, kind, property_id, date_from, date_to)
    if fmt == "json":
        return {"kind": kind, "columns": head, "rows": [[c.isoformat() if isinstance(c, datetime) else c for c in r] for r in rows][:1000],
                "total": len(rows)}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    for r in rows:
        w.writerow([csv_safe(c) for c in r])
    log(db, ctx, "report.exported", "report", None, f"Exported {kind} report ({len(rows)} rows)")
    db.commit()
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="propvera-{kind}.csv"', "X-Content-Type-Options": "nosniff"})
