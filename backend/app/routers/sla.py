"""SLA monitoring, delay alerts and the operational attention view."""
from __future__ import annotations

from datetime import timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, selectinload

from ..common import PageParams, page_out, paginate
from ..db import get_db
from ..deps import Ctx, get_owned, log, org_of, require, require_org_wide
from ..models import MaintenanceRequest, Property, SLA_POLICY_DEFAULT, SLAAlert, Unit, Vendor, WorkOrder, utcnow
from ..scope import is_restricted, narrow, property_clause, request_clause
from ..services import sla

router = APIRouter(prefix="/api/sla", tags=["sla"])
PRI = ("emergency", "high", "normal", "low")
PRIORITY_HOURS_KEYS = ("assign_hours", "start_hours", "stalled_hours")


class PolicyIn(BaseModel):
    review_hours: Optional[int] = Field(default=None, ge=1, le=2160)
    verify_hours: Optional[int] = Field(default=None, ge=1, le=2160)
    warn_percent: Optional[int] = Field(default=None, ge=10, le=99)
    assign_hours: Optional[dict[str, int]] = None
    start_hours: Optional[dict[str, int]] = None
    stalled_hours: Optional[dict[str, int]] = None

    @field_validator("assign_hours", "start_hours", "stalled_hours")
    @classmethod
    def _by_priority(cls, v):
        if v is None:
            return v
        for k, h in v.items():
            if k not in PRI:
                raise ValueError(f"unknown priority '{k}'")
            if not 1 <= h <= 2160:
                raise ValueError("hours must be between 1 and 2160")
        return v


def _item(a: SLAAlert, r: MaintenanceRequest, vendor_name: Optional[str]) -> dict:
    return {"id": a.id, "kind": a.kind, "kind_label": sla.KIND_LABELS[a.kind], "severity": a.severity, "peak_severity": a.peak_severity,
            "request_id": a.request_id, "request_title": r.title, "priority": r.priority, "status": r.status,
            "property_id": a.property_id, "property_name": r.unit.property.name, "unit_number": r.unit.unit_number,
            "work_order_id": a.work_order_id, "vendor_id": a.vendor_id, "vendor_name": vendor_name,
            "first_seen_at": a.first_seen_at, "last_seen_at": a.last_seen_at, "resolved_at": a.resolved_at,
            "acknowledged_at": a.acknowledged_at, "ack_note": a.ack_note, "evidence": a.evidence,
            "recommendation": a.recommendation, "link": f"/requests/{a.request_id}"}


def _load(db: Session, ctx: Ctx, stmt):
    stmt = narrow(stmt, db, ctx, property_clause, SLAAlert.property_id)
    return stmt


def _enrich(db: Session, alerts: list[SLAAlert]) -> list[dict]:
    reqs = {r.id: r for r in db.scalars(select(MaintenanceRequest).where(MaintenanceRequest.id.in_({a.request_id for a in alerts}))
                                       .options(selectinload(MaintenanceRequest.unit).selectinload(Unit.property)))} if alerts else {}
    vids = {a.vendor_id for a in alerts if a.vendor_id}
    vn = dict(db.execute(select(Vendor.id, Vendor.name).where(Vendor.id.in_(vids))).all()) if vids else {}
    return [_item(a, reqs[a.request_id], vn.get(a.vendor_id)) for a in alerts]


@router.get("/policy")
def get_policy(ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    o = org_of(db, ctx)
    return {"policy": sla.policy_of(o.settings), "defaults": SLA_POLICY_DEFAULT, "resolution_due_hours": o.settings.due_hours,
            "explanation": [
                "The due date of a request comes from 'due hours by priority' in Organization settings, counted from approval.",
                "Overdue: open past the due date. Due soon: the share of the window between approval and due date has passed the warning percentage.",
                "Not reviewed: new for longer than the review hours. No vendor assigned: approved for longer than the assignment hours with no work order.",
                "Vendor has not started: assigned or scheduled longer than the start hours, or the scheduled visit time has passed.",
                "Stalled: no activity of any kind (events, status, notes) for longer than the stalled hours.",
                "Waiting for verification: completed work not yet verified by a person after the verify hours."]}


@router.put("/policy")
def put_policy(body: PolicyIn, ctx: Ctx = Depends(require_org_wide("org.manage")), db: Session = Depends(get_db)):
    o = org_of(db, ctx)
    cur = sla.policy_of(o.settings)
    data = body.model_dump(exclude_none=True)
    for k, v in data.items():
        cur[k] = {**cur[k], **v} if isinstance(v, dict) else v
    o.settings.sla_policy = cur
    log(db, ctx, "sla.policy_updated", "organization", o.id, "Updated SLA policy: " + ", ".join(sorted(data)))
    db.commit()
    sla._last_scan.pop(ctx.org_id, None)
    return get_policy(ctx, db)


@router.post("/scan")
def scan_now(ctx: Ctx = Depends(require("workorder.manage")), db: Session = Depends(get_db)):
    res = sla.scan(db, ctx.org_id)
    log(db, ctx, "sla.scan", "organization", ctx.org_id, f"Ran SLA scan: {res['opened']} opened, {res['resolved']} resolved")
    db.commit()
    if is_restricted(db, ctx):  # the counts cover the whole organization, so a property-restricted member only gets the time
        return {"at": res["at"]}
    return res


@router.get("/attention")
def attention(property_id: Optional[int] = None, kind: Optional[str] = None, severity: Optional[Literal["notice", "warning", "critical"]] = None,
              days: int = Query(30, ge=1, le=365), ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    """Everything that needs attention now, most urgent first, with the reason for each item."""
    scanned = sla.ensure_fresh(db, ctx.org_id)
    base = _load(db, ctx, select(SLAAlert).where(SLAAlert.org_id == ctx.org_id, SLAAlert.resolved_at.is_(None)))
    if property_id:
        base = base.where(SLAAlert.property_id == property_id)
    alerts = list(db.scalars(base))
    if kind:
        alerts = [a for a in alerts if a.kind == kind]
    if severity:
        alerts = [a for a in alerts if a.severity == severity]
    rows = _enrich(db, alerts)
    pri = {r["id"]: r["priority"] for r in rows}
    by_id = {a.id: a for a in alerts}
    rows.sort(key=lambda r: sla.sort_key(by_id[r["id"]], pri[r["id"]]))
    # delayed vendors: open alerts tied to a vendor, plus real completion history (only when enough data)
    vend: dict[int, dict] = {}
    for r in rows:
        if r["vendor_id"] and r["kind"] in ("vendor_not_started", "overdue", "stalled"):
            v = vend.setdefault(r["vendor_id"], {"vendor_id": r["vendor_id"], "vendor_name": r["vendor_name"], "open_alerts": 0, "kinds": set(), "requests": []})
            v["open_alerts"] += 1; v["kinds"].add(r["kind_label"]); v["requests"].append({"id": r["request_id"], "title": r["request_title"]})
    since = utcnow() - timedelta(days=90)
    rc = request_clause(db, ctx, WorkOrder.request_id)
    hist = db.execute(select(WorkOrder.vendor_id, MaintenanceRequest.due_date, WorkOrder.completed_at, WorkOrder.status)
                      .join(MaintenanceRequest, WorkOrder.request_id == MaintenanceRequest.id)
                      .where(WorkOrder.org_id == ctx.org_id, WorkOrder.vendor_id.in_(list(vend) or [0]), WorkOrder.completed_at >= since,
                             *([rc] if rc is not None else []))).all()
    for vid, v in vend.items():
        mine = [(d, c) for (x, d, c, s) in hist if x == vid and d is not None and c is not None]
        late = sum(1 for d, c in mine if c > d)
        v["completed_with_due_date_90d"], v["late_90d"] = len(mine), late
        v["late_share_percent"] = round(100 * late / len(mine)) if len(mine) >= 3 else None
        v["history_note"] = None if len(mine) >= 3 else "Fewer than 3 completed jobs with a due date in 90 days, so no history rate is shown."
        v["kinds"] = sorted(v["kinds"])
    vendors = sorted(vend.values(), key=lambda v: -v["open_alerts"])
    props: dict[int, dict] = {}
    for r in rows:
        p = props.setdefault(r["property_id"], {"property_id": r["property_id"], "property_name": r["property_name"], "critical": 0, "warning": 0, "notice": 0})
        p[r["severity"]] += 1
    cl = [c for c in (request_clause(db, ctx), MaintenanceRequest.unit_id.in_(select(Unit.id).where(Unit.property_id == property_id))
                      if property_id else None) if c is not None]
    return {"scanned_at": scanned, "sort": sla.SORT_EXPLANATION,
            "counts": {"total": len(rows), "by_severity": {s: sum(1 for r in rows if r["severity"] == s) for s in ("critical", "warning", "notice")},
                       "by_kind": {k: sum(1 for r in rows if r["kind"] == k) for k in sla.KINDS}},
            "items": rows[:100], "truncated": len(rows) > 100, "delayed_vendors": vendors,
            "by_property": sorted(props.values(), key=lambda p: (-p["critical"], -p["warning"], -p["notice"])),
            "compliance": sla.compliance(db, ctx.org_id, utcnow() - timedelta(days=days), request_filter=and_(*cl) if cl else None),
            "compliance_days": days, "policy": sla.policy_of(org_of(db, ctx).settings)}


@router.get("/alerts")
def alert_history(state: Literal["open", "resolved", "all"] = "all", kind: Optional[str] = None, severity: Optional[str] = None,
                  property_id: Optional[int] = None, request_id: Optional[int] = None, pp: PageParams = Depends(),
                  ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    stmt = _load(db, ctx, select(SLAAlert).where(SLAAlert.org_id == ctx.org_id))
    if state == "open":
        stmt = stmt.where(SLAAlert.resolved_at.is_(None))
    elif state == "resolved":
        stmt = stmt.where(SLAAlert.resolved_at.is_not(None))
    for col, val in ((SLAAlert.kind, kind), (SLAAlert.severity, severity), (SLAAlert.property_id, property_id), (SLAAlert.request_id, request_id)):
        if val:
            stmt = stmt.where(col == val)
    total, rows = paginate(db, stmt.order_by(SLAAlert.first_seen_at.desc(), SLAAlert.id.desc()), pp)
    return page_out(_enrich(db, rows), total, pp)


class AckIn(BaseModel):
    note: str = Field(default="", max_length=1000)


@router.post("/alerts/{aid}/acknowledge")
def acknowledge(aid: int, body: AckIn, ctx: Ctx = Depends(require("workorder.manage")), db: Session = Depends(get_db)):
    a = get_owned(db, SLAAlert, aid, ctx, "Alert")
    if a.resolved_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "This alert is already resolved")
    if a.acknowledged_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "This alert was already acknowledged")
    a.acknowledged_by_id, a.acknowledged_at, a.ack_note = ctx.user.id, utcnow(), body.note
    log(db, ctx, "sla.acknowledged", "request", a.request_id, f"Acknowledged {sla.KIND_LABELS[a.kind].lower()} alert on request #{a.request_id}")
    db.commit()
    return _enrich(db, [a])[0]
