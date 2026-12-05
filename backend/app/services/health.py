"""Explainable property health.

There is NO score. For each property Propvera reports a set of factors. Every factor shows the numbers it was computed
from, the rule that decides its status, the records behind it, and what to do about it. The overall "attention level" is
simply the worst status among the factors that could be assessed:

  action_needed  at least one factor is at 'action'
  watch          no factor is at 'action' and at least one is at 'watch'
  no_concerns    every assessed factor is 'ok'
  not_enough_data  fewer than 2 factors could be assessed

Factors that Propvera has no data for (inspections, asset records) are listed as 'no_data' and are never guessed.
This is a summary of rule results over recorded work. It is not a prediction and not a rating of physical condition.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import MaintenanceRequest, OrganizationSettings, Property, SLAAlert, Unit, WorkOrder
from . import recurring as rec
from . import sla
from .workflow import OPEN_FOR_OVERDUE, is_overdue

RULES = {
    "backlog": "Action if any open request is older than 30 days. Watch if any is older than 14 days.",
    "overdue": "Action if any request is critically overdue (emergency, or 72 hours or more late). Watch if any request is overdue.",
    "sla": "Uses requests resolved in the last 90 days that had a due date. Needs 5 or more. Action below 60% on time, watch below 80%.",
    "repeated": "Action if any strong recurring pattern exists at the property (work reopened, or a problem came back within 30 days). Watch if a moderate pattern exists.",
    "equipment": "Watch if the same equipment is named in 3 or more requests for one unit. Based on request text, because Propvera has no asset records.",
    "vendors": "Watch if a vendor has an open delay at this property, or finished 40% or more of at least 5 recent jobs after their due date.",
    "verification": "Watch if completed work has waited longer than your verification time without a person verifying it.",
    "inspections": "Propvera has no inspection records, so this is not assessed.",
}
ORDER = {"ok": 0, "unknown": 0, "no_data": 0, "watch": 1, "action": 2}


def _f(key, label, status, measure, values=None, records=None, actions=None):
    return {"key": key, "label": label, "status": status, "measure": measure, "values": values or {}, "records": records or [],
            "rule": RULES[key], "actions": actions or []}


def _req(r: MaintenanceRequest, extra: str = "") -> dict:
    return {"id": r.id, "title": r.title, "status": r.status, "priority": r.priority, "unit_number": r.unit.unit_number, "link": f"/requests/{r.id}", "detail": extra}


def assess(db: Session, org_id: int, prop: Property, now: datetime) -> dict:
    settings = db.scalar(select(OrganizationSettings).where(OrganizationSettings.org_id == org_id))
    pol = sla.policy_of(settings)
    reqs = list(db.scalars(select(MaintenanceRequest).join(Unit, MaintenanceRequest.unit_id == Unit.id)
                           .where(MaintenanceRequest.org_id == org_id, Unit.property_id == prop.id)
                           .options(selectinload(MaintenanceRequest.unit), selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor))))
    units = list(db.scalars(select(Unit).where(Unit.property_id == prop.id, Unit.archived_at.is_(None))))
    open_ = [r for r in reqs if r.status in OPEN_FOR_OVERDUE or r.status == "completed"]
    factors = []

    # 1. backlog
    ages = sorted([((now - r.created_at).days, r) for r in open_], key=lambda x: (x[0], x[1].id))
    oldest = ages[-1] if ages else None
    st = "ok" if not oldest or oldest[0] <= 14 else ("watch" if oldest[0] <= 30 else "action")
    old = [(d, r) for d, r in ages if d > 14][-5:]
    factors.append(_f("backlog", "Maintenance backlog", st,
                      f"{len(open_)} open request{'s' if len(open_) != 1 else ''} across {len(units)} unit{'s' if len(units) != 1 else ''}" + (f"; the oldest is {oldest[0]} days old." if oldest else "."),
                      {"open": len(open_), "units": len(units), "oldest_days": oldest[0] if oldest else None},
                      [_req(r, f"{d} days old") for d, r in reversed(old)],
                      ["Review the oldest open requests and either schedule them or record why they are waiting."] if st != "ok" else []))

    # 2. overdue
    od = [r for r in reqs if is_overdue(r, now)]
    crit = [r for r in od if r.priority == "emergency" or (now - r.due_date).total_seconds() >= 72 * 3600]
    st = "action" if crit else ("watch" if od else "ok")
    factors.append(_f("overdue", "Overdue work", st, f"{len(od)} overdue, {len(crit)} critically overdue." if od else "Nothing is overdue.",
                      {"overdue": len(od), "critical": len(crit)},
                      [_req(r, f"due {r.due_date:%b %d}") for r in sorted(od, key=lambda x: x.due_date)[:5]],
                      ["Open Operational attention for the suggested next step on each overdue request."] if od else []))

    # 3. SLA performance (90 days)
    comp = sla.compliance(db, org_id, now - timedelta(days=90), now, request_filter=MaintenanceRequest.unit_id.in_(select(Unit.id).where(Unit.property_id == prop.id)))
    if comp["rate_percent"] is None:
        factors.append(_f("sla", "SLA performance (90 days)", "unknown", f"Not enough data: {comp['measured']} resolved request{'s' if comp['measured'] != 1 else ''} with a due date.", comp))
    else:
        rate = comp["rate_percent"]
        st = "action" if rate < 60 else "watch" if rate < 80 else "ok"
        factors.append(_f("sla", "SLA performance (90 days)", st, f"{rate}% completed on time ({comp['met']} on time, {comp['missed']} late).", comp, [],
                          ["Look at which categories finish late in Analytics, and whether due-date settings are realistic."] if st != "ok" else []))

    # 4 + 5. repeated issues and equipment (text based)
    pats = rec.detect(db, org_id, now, days=180, property_id=prop.id, scope_clause=None)
    pats = rec.apply_reviews(db, org_id, pats, include_reviewed=False)
    core = [p for p in pats if p["type"] != "equipment_mentioned"]
    strong = [p for p in core if p["strength"] == "strong"]
    mod = [p for p in core if p["strength"] == "moderate"]
    st = "action" if strong else "watch" if mod else "ok"
    factors.append(_f("repeated", "Repeated issues (180 days)", st, f"{len(strong)} strong and {len(mod)} moderate recurring pattern{'s' if len(strong) + len(mod) != 1 else ''}." if core else "No recurring patterns found.",
                      {"strong": len(strong), "moderate": len(mod), "weak": len(core) - len(strong) - len(mod)},
                      [{"id": None, "title": p["title"], "status": p["strength"], "priority": None, "unit_number": "", "link": "/recurring", "detail": p["why"]} for p in (strong + mod)[:5]],
                      ["Review the patterns in Recurring issues. For repeat fixes, ask for a root-cause note and consider an inspection."] if st != "ok" else []))
    eq = [p for p in pats if p["type"] == "equipment_mentioned" and p["count"] >= 3]
    factors.append(_f("equipment", "Equipment history (from request text)", "watch" if eq else "ok",
                      f"{len(eq)} piece{'s' if len(eq) != 1 else ''} of equipment named in 3 or more requests for the same unit." if eq else "No equipment is named repeatedly. Propvera has no asset records, so this reflects request text only.",
                      {"items": len(eq)}, [{"id": None, "title": p["title"], "status": p["strength"], "priority": None, "unit_number": "", "link": "/recurring", "detail": p["why"]} for p in eq[:5]],
                      ["Consider inspecting or replacing equipment that keeps being reported."] if eq else []))

    # 6. vendors
    alerts = list(db.scalars(select(SLAAlert).where(SLAAlert.org_id == org_id, SLAAlert.property_id == prop.id, SLAAlert.resolved_at.is_(None), SLAAlert.vendor_id.is_not(None))))
    since = now - timedelta(days=90)
    stats: dict[int, dict] = defaultdict(lambda: {"name": "", "n": 0, "late": 0, "alerts": 0})
    for r in reqs:
        for w in r.work_orders:
            if w.vendor_id and w.completed_at and w.completed_at >= since and r.due_date:
                s = stats[w.vendor_id]
                s["name"] = w.vendor.name if w.vendor else str(w.vendor_id)
                s["n"] += 1
                s["late"] += 1 if w.completed_at > r.due_date else 0
    for a in alerts:
        s = stats[a.vendor_id]
        s["alerts"] += 1
        if not s["name"]:
            w = next((w for r in reqs for w in r.work_orders if w.vendor_id == a.vendor_id), None)
            s["name"] = w.vendor.name if w and w.vendor else str(a.vendor_id)
    flagged = {vid: s for vid, s in stats.items() if s["alerts"] or (s["n"] >= 5 and s["late"] / s["n"] >= 0.4)}
    factors.append(_f("vendors", "Vendor performance at this property", "watch" if flagged else "ok",
                      "; ".join(f"{s['name']}: {s['alerts']} open delay(s)" + (f", {s['late']} of {s['n']} recent jobs late" if s["n"] >= 3 else "") for s in flagged.values()) if flagged else "No vendor has an open delay or a high share of late jobs here.",
                      {"vendors": [{"vendor_id": vid, **s, "late_share_percent": round(100 * s["late"] / s["n"]) if s["n"] >= 5 else None} for vid, s in stats.items()]},
                      [], ["Check the flagged vendors in Operational attention and consider vendor matches for new work."] if flagged else []))

    # 7. verification wait
    waiting = [w for r in reqs for w in r.work_orders if w.status == "completed" and w.completed_at and (now - w.completed_at).total_seconds() / 3600 > pol["verify_hours"]]
    factors.append(_f("verification", "Verification backlog", "watch" if waiting else "ok",
                      f"{len(waiting)} completed work order{'s' if len(waiting) != 1 else ''} waiting more than {pol['verify_hours']} hours for a person to verify." if waiting else "Completed work is being verified on time.",
                      {"waiting": len(waiting)}, [_req(w.request, f"completed {w.completed_at:%b %d}") for w in waiting[:5]],
                      ["Open the verification queue."] if waiting else []))
    # 8. inspections (no data)
    factors.append(_f("inspections", "Inspection records", "no_data", "Not assessed: Propvera does not store inspection records."))

    assessed = [f for f in factors if f["status"] in ("ok", "watch", "action")]
    worst = max((ORDER[f["status"]] for f in assessed), default=0)
    level = "not_enough_data" if len(assessed) < 2 else "action_needed" if worst == 2 else "watch" if worst == 1 else "no_concerns"
    actions = []
    for f in sorted(factors, key=lambda x: -ORDER[x["status"]]):
        if f["status"] in ("watch", "action"):
            actions += [{"factor": f["label"], "status": f["status"], "action": a} for a in f["actions"]]
    return {"property_id": prop.id, "property_name": prop.name, "city": prop.city, "units": len(units), "attention_level": level, "factors": factors,
            "recommended_actions": actions, "assessed": len(assessed), "not_assessed": [f["label"] for f in factors if f["status"] in ("no_data", "unknown")],
            "disclaimer": "A summary of rule results over recorded work. It is not a score, a prediction, or a rating of the building's physical condition."}
