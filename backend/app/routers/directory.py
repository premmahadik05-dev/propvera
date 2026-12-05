"""Properties, units, tenants and vendors. Nothing here is hard-deleted: records are archived."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import ai
from ..intelligence import features
from .. import schemas as s
from ..common import PageParams, like, page_out, paginate
from ..db import get_db
from ..deps import Ctx, current_ctx, get_owned, log, require
from ..scope import request_clause, assert_allowed, forbid_if_restricted, is_restricted, narrow, property_clause
from ..models import (REQUEST_OPEN, Communication, MaintenanceRequest, Property, Tenant, Unit, Vendor, VendorTrade,
                      WorkOrder, utcnow)
from ..services.workflow import ACTIVE_WO

router = APIRouter(prefix="/api", tags=["directory"])
UNIT_LOAD = (selectinload(Unit.tenants), selectinload(Unit.property))


def _conflict(msg: str):
    raise HTTPException(status.HTTP_409_CONFLICT, msg)


def sync_occupancy(db: Session, unit_id: Optional[int]) -> None:
    """A unit with an active tenant is occupied; otherwise it falls back to vacant (unless marked unavailable)."""
    if unit_id is None:
        return
    unit = db.get(Unit, unit_id)
    if unit is None:
        return
    db.flush()
    active = db.scalar(select(func.count()).select_from(Tenant).where(
        Tenant.unit_id == unit_id, Tenant.status == "active", Tenant.archived_at.is_(None)))
    if active:
        unit.occupancy_status = "occupied"
    elif unit.occupancy_status == "occupied":
        unit.occupancy_status = "vacant"


def _open_requests_for_units(db: Session, unit_ids: list[int]) -> int:
    if not unit_ids:
        return 0
    return db.scalar(select(func.count()).select_from(MaintenanceRequest).where(
        MaintenanceRequest.unit_id.in_(unit_ids), MaintenanceRequest.status.in_(REQUEST_OPEN))) or 0


# ================================ properties ================================
@router.get("/properties")
def list_properties(q: Optional[str] = None, status_: Optional[str] = Query(None, alias="status"),
                    property_type: Optional[str] = None, include_archived: bool = False,
                    pp: PageParams = Depends(), ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    stmt = narrow(select(Property).where(Property.org_id == ctx.org_id), db, ctx, property_clause, Property.id)
    if not include_archived and status_ != "archived":
        stmt = stmt.where(Property.archived_at.is_(None))
    if status_:
        stmt = stmt.where(Property.status == status_)
    if property_type:
        stmt = stmt.where(Property.property_type == property_type)
    if q:
        stmt = stmt.where(or_(func.lower(Property.name).like(like(q), escape="\\"),
                              func.lower(Property.address_line1).like(like(q), escape="\\"),
                              func.lower(Property.city).like(like(q), escape="\\")))
    total, props = paginate(db, stmt.order_by(Property.name), pp)
    ids = [p.id for p in props]
    unit_counts = dict(db.execute(select(Unit.property_id, func.count()).where(
        Unit.property_id.in_(ids), Unit.archived_at.is_(None)).group_by(Unit.property_id)).all()) if ids else {}
    open_counts = dict(db.execute(
        select(Unit.property_id, func.count()).join(MaintenanceRequest, MaintenanceRequest.unit_id == Unit.id)
        .where(Unit.property_id.in_(ids), MaintenanceRequest.status.in_(REQUEST_OPEN)).group_by(Unit.property_id)).all()) if ids else {}
    return page_out([s.property_out(p, unit_counts.get(p.id, 0), open_counts.get(p.id, 0)) for p in props], total, pp)


@router.post("/properties", status_code=201)
def create_property(body: s.PropertyIn, ctx: Ctx = Depends(require("property.write")), db: Session = Depends(get_db)):
    forbid_if_restricted(db, ctx, "create new properties")
    p = Property(org_id=ctx.org_id, **body.model_dump())
    db.add(p)
    db.flush()
    log(db, ctx, "property.created", "property", p.id, f"Created property {p.name}")
    db.commit()
    return s.property_out(p, 0, 0)


@router.get("/properties/{pid}")
def get_property(pid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    p = get_owned(db, Property, pid, ctx, "Property")
    units = db.scalars(select(Unit).where(Unit.property_id == p.id, Unit.archived_at.is_(None)).options(*UNIT_LOAD)
                       .order_by(Unit.unit_number)).all()
    occupied = sum(1 for u in units if u.occupancy_status == "occupied")
    open_req = _open_requests_for_units(db, [u.id for u in units])
    return {**s.property_out(p, len(units), open_req), "units": [s.unit_out(u) for u in units],
            "occupied_units": occupied, "vacant_units": sum(1 for u in units if u.occupancy_status == "vacant")}


@router.put("/properties/{pid}")
def update_property(pid: int, body: s.PropertyIn, ctx: Ctx = Depends(require("property.write")), db: Session = Depends(get_db)):
    p = get_owned(db, Property, pid, ctx, "Property")
    if p.archived_at:
        _conflict("This property is archived. Restore it before editing")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    log(db, ctx, "property.updated", "property", p.id, f"Updated property {p.name}")
    db.commit()
    return s.property_out(p)


@router.post("/properties/{pid}/archive")
def archive_property(pid: int, ctx: Ctx = Depends(require("property.write")), db: Session = Depends(get_db)):
    p = get_owned(db, Property, pid, ctx, "Property")
    unit_ids = list(db.scalars(select(Unit.id).where(Unit.property_id == p.id)))
    if _open_requests_for_units(db, unit_ids):
        _conflict("This property has open maintenance requests. Complete or cancel them first")
    p.archived_at, p.status = utcnow(), "archived"
    log(db, ctx, "property.archived", "property", p.id, f"Archived property {p.name}")
    db.commit()
    return s.property_out(p)


@router.post("/properties/{pid}/restore")
def restore_property(pid: int, ctx: Ctx = Depends(require("property.write")), db: Session = Depends(get_db)):
    p = get_owned(db, Property, pid, ctx, "Property")
    p.archived_at, p.status = None, "active"
    log(db, ctx, "property.restored", "property", p.id, f"Restored property {p.name}")
    db.commit()
    return s.property_out(p)


def _history_records(db: Session, unit_ids: list[int]) -> list[dict]:
    rows = db.scalars(select(MaintenanceRequest).where(MaintenanceRequest.unit_id.in_(unit_ids))
                      .options(selectinload(MaintenanceRequest.unit), selectinload(MaintenanceRequest.work_orders))
                      .order_by(MaintenanceRequest.created_at.desc()).limit(60)).all()
    return [{"unit": r.unit.unit_number, "title": r.title, "category": r.category, "priority": r.priority,
             "status": r.status, "reported": r.created_at.date().isoformat(),
             "completed": r.completed_at.date().isoformat() if r.completed_at else None} for r in rows]


def _computed_history(label: str, records: list[dict]) -> dict:
    cats: dict[str, int] = {}
    for r in records:
        cats[r["category"] or "unclassified"] = cats.get(r["category"] or "unclassified", 0) + 1
    top = sorted(cats.items(), key=lambda kv: -kv[1])
    return {"source": "computed", "model": None,
            "summary": f"{len(records)} recorded request(s) for {label}." if records else f"No maintenance history recorded for {label}.",
            "recurring_issues": [f"{c.replace('_', ' ')}: {n} requests" for c, n in top if n >= 2],
            "notable_events": [f"{r['reported']}: {r['title']} ({r['status'].replace('_', ' ')})" for r in records[:3]],
            "note": "Computed from your records. AI is not configured, so this is a count, not an AI summary."}


def _summarize(db: Session, label: str, unit_ids: list[int], org_id: int | None = None) -> dict:
    records = _history_records(db, unit_ids) if unit_ids else []
    if not ai.ai_status()["configured"] or not records or (org_id is not None and not features.enabled(db, org_id, "history_summary")):
        return _computed_history(label, records)
    try:
        out = ai.summarize_history(label, records)
    except ai.AIError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, {"code": e.code, "message": e.message})
    return {"source": out.provider, "model": out.model, **out.result.model_dump(), "note": ai.DISCLAIMER}


@router.post("/properties/{pid}/history-summary")
def property_history(pid: int, ctx: Ctx = Depends(require("request.review")), db: Session = Depends(get_db)):
    p = get_owned(db, Property, pid, ctx, "Property")
    return _summarize(db, p.name, list(db.scalars(select(Unit.id).where(Unit.property_id == p.id))), ctx.org_id)


# ================================ units ================================
@router.get("/units")
def list_units(property_id: Optional[int] = None, q: Optional[str] = None, occupancy: Optional[str] = None,
               unit_type: Optional[str] = None, include_archived: bool = False, pp: PageParams = Depends(),
               ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    stmt = select(Unit).where(Unit.org_id == ctx.org_id).join(Property, Property.id == Unit.property_id)
    stmt = narrow(stmt, db, ctx, property_clause, Unit.property_id)
    if not include_archived:
        stmt = stmt.where(Unit.archived_at.is_(None), Property.archived_at.is_(None))
    if property_id:
        stmt = stmt.where(Unit.property_id == property_id)
    if occupancy:
        stmt = stmt.where(Unit.occupancy_status == occupancy)
    if unit_type:
        stmt = stmt.where(Unit.unit_type == unit_type)
    if q:
        stmt = stmt.where(or_(func.lower(Unit.unit_number).like(like(q), escape="\\"),
                              func.lower(Property.name).like(like(q), escape="\\")))
    total, rows = paginate(db, stmt.order_by(Property.name, Unit.unit_number), pp, UNIT_LOAD)
    return page_out([s.unit_out(u) for u in rows], total, pp)


@router.post("/units", status_code=201)
def create_unit(body: s.UnitIn, ctx: Ctx = Depends(require("unit.write")), db: Session = Depends(get_db)):
    prop = get_owned(db, Property, body.property_id, ctx, "Property")
    if prop.archived_at:
        _conflict("This property is archived")
    if db.scalar(select(Unit).where(Unit.property_id == prop.id, func.lower(Unit.unit_number) == body.unit_number.lower())):
        _conflict(f"Unit {body.unit_number} already exists at {prop.name}")
    data = body.model_dump()
    data["occupancy_status"] = data["occupancy_status"] or "vacant"
    u = Unit(org_id=ctx.org_id, **data)
    db.add(u)
    db.flush()
    log(db, ctx, "unit.created", "unit", u.id, f"Created unit {u.unit_number} at {prop.name}")
    db.commit()
    db.refresh(u)
    return s.unit_out(u)


@router.get("/units/{uid}")
def get_unit(uid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    u = db.scalar(select(Unit).where(Unit.id == uid, Unit.org_id == ctx.org_id).options(*UNIT_LOAD))
    if u is None:
        raise HTTPException(404, "Unit not found")
    assert_allowed(db, ctx, u, "Unit")
    reqs = db.scalars(select(MaintenanceRequest).where(MaintenanceRequest.unit_id == u.id).options(
        selectinload(MaintenanceRequest.unit).selectinload(Unit.property), selectinload(MaintenanceRequest.tenant),
        selectinload(MaintenanceRequest.assigned_staff),
        selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor))
        .order_by(MaintenanceRequest.created_at.desc()).limit(50)).all()
    pii = ctx.can("tenant.pii")
    all_tenants = db.scalars(select(Tenant).where(Tenant.unit_id == u.id).options(selectinload(Tenant.unit).selectinload(Unit.property))).all()
    return {**s.unit_out(u), "tenant_records": [s.tenant_out(t, pii) for t in all_tenants],
            "requests": [s.request_out(r, pii=pii) for r in reqs]}


@router.put("/units/{uid}")
def update_unit(uid: int, body: s.UnitIn, ctx: Ctx = Depends(require("unit.write")), db: Session = Depends(get_db)):
    u = get_owned(db, Unit, uid, ctx, "Unit")
    get_owned(db, Property, body.property_id, ctx, "Property")
    clash = db.scalar(select(Unit).where(Unit.property_id == body.property_id, Unit.id != u.id,
                                         func.lower(Unit.unit_number) == body.unit_number.lower()))
    if clash:
        _conflict(f"Unit {body.unit_number} already exists at that property")
    data = body.model_dump()
    occ = data.pop("occupancy_status")
    for k, v in data.items():
        setattr(u, k, v)
    if occ:
        u.occupancy_status = occ
    sync_occupancy(db, u.id)
    if u.occupancy_status == "occupied" and occ == "unavailable":
        pass
    log(db, ctx, "unit.updated", "unit", u.id, f"Updated unit {u.unit_number}")
    db.commit()
    db.refresh(u)
    return s.unit_out(u)


@router.post("/units/{uid}/archive")
def archive_unit(uid: int, ctx: Ctx = Depends(require("unit.write")), db: Session = Depends(get_db)):
    u = get_owned(db, Unit, uid, ctx, "Unit")
    if _open_requests_for_units(db, [u.id]):
        _conflict("This unit has open maintenance requests. Complete or cancel them first")
    if db.scalar(select(func.count()).select_from(Tenant).where(Tenant.unit_id == u.id, Tenant.status == "active",
                                                                Tenant.archived_at.is_(None))):
        _conflict("Move out or archive this unit's active tenants first")
    u.archived_at = utcnow()
    log(db, ctx, "unit.archived", "unit", u.id, f"Archived unit {u.unit_number}")
    db.commit()
    return s.unit_out(u)


@router.post("/units/{uid}/restore")
def restore_unit(uid: int, ctx: Ctx = Depends(require("unit.write")), db: Session = Depends(get_db)):
    u = get_owned(db, Unit, uid, ctx, "Unit")
    u.archived_at = None
    log(db, ctx, "unit.restored", "unit", u.id, f"Restored unit {u.unit_number}")
    db.commit()
    return s.unit_out(u)


@router.post("/units/{uid}/history-summary")
def unit_history(uid: int, ctx: Ctx = Depends(require("request.review")), db: Session = Depends(get_db)):
    u = get_owned(db, Unit, uid, ctx, "Unit")
    return _summarize(db, f"unit {u.unit_number}", [u.id], ctx.org_id)


# ================================ tenants ================================
def _check_unit(db: Session, unit_id: Optional[int], ctx: Ctx) -> None:
    if unit_id is not None:
        if get_owned(db, Unit, unit_id, ctx, "Unit").archived_at:
            _conflict("That unit is archived")


@router.get("/tenants")
def list_tenants(q: Optional[str] = None, status_: Optional[str] = Query(None, alias="status"),
                 property_id: Optional[int] = None, unit_id: Optional[int] = None, include_archived: bool = False,
                 pp: PageParams = Depends(), ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    pii = ctx.can("tenant.pii")
    stmt = select(Tenant).where(Tenant.org_id == ctx.org_id).outerjoin(Unit, Tenant.unit_id == Unit.id)
    stmt = narrow(stmt, db, ctx, property_clause, Unit.property_id)
    if not include_archived:
        stmt = stmt.where(Tenant.archived_at.is_(None))
    if q:
        conds = [func.lower(Tenant.full_name).like(like(q), escape="\\")]
        if pii:  # staff cannot search by (hidden) contact details
            conds += [func.lower(Tenant.email).like(like(q), escape="\\"), Tenant.phone.like(f"%{q.strip()}%")]
        stmt = stmt.where(or_(*conds))
    if status_:
        stmt = stmt.where(Tenant.status == status_)
    if property_id:
        stmt = stmt.where(Unit.property_id == property_id)
    if unit_id:
        stmt = stmt.where(Tenant.unit_id == unit_id)
    total, rows = paginate(db, stmt.order_by(Tenant.full_name), pp,
                           (selectinload(Tenant.unit).selectinload(Unit.property),))
    return page_out([s.tenant_out(t, pii) for t in rows], total, pp)


@router.post("/tenants", status_code=201)
def create_tenant(body: s.TenantIn, ctx: Ctx = Depends(require("tenant.write")), db: Session = Depends(get_db)):
    if body.unit_id is None and is_restricted(db, ctx):
        raise HTTPException(422, "A unit is required: your access is limited to specific properties")
    _check_unit(db, body.unit_id, ctx)
    data = body.model_dump()
    data["email"] = data["email"] or ""
    t = Tenant(org_id=ctx.org_id, **data)
    db.add(t)
    db.flush()
    sync_occupancy(db, t.unit_id)
    log(db, ctx, "tenant.created", "tenant", t.id, f"Registered tenant {t.full_name}")
    db.commit()
    db.refresh(t)
    return s.tenant_out(t)


@router.get("/tenants/{tid}")
def get_tenant(tid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    t = db.scalar(select(Tenant).where(Tenant.id == tid, Tenant.org_id == ctx.org_id).options(
        selectinload(Tenant.unit).selectinload(Unit.property)))
    if t is None:
        raise HTTPException(404, "Tenant not found")
    assert_allowed(db, ctx, t, "Tenant")
    pii = ctx.can("tenant.pii")
    reqs = db.scalars(select(MaintenanceRequest).where(MaintenanceRequest.tenant_id == t.id).options(
        selectinload(MaintenanceRequest.unit).selectinload(Unit.property), selectinload(MaintenanceRequest.tenant),
        selectinload(MaintenanceRequest.assigned_staff),
        selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor))
        .order_by(MaintenanceRequest.created_at.desc()).limit(50)).all()
    comms = db.scalars(select(Communication).where(Communication.tenant_id == t.id).options(
        selectinload(Communication.created_by), selectinload(Communication.approved_by))
        .order_by(Communication.created_at.desc()).limit(50)).all() if ctx.can("comms.draft") else []
    return {**s.tenant_out(t, pii), "requests": [s.request_out(r, pii=pii) for r in reqs],
            "communications": [s.comm_out(c) for c in comms]}


@router.put("/tenants/{tid}")
def update_tenant(tid: int, body: s.TenantIn, ctx: Ctx = Depends(require("tenant.write")), db: Session = Depends(get_db)):
    t = get_owned(db, Tenant, tid, ctx, "Tenant")
    _check_unit(db, body.unit_id, ctx)
    old_unit = t.unit_id
    data = body.model_dump()
    data["email"] = data["email"] or ""
    for k, v in data.items():
        setattr(t, k, v)
    db.flush()
    sync_occupancy(db, old_unit)
    sync_occupancy(db, t.unit_id)
    log(db, ctx, "tenant.updated", "tenant", t.id, f"Updated tenant {t.full_name}")
    db.commit()
    db.refresh(t)
    return s.tenant_out(t)


@router.post("/tenants/{tid}/archive")
def archive_tenant(tid: int, ctx: Ctx = Depends(require("tenant.write")), db: Session = Depends(get_db)):
    t = get_owned(db, Tenant, tid, ctx, "Tenant")
    t.archived_at, t.status = utcnow(), "former"
    db.flush()
    sync_occupancy(db, t.unit_id)
    log(db, ctx, "tenant.archived", "tenant", t.id, f"Archived tenant {t.full_name}")
    db.commit()
    return s.tenant_out(t)


@router.post("/tenants/{tid}/restore")
def restore_tenant(tid: int, ctx: Ctx = Depends(require("tenant.write")), db: Session = Depends(get_db)):
    t = get_owned(db, Tenant, tid, ctx, "Tenant")
    t.archived_at = None
    log(db, ctx, "tenant.restored", "tenant", t.id, f"Restored tenant {t.full_name}")
    db.commit()
    return s.tenant_out(t)


# ================================ vendors ================================
def _vendor_stmt(ctx: Ctx):
    return select(Vendor).where(Vendor.org_id == ctx.org_id).options(selectinload(Vendor.trades))


def _set_trades(v: Vendor, trades: list[str]) -> None:
    """Diff the trades so the (vendor_id, trade) unique key is never violated mid-flush."""
    wanted = set(trades)
    for t in list(v.trades):
        if t.trade not in wanted:
            v.trades.remove(t)
    have = {t.trade for t in v.trades}
    for t in trades:
        if t not in have:
            v.trades.append(VendorTrade(trade=t))
            have.add(t)


@router.get("/vendors")
def list_vendors(q: Optional[str] = None, trade: Optional[str] = None, active: Optional[bool] = None,
                 include_archived: bool = False, pp: PageParams = Depends(),
                 ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    stmt = _vendor_stmt(ctx)
    if not include_archived:
        stmt = stmt.where(Vendor.archived_at.is_(None))
    if q:
        stmt = stmt.where(or_(func.lower(Vendor.name).like(like(q), escape="\\"),
                              func.lower(Vendor.contact_name).like(like(q), escape="\\"),
                              func.lower(Vendor.email).like(like(q), escape="\\"),
                              func.lower(Vendor.service_areas).like(like(q), escape="\\")))
    if trade:
        stmt = stmt.where(Vendor.id.in_(select(VendorTrade.vendor_id).where(VendorTrade.trade == trade)))
    if active is not None:
        stmt = stmt.where(Vendor.is_active == active)
    total, rows = paginate(db, stmt.order_by(Vendor.name), pp)
    return page_out([s.vendor_out(v) for v in rows], total, pp)


@router.post("/vendors", status_code=201)
def create_vendor(body: s.VendorIn, ctx: Ctx = Depends(require("vendor.write")), db: Session = Depends(get_db)):
    data = body.model_dump()
    trades = data.pop("trades")
    data["email"] = data["email"] or ""
    v = Vendor(org_id=ctx.org_id, **data)
    _set_trades(v, trades)
    db.add(v)
    db.flush()
    log(db, ctx, "vendor.created", "vendor", v.id, f"Added vendor {v.name}")
    db.commit()
    return s.vendor_out(v)


@router.get("/vendors/{vid}")
def get_vendor(vid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    v = db.scalar(_vendor_stmt(ctx).where(Vendor.id == vid))
    if v is None:
        raise HTTPException(404, "Vendor not found")
    _rc = request_clause(db, ctx, WorkOrder.request_id)
    _sc = [] if _rc is None else [_rc]
    wos = db.scalars(select(WorkOrder).where(WorkOrder.vendor_id == v.id, *_sc).options(
        selectinload(WorkOrder.request).selectinload(MaintenanceRequest.unit).selectinload(Unit.property),
        selectinload(WorkOrder.request).selectinload(MaintenanceRequest.tenant), selectinload(WorkOrder.vendor))
        .order_by(WorkOrder.created_at.desc()).limit(50)).all()
    # Performance indicators come only from recorded data; nothing is rated or estimated.
    done = [w for w in wos if w.completed_at]
    hours = [(w.completed_at - w.created_at).total_seconds() / 3600 for w in done]
    stats = {
        "total_work_orders": db.scalar(select(func.count()).select_from(WorkOrder).where(WorkOrder.vendor_id == v.id, *_sc)),
        "active_work_orders": db.scalar(select(func.count()).select_from(WorkOrder).where(
            WorkOrder.vendor_id == v.id, WorkOrder.status.in_(ACTIVE_WO), WorkOrder.status != "completed", *_sc)),
        "completed_work_orders": len(done),
        "verified_work_orders": sum(1 for w in done if w.status == "verified"),
        "avg_hours_to_complete": round(sum(hours) / len(hours), 1) if hours else None,
        "total_actual_spend_cents": sum(w.actual_cost_cents or 0 for w in done),
    }
    return {**s.vendor_out(v), "stats": stats, "work_orders": [s.work_order_out(w) for w in wos]}


@router.put("/vendors/{vid}")
def update_vendor(vid: int, body: s.VendorIn, ctx: Ctx = Depends(require("vendor.write")), db: Session = Depends(get_db)):
    v = db.scalar(_vendor_stmt(ctx).where(Vendor.id == vid))
    if v is None:
        raise HTTPException(404, "Vendor not found")
    data = body.model_dump()
    trades = data.pop("trades")
    data["email"] = data["email"] or ""
    for k, val in data.items():
        setattr(v, k, val)
    _set_trades(v, trades)
    log(db, ctx, "vendor.updated", "vendor", v.id, f"Updated vendor {v.name}")
    db.commit()
    return s.vendor_out(v)


@router.post("/vendors/{vid}/archive")
def archive_vendor(vid: int, ctx: Ctx = Depends(require("vendor.write")), db: Session = Depends(get_db)):
    v = db.scalar(_vendor_stmt(ctx).where(Vendor.id == vid))
    if v is None:
        raise HTTPException(404, "Vendor not found")
    if db.scalar(select(func.count()).select_from(WorkOrder).where(
            WorkOrder.vendor_id == v.id, WorkOrder.status.in_(("pending_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts")))):
        _conflict("This vendor has active work orders. Reassign or complete them first")
    v.archived_at, v.is_active = utcnow(), False
    log(db, ctx, "vendor.archived", "vendor", v.id, f"Archived vendor {v.name}")
    db.commit()
    return s.vendor_out(v)


@router.post("/vendors/{vid}/restore")
def restore_vendor(vid: int, ctx: Ctx = Depends(require("vendor.write")), db: Session = Depends(get_db)):
    v = db.scalar(_vendor_stmt(ctx).where(Vendor.id == vid))
    if v is None:
        raise HTTPException(404, "Vendor not found")
    v.archived_at = None
    log(db, ctx, "vendor.restored", "vendor", v.id, f"Restored vendor {v.name}")
    db.commit()
    return s.vendor_out(v)
