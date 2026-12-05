"""SLA monitoring and delay detection.

Everything here is a rule over real timestamps and the organization's own policy (``OrganizationSettings.sla_policy``
and ``due_hours``). There is no model and no score. Each alert stores the measurements that triggered it, and the
ordering of the attention list is a documented sort (severity, then request priority, then how late), not a number.

Severity rules
  critical  an emergency request is overdue, stalled, unassigned or its vendor has not started;
            or a high-priority request is overdue by 24 hours or more; or anything is overdue by 72 hours or more
  warning   other overdue, stalled, unassigned, vendor-not-started, or unreviewed for twice the allowed time
  notice    due soon, unreviewed, awaiting verification
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..models import (SLA_POLICY_DEFAULT, MaintenanceRequest, OrganizationSettings, RequestEvent, SLAAlert, Unit,
                      WorkOrder, WorkOrderEvent, utcnow)
from .notify import notify_capability
from .workflow import OPEN_FOR_OVERDUE

KINDS = ("overdue", "due_soon", "stalled", "unreviewed", "unassigned", "vendor_not_started", "awaiting_verification")
KIND_LABELS = {"overdue": "Overdue", "due_soon": "Due soon", "stalled": "Stalled", "unreviewed": "Not reviewed",
               "unassigned": "No vendor assigned", "vendor_not_started": "Vendor has not started",
               "awaiting_verification": "Waiting for verification"}
SEV_RANK = {"critical": 0, "warning": 1, "notice": 2}
PRI_RANK = {"emergency": 0, "high": 1, "normal": 2, "low": 3, None: 4}
STALL_STATUSES = ("under_review", "approved", "waiting_for_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts")
ESCALATE_TO = {"critical": "Property manager or owner, today", "warning": "Maintenance coordinator, then property manager",
               "notice": "Maintenance coordinator"}
_last_scan: dict[int, datetime] = {}


def policy_of(settings: Optional[OrganizationSettings]) -> dict:
    base = {k: (dict(v) if isinstance(v, dict) else v) for k, v in SLA_POLICY_DEFAULT.items()}
    for k, v in ((settings.sla_policy if settings else None) or {}).items():
        if k in base:
            base[k] = {**base[k], **v} if isinstance(base[k], dict) and isinstance(v, dict) else v
    return base


def _h(a: datetime, b: datetime) -> float:
    return (a - b).total_seconds() / 3600


def _sev_up(sev: str) -> str:
    return {"notice": "warning", "warning": "critical", "critical": "critical"}[sev]


def _worse(a: str, b: str) -> str:
    return a if SEV_RANK[a] <= SEV_RANK[b] else b


def _recommend(kind: str, sev: str, r: MaintenanceRequest, w: Optional[WorkOrder]) -> str:
    v = w.vendor if (w is not None and w.vendor) else None
    contact = f"{v.name}" + (f" on {v.phone}" if v.phone else "") if v else None
    if kind == "overdue":
        return (f"Call {contact} now for a firm completion time and record it on the request. " if contact else
                "No vendor is working on this. Assign one now. ") + (
            "If there is no firm time today, review other vendors for this category (see vendor matches)." if sev == "critical" else
            "If it cannot be done soon, tell the tenant and move the due date with a note.")
    if kind == "due_soon":
        return "Confirm the work is on track" + (f" with {contact}" if contact else " and assign a vendor if none is working on it") + " before the due date."
    if kind == "stalled":
        return "Nothing has been recorded on this request for a while. Check the current state" + (f" with {contact}" if contact else "") + " and add a note, even if the answer is 'still waiting'."
    if kind == "unreviewed":
        return "Review the request, set its category and priority, then approve or cancel it."
    if kind == "unassigned":
        return "Create a work order and assign a vendor. Vendor matches for this category are on the request page."
    if kind == "vendor_not_started":
        return (f"Contact {contact} to confirm the visit date." if contact else "Confirm the visit date with the vendor.") + " If they cannot attend, reassign the work order."
    return "A person must check the completed work. Open the verification queue."


def _findings(r: MaintenanceRequest, ws: list[WorkOrder], last_activity: datetime, wo_assigned_at: dict[int, datetime],
              p: dict, now: datetime) -> list[dict]:
    out: list[dict] = []
    pri = r.priority
    key = pri or "normal"
    active_wo = next((w for w in reversed(ws) if w.status not in ("cancelled", "verified") and w.vendor_id), None)

    def add(kind, sev, evidence, w=None):
        out.append({"kind": kind, "severity": sev, "work_order": w, "evidence": evidence})

    if r.status in OPEN_FOR_OVERDUE and r.due_date:
        if r.due_date < now:
            late = _h(now, r.due_date)
            sev = "critical" if (pri == "emergency" or (pri == "high" and late >= 24) or late >= 72) else "warning"
            add("overdue", sev, {"due_date": r.due_date.isoformat(), "hours_over": round(late, 1), "priority": pri, "status": r.status}, active_wo)
        else:
            start = r.reviewed_at or r.created_at
            window = _h(r.due_date, start)
            used = _h(now, start) / window if window > 0 else 1.0
            if used * 100 >= p["warn_percent"]:
                left = _h(r.due_date, now)
                add("due_soon", "warning" if (pri == "emergency" or left < 4) else "notice",
                    {"due_date": r.due_date.isoformat(), "hours_left": round(left, 1), "window_used_percent": round(used * 100),
                     "warn_percent": p["warn_percent"], "priority": pri}, active_wo)
    if r.status == "new":
        age = _h(now, r.created_at)
        if age > p["review_hours"]:
            add("unreviewed", "warning" if age > 2 * p["review_hours"] else "notice",
                {"hours_waiting": round(age, 1), "allowed_hours": p["review_hours"]})
    if r.status == "approved" and r.reviewed_at and not any(w.status not in ("cancelled",) for w in ws):
        allowed = p["assign_hours"].get(key, 24)
        age = _h(now, r.reviewed_at)
        if age > allowed:
            sev = "critical" if pri == "emergency" else "warning"
            add("unassigned", sev, {"hours_since_approval": round(age, 1), "allowed_hours": allowed, "priority": pri})
    if r.status in STALL_STATUSES:
        allowed = p["stalled_hours"].get(key, 72)
        idle = _h(now, last_activity)
        if idle > allowed:
            sev = "critical" if (pri == "emergency" or (pri == "high" and idle > 2 * allowed)) else "warning"
            add("stalled", sev, {"hours_idle": round(idle, 1), "allowed_hours": allowed, "last_activity": last_activity.isoformat(), "priority": pri}, active_wo)
    for w in ws:
        if w.status in ("assigned", "scheduled") and w.vendor_id:
            since = wo_assigned_at.get(w.id, w.created_at)
            allowed = p["start_hours"].get(key, 72)
            missed = w.scheduled_for and w.scheduled_for + timedelta(hours=2) < now
            waited = _h(now, since)
            if missed or waited > allowed:
                add("vendor_not_started", "critical" if pri == "emergency" else "warning",
                    {"hours_since_assignment": round(waited, 1), "allowed_hours": allowed, "priority": pri,
                     "scheduled_for": w.scheduled_for.isoformat() if w.scheduled_for else None,
                     "visit_time_passed": bool(missed)}, w)
        if w.status == "completed" and w.completed_at:
            waited = _h(now, w.completed_at)
            if waited > p["verify_hours"]:
                add("awaiting_verification", "warning" if waited > 2 * p["verify_hours"] else "notice",
                    {"hours_waiting": round(waited, 1), "allowed_hours": p["verify_hours"], "completed_at": w.completed_at.isoformat()}, w)
    return out


def scan(db: Session, org_id: int, now: Optional[datetime] = None) -> dict:
    """Detect delays now. Opens new alerts, updates existing ones, resolves alerts whose condition has cleared."""
    now = now or utcnow()
    settings = db.scalar(select(OrganizationSettings).where(OrganizationSettings.org_id == org_id))
    p = policy_of(settings)
    reqs = db.scalars(select(MaintenanceRequest).where(
        MaintenanceRequest.org_id == org_id, MaintenanceRequest.status.in_(OPEN_FOR_OVERDUE + ("completed",)))
        .options(selectinload(MaintenanceRequest.unit), selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor))).all()
    ids = [r.id for r in reqs]
    last_req = dict(db.execute(select(RequestEvent.request_id, func.max(RequestEvent.created_at)).where(
        RequestEvent.org_id == org_id, RequestEvent.request_id.in_(ids)).group_by(RequestEvent.request_id)).all()) if ids else {}
    wo_ids = [w.id for r in reqs for w in r.work_orders]
    last_wo = dict(db.execute(select(WorkOrderEvent.work_order_id, func.max(WorkOrderEvent.created_at)).where(
        WorkOrderEvent.org_id == org_id, WorkOrderEvent.work_order_id.in_(wo_ids)).group_by(WorkOrderEvent.work_order_id)).all()) if wo_ids else {}
    assigned_at = dict(db.execute(select(WorkOrderEvent.work_order_id, func.max(WorkOrderEvent.created_at)).where(
        WorkOrderEvent.org_id == org_id, WorkOrderEvent.work_order_id.in_(wo_ids), WorkOrderEvent.to_status == "assigned")
        .group_by(WorkOrderEvent.work_order_id)).all()) if wo_ids else {}

    open_alerts = {(a.kind, a.request_id, a.work_order_id): a for a in db.scalars(select(SLAAlert).where(
        SLAAlert.org_id == org_id, SLAAlert.resolved_at.is_(None)))}
    seen: set = set()
    opened = updated = 0
    for r in reqs:
        acts = [x for x in [last_req.get(r.id), r.created_at] + [last_wo.get(w.id) for w in r.work_orders] if x]
        last = max(acts)
        for f in _findings(r, list(r.work_orders), last, assigned_at, p, now):
            w = f["work_order"]
            key = (f["kind"], r.id, w.id if w else None)
            seen.add(key)
            rec = _recommend(f["kind"], f["severity"], r, w)
            ev = {**f["evidence"], "escalate_to": ESCALATE_TO[f["severity"]], "title": r.title}
            a = open_alerts.get(key)
            if a is None:
                a = SLAAlert(org_id=org_id, property_id=r.unit.property_id, request_id=r.id, work_order_id=w.id if w else None,
                             vendor_id=w.vendor_id if w else None, kind=f["kind"], severity=f["severity"], peak_severity=f["severity"],
                             first_seen_at=now, last_seen_at=now, evidence=ev, recommendation=rec)
                db.add(a)
                opened += 1
                if f["severity"] == "critical" and f["kind"] != "overdue":  # overdue already has its own notification
                    notify_capability(db, org_id, "workorder.manage", "overdue", f"{KIND_LABELS[f['kind']]}: {r.title}",
                                      rec, f"/requests/{r.id}", dedupe_key=f"sla:{f['kind']}:{r.id}:{w.id if w else 0}",
                                      property_id=r.unit.property_id)
            else:
                a.last_seen_at, a.evidence, a.recommendation = now, ev, rec
                a.vendor_id = w.vendor_id if w else None
                a.severity = f["severity"]
                a.peak_severity = _worse(a.peak_severity, f["severity"])
                updated += 1
    resolved = 0
    for key, a in open_alerts.items():
        if key not in seen:
            a.resolved_at = now
            resolved += 1
    db.commit()
    _last_scan[org_id] = now
    return {"opened": opened, "updated": updated, "resolved": resolved, "scanned_requests": len(reqs), "at": now}


def ensure_fresh(db: Session, org_id: int, max_age_s: int = 60) -> datetime:
    last = _last_scan.get(org_id)
    now = utcnow()
    if last is None or (now - last).total_seconds() > max_age_s:
        scan(db, org_id, now)
        return now
    return last


def sort_key(a: SLAAlert, pri: Optional[str]):
    over = (a.evidence or {}).get("hours_over") or (a.evidence or {}).get("hours_idle") or (a.evidence or {}).get("hours_waiting") or 0
    return (SEV_RANK[a.severity], PRI_RANK.get(pri, 4), -float(over), a.id)


SORT_EXPLANATION = "Sorted by severity (critical first), then request priority (emergency first), then how long past the allowed time."


def compliance(db: Session, org_id: int, since: datetime, until: Optional[datetime] = None, request_filter=None) -> dict:
    """Of requests resolved in the period that had a due date, how many were completed on or before it.

    'Resolved' = the earliest of completed_at, verified_at, closed_at. Requests without a due date are counted
    separately and excluded from the rate. A rate is only reported when there are at least 5 measurable requests.
    """
    until = until or utcnow()
    q = select(MaintenanceRequest).where(MaintenanceRequest.org_id == org_id,
                                         MaintenanceRequest.status.in_(("completed", "verified", "closed")))
    if request_filter is not None:
        q = q.where(request_filter)
    met = missed = no_due = 0
    for r in db.scalars(q):
        done = min([t for t in (r.completed_at, r.verified_at, r.closed_at) if t], default=None)
        if done is None or done < since or done > until:
            continue
        if r.due_date is None:
            no_due += 1
        elif done <= r.due_date:
            met += 1
        else:
            missed += 1
    n = met + missed
    return {"met": met, "missed": missed, "no_due_date": no_due, "measured": n,
            "rate_percent": round(100 * met / n, 1) if n >= 5 else None,
            "note": None if n >= 5 else "Fewer than 5 resolved requests with a due date in this period, so no rate is shown."}
