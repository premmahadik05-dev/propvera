"""Vendor matching from REAL data only. Transparent points, no invented ratings, no assignment.

Propvera does not store vendor ratings or feedback, so none are shown or used. Everything below is computed from the vendor
directory and from the organization's own work orders. A person must still assign the vendor (and approve spend above the threshold).
"""
from __future__ import annotations

import statistics
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import MaintenanceRequest, Vendor, WorkOrder

CATEGORY_TRADES = {
    "plumbing": (["plumber"], ["handyman"]), "electrical": (["electrician"], ["handyman"]), "hvac": (["hvac_technician"], []),
    "appliance": (["appliance_repair"], ["handyman"]), "structural": (["general_contractor"], ["handyman"]), "roofing": (["roofer"], ["general_contractor"]),
    "pest_control": (["pest_control"], []), "locks_security": (["locksmith"], []), "flooring": (["flooring"], ["general_contractor"]),
    "painting": (["painter"], ["handyman"]), "landscaping": (["landscaper"], []), "general": (["handyman", "general_contractor"], []), "other": (["handyman"], ["general_contractor"]),
}
ACTIVE = ("open", "pending_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts")
DONE = ("completed", "verified")


def _norm(s: str) -> str:
    return " ".join((s or "").lower().replace(",", " ").split())


def _area_match(areas: str, prop) -> str:
    """'match' | 'unrecorded' | 'outside'. Plain text containment against the property's city, region, postal code or name."""
    a = _norm(areas)
    if not a:
        return "unrecorded"
    for key in (prop.city, prop.region, prop.postal_code, prop.name):
        k = _norm(key)
        if k and k in a:
            return "match"
    return "outside"


def match(db: Session, org_id: int, r: MaintenanceRequest, category: str | None, now: datetime) -> dict:
    prop = r.unit.property
    notes: list[str] = []
    if not category or category not in CATEGORY_TRADES:
        return {"category": category, "recommended": [], "alternatives": [], "limited": True,
                "notes": ["Choose a category first. Vendors are matched on trade, and this request has no category yet."], "basis": _basis()}
    primary, fallback = CATEGORY_TRADES[category]
    vendors = db.scalars(select(Vendor).where(Vendor.org_id == org_id, Vendor.archived_at.is_(None), Vendor.is_active.is_(True))).all()
    cands = []
    for v in vendors:
        trades = {t.trade for t in v.trades}
        tm = "primary" if trades & set(primary) else "fallback" if trades & set(fallback) else None
        if tm:
            cands.append((v, tm))
    if not cands:
        return {"category": category, "recommended": [], "alternatives": [], "limited": True,
                "notes": [f"No active vendor in your directory lists a matching trade ({', '.join(primary)}). Add a vendor with that trade."], "basis": _basis()}
    wos = db.scalars(select(WorkOrder).where(WorkOrder.org_id == org_id, WorkOrder.vendor_id.in_([v.id for v, _ in cands]))).all()
    reqs = {x.id: x for x in db.scalars(select(MaintenanceRequest).where(MaintenanceRequest.org_id == org_id, MaintenanceRequest.id.in_({w.request_id for w in wos}))).all()} if wos else {}
    rows = []
    for v, tm in cands:
        mine = [w for w in wos if w.vendor_id == v.id]
        active = [w for w in mine if w.status in ACTIVE]
        done = [w for w in mine if w.status in DONE and w.completed_at]
        hours = [(w.completed_at - w.created_at).total_seconds() / 3600 for w in done]
        same_cat = [w for w in done if reqs.get(w.request_id) is not None and reqs[w.request_id].category == category]
        costs = [w.actual_cost_cents for w in done if w.actual_cost_cents]
        upcoming = sorted({w.scheduled_for.date().isoformat() for w in active if w.scheduled_for and w.scheduled_for >= now})
        area = _area_match(v.service_areas, prop)
        rows.append({"v": v, "tm": tm, "active": len(active), "done": len(done), "same_cat": len(same_cat), "median_h": round(statistics.median(hours), 1) if hours else None,
                     "avg_cost": round(sum(costs) / len(costs)) if costs else None, "upcoming": upcoming, "area": area})
    med_all = [x["median_h"] for x in rows if x["median_h"] is not None and x["done"] >= 2]
    pool = statistics.median(med_all) if len(med_all) >= 2 else None
    out = []
    for x in rows:
        pts = {}
        pts["Trade"] = 40 if x["tm"] == "primary" else 20
        pts["Service area"] = {"match": 20, "unrecorded": 8, "outside": -10}[x["area"]]
        pts["Current workload"] = max(0, 15 - 4 * x["active"])
        pts["Job history in this category"] = 15 if x["same_cat"] >= 3 else 8 if x["same_cat"] >= 1 else 4 if x["done"] else 0
        pts["Speed vs your other candidates"] = 5 if (pool is not None and x["done"] >= 2 and x["median_h"] is not None and x["median_h"] < pool) else 0
        why = [("Lists the right trade for " if x['tm'] == 'primary' else "Lists a related (fallback) trade for ") + category.replace('_', ' ') + '.']
        why.append({"match": f"Service area matches {prop.city or prop.name}.", "unrecorded": "No service area recorded, so location fit is unknown.",
                    "outside": f"Recorded service area does not mention {prop.city or prop.name}."}[x["area"]])
        why.append(f"{x['active']} active work order(s) right now." if x["active"] else "No active work orders right now.")
        if x["done"]:
            why.append(f"{x['done']} completed job(s) on record" + (f", {x['same_cat']} in this category" if x["same_cat"] else "") + (f"; median {x['median_h']} h from work order created to completed" if x["median_h"] is not None else "") + ".")
        else:
            why.append("No completed jobs on record, so there is no performance history.")
        conflicts = [f"Already scheduled on {d}" for d in x["upcoming"]]
        v = x["v"]
        out.append({"vendor_id": v.id, "name": v.name, "score": sum(pts.values()), "points": pts, "why": why, "scheduling": conflicts,
                    "availability_note": v.availability_notes or None, "active_work_orders": x["active"], "completed_jobs": x["done"],
                    "median_completion_hours": x["median_h"], "average_actual_cost_cents": x["avg_cost"], "service_area_fit": x["area"]})
    out.sort(key=lambda o: (-o["score"], o["name"].lower()))
    if sum(1 for o in out if o["completed_jobs"]) == 0:
        notes.append("No candidate has completed work on record, so this ranking rests on trade, area and workload only.")
    if any(o["service_area_fit"] == "unrecorded" for o in out):
        notes.append("Some vendors have no service area recorded. Add one to improve matching.")
    return {"category": category, "recommended": out[:3], "alternatives": out[3:8], "limited": bool(notes), "notes": notes, "basis": _basis()}


def _basis() -> dict:
    return {"method": "transparent rule points, not a probability and not AI",
            "uses": ["vendor trades", "vendor service-area text", "this organization's work orders (active, completed, completion times, cost)"],
            "does_not_use": ["ratings or feedback (not stored by Propvera)", "live availability or calendars (only the free-text note and scheduled dates are shown)"],
            "approval": "Nothing is assigned here. A person assigns the vendor, and spend at or above the threshold needs a second person's approval."}
