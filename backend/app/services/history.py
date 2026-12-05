"""Maintenance memory, cost reference and potential-risk rules (P3).

None of this is AI. Everything is read from the organization's own recorded requests and work orders, selected by
documented rules, and every result lists the records it came from. Nothing is predicted and no figure is invented:
with too little data the result says so.
"""
from __future__ import annotations

import statistics
from datetime import timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..intelligence import rules
from ..models import MaintenanceRequest, Property, SLAAlert, Unit, WorkOrder, utcnow
from ..scope import request_clause

MIN_COSTS = 3          # fewest recorded costs before a range is shown
MEMORY_DAYS = 730
RESOLVED = ("completed", "verified", "closed")
WATER = {"leak", "continuous_leak", "flooding", "no_water", "mold"}


def _ref(r: MaintenanceRequest) -> dict:
    return {"id": r.id, "title": r.title, "status": r.status, "category": r.category, "unit": r.unit.unit_number,
            "property": r.unit.property.name if r.unit.property else None, "created_at": r.created_at.isoformat(), "link": f"/requests/{r.id}"}


def _wo(w: WorkOrder) -> dict:
    return {"id": w.id, "status": w.status, "vendor": w.vendor.name if w.vendor else None, "vendor_id": w.vendor_id,
            "work_done": (w.work_description or "")[:600], "completion_notes": (w.completion_notes or "")[:600],
            "actual_cost_cents": w.actual_cost_cents, "verified": w.verified_at is not None, "reopen_count": w.reopen_count}


def _base(db: Session, ctx, org_id: int):
    stmt = (select(MaintenanceRequest).where(MaintenanceRequest.org_id == org_id)
            .options(selectinload(MaintenanceRequest.unit).selectinload(Unit.property), selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor)))
    c = request_clause(db, ctx)
    return stmt if c is None else stmt.where(c)


def memory(db: Session, ctx, req: MaintenanceRequest, limit: int = 5) -> dict:
    now = utcnow()
    rows = db.scalars(_base(db, ctx, ctx.org_id).where(MaintenanceRequest.id != req.id, MaintenanceRequest.status.in_(RESOLVED),
                                                      MaintenanceRequest.created_at >= now - timedelta(days=MEMORY_DAYS)).limit(5000)).all()
    mine = f"{req.title} {req.description}"
    scored = []
    for c in rows:
        sim = rules.similarity(mine, f"{c.title} {c.description}")
        same_unit = c.unit_id == req.unit_id
        same_cat = bool(req.category and c.category == req.category)
        reasons = []
        if sim >= 0.25:
            reasons.append(f"{round(sim * 100)}% of the distinctive words overlap")
        if same_unit and (sim >= 0.1 or same_cat):
            reasons.append("same unit")
        elif c.unit.property_id == req.unit.property_id and sim >= 0.25:
            reasons.append("same property")
        if same_cat and sim >= 0.1:
            reasons.append(f"same category ({c.category})")
        if not reasons or (sim < 0.25 and not (same_unit and same_cat)):
            continue
        scored.append((sim + (0.2 if same_unit else 0) + (0.1 if same_cat else 0), sim, c, reasons))
    scored.sort(key=lambda x: (-x[0], -x[2].id))
    out, vendors = [], {}
    for _, sim, c, reasons in scored[:limit]:
        item = _ref(c) | {"similarity": round(sim, 2), "why_similar": "; ".join(reasons), "resolution_notes": (c.resolution_notes or "")[:600],
                          "work_orders": [_wo(w) for w in c.work_orders]}
        out.append(item)
        for w in c.work_orders:
            if w.vendor:
                v = vendors.setdefault(w.vendor_id, {"vendor_id": w.vendor_id, "name": w.vendor.name, "jobs": 0, "verified": 0})
                v["jobs"] += 1
                v["verified"] += 1 if w.verified_at else 0
    return {"similar": out, "vendors_in_similar_cases": list(vendors.values()), "searched": len(rows),
            "method": "Words shared with resolved requests of the last two years, plus same unit and category. It is a text match, not AI and not a diagnosis.",
            "note": ("No resolved request is similar enough." if not out else
                     "These are records of what happened before. They do not show that the same fix will work again. Vendors are listed because they did the work, not because they are recommended.")}


def cost_reference(db: Session, ctx, req: MaintenanceRequest) -> dict:
    cat = req.category
    if not cat:
        return {"available": False, "category": None, "reason": "Set a category on the request first; costs are compared within a category.", "records": []}
    rows = db.scalars(_base(db, ctx, ctx.org_id).where(MaintenanceRequest.category == cat, MaintenanceRequest.id != req.id, MaintenanceRequest.status.in_(RESOLVED))).all()
    recs = []
    for r in rows:
        for w in r.work_orders:
            if w.actual_cost_cents is not None and w.status in ("completed", "verified"):
                recs.append({"request_id": r.id, "title": r.title, "link": f"/requests/{r.id}", "property_id": r.unit.property_id,
                             "property": r.unit.property.name, "vendor": w.vendor.name if w.vendor else None, "cost_cents": w.actual_cost_cents, "verified": w.verified_at is not None})

    def summarize(items):
        v = sorted(i["cost_cents"] for i in items)
        if len(v) < MIN_COSTS:
            return {"count": len(v), "shown": False, "note": f"Only {len(v)} recorded cost(s); a range needs at least {MIN_COSTS}."}
        return {"count": len(v), "shown": True, "min_cents": v[0], "median_cents": int(statistics.median(v)), "max_cents": v[-1]}

    here = [i for i in recs if i["property_id"] == req.unit.property_id]
    return {"available": True, "category": cat, "all_properties": summarize(recs), "this_property": summarize(here),
            "records": sorted(recs, key=lambda i: -i["request_id"])[:20],
            "method": "Recorded actual costs of completed work orders in the same category. This is a reference to your own history, not a quote or a prediction.",
            "limits": ["Jobs differ in scope; the range does not account for size, parts or access.", "Work orders without a recorded actual cost are not included and nothing is estimated for them.",
                       "Obtain a vendor quote before approving spend."]}


# ------------------------------------------------------------------ potential risks
def risks(db: Session, ctx, property_id: Optional[int] = None) -> dict:
    now = utcnow()
    rows = db.scalars(_base(db, ctx, ctx.org_id).where(MaintenanceRequest.created_at >= now - timedelta(days=60)).limit(5000)).all()
    if property_id:
        rows = [r for r in rows if r.unit.property_id == property_id]
    found = []

    # 1. safety wording in a request that has not been picked up
    for r in rows:
        if r.status in ("new", "under_review", "approved") and (now - r.created_at) >= timedelta(hours=4):
            t = rules.triage(r.title, r.description)
            if t.safety_concern:
                found.append({"key": f"safety_open:{r.id}", "rule": "safety_wording_unactioned", "title": "Safety wording in a request that has not been assigned",
                              "why": f"The text matches: {', '.join(s.label for s in t.signals if s.safety)}. It has been {status_age(now - r.created_at)} in status '{r.status}'.",
                              "records": [_ref(r)], "action": "A person should read it now and confirm whether it is urgent.", "level": "high"})
    # 2. water-related wording repeated in one unit
    by_unit: dict[int, list] = {}
    for r in rows:
        if {s.id for s in rules.triage(r.title, r.description).signals} & WATER:
            by_unit.setdefault(r.unit_id, []).append(r)
    for uid, rs in by_unit.items():
        if len(rs) >= 2:
            found.append({"key": f"water_unit:{uid}", "rule": "water_wording_repeated_in_unit", "title": "Water-related requests repeated in one unit",
                          "why": f"{len(rs)} requests in unit {rs[0].unit.unit_number} within 60 days mention leaks, damp, mould or water loss. Repeated water problems can come from a source that has not been found.",
                          "records": [_ref(r) for r in rs[:6]], "action": "Consider an inspection to look for the source and any hidden damage.", "level": "watch"})
    # 3. water-related wording across several units of one property
    by_prop: dict[int, dict[int, list]] = {}
    for uid, rs in by_unit.items():
        for r in rs:
            if r.created_at >= now - timedelta(days=30):
                by_prop.setdefault(r.unit.property_id, {}).setdefault(uid, []).append(r)
    for pid, units in by_prop.items():
        if len(units) >= 3:
            rs = [r for v in units.values() for r in v]
            found.append({"key": f"water_building:{pid}", "rule": "water_wording_across_units", "title": "Water-related requests across several units",
                          "why": f"{len(units)} units of {rs[0].unit.property.name} reported water-related problems in 30 days. It may be shared plumbing, or coincidence.",
                          "records": [_ref(r) for r in rs[:8]], "action": "Ask a plumber or the building engineer to check shared lines.", "level": "watch"})
    # 4. critical SLA alerts that are still open
    stmt = select(SLAAlert).where(SLAAlert.org_id == ctx.org_id, SLAAlert.resolved_at.is_(None), SLAAlert.severity == "critical")
    c = request_clause(db, ctx, SLAAlert.request_id)
    if c is not None:
        stmt = stmt.where(c)
    alerts = db.scalars(stmt).all()
    if alerts:
        reqs = {r.id: r for r in db.scalars(_base(db, ctx, ctx.org_id).where(MaintenanceRequest.id.in_([a.request_id for a in alerts]))).all()}
        recs = [_ref(reqs[a.request_id]) for a in alerts if a.request_id in reqs and (not property_id or reqs[a.request_id].unit.property_id == property_id)]
        if recs:
            found.append({"key": "sla_critical", "rule": "critical_sla_alerts_open", "title": "Critical service-level alerts are open",
                          "why": f"{len(recs)} request(s) have an unresolved critical alert (see the Attention page for the measurements).", "records": recs[:8],
                          "action": "Work the Attention list from the top.", "level": "high"})
    order = {"high": 0, "watch": 1}
    found.sort(key=lambda f: (order[f["level"]], f["key"]))
    return {"label": "Potential risks", "risks": found, "total": len(found), "window_days": 60,
            "method": "Fixed rules over recent requests and open alerts. A potential risk is something worth a person's attention, not a prediction that anything will fail.",
            "not_covered": ["Weather, building age, equipment condition and inspections are not recorded in Propvera, so no rule uses them.", "No rule matching does not mean there is no risk."]}


def status_age(delta) -> str:
    h = int(delta.total_seconds() // 3600)
    return f"{h} hours" if h < 48 else f"{h // 24} days"
