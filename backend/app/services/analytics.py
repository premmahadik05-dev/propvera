"""Operational analytics computed from the organization's own records. No estimates, no projections.

Every figure is a count, sum, median or mean of recorded values. Medians and means are only reported with the number of
records behind them, and are withheld (None) when fewer than 3 records exist. Requests without a recorded value are
counted in ``data_quality`` instead of being guessed.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..models import MaintenanceRequest, Unit, Vendor, WorkOrder, WorkOrderEvent, Property
from . import sla
from .workflow import OPEN_FOR_OVERDUE, is_overdue

MIN_N = 3
ROW_CAP = 20000
ACTIVE_WO = ("assigned", "scheduled", "in_progress", "waiting_for_parts")


def _stat(vals: list[float]) -> dict:
    n = len(vals)
    if n < MIN_N:
        return {"n": n, "median": None, "mean": None}
    return {"n": n, "median": round(statistics.median(vals), 1), "mean": round(sum(vals) / n, 1)}


def _bucket(d: datetime, gran: str) -> str:
    d = d.astimezone(timezone.utc)
    if gran == "month":
        return f"{d:%Y-%m}"
    mon = (d - timedelta(days=d.weekday())).date()
    return mon.isoformat()


def _buckets(start: datetime, end: datetime, gran: str) -> list[str]:
    out, cur = [], start
    seen = set()
    while cur <= end + timedelta(days=1):
        b = _bucket(cur, gran)
        if b not in seen:
            seen.add(b); out.append(b)
        cur += timedelta(days=7 if gran == "week" else 28)
    last = _bucket(end, gran)
    if last not in seen:
        out.append(last)
    return sorted(set(out))


def resolved(r: MaintenanceRequest) -> Optional[datetime]:
    return min([t for t in (r.completed_at, r.verified_at, r.closed_at) if t], default=None)


def compute(db: Session, org_id: int, start: datetime, end: datetime, now: datetime, scope_clause=None, property_id: Optional[int] = None,
            category: Optional[str] = None, priority: Optional[str] = None, vendor_id: Optional[int] = None) -> dict:
    span = (end - start).days
    gran = "week" if span <= 120 else "month"
    q = (select(MaintenanceRequest).join(Unit, MaintenanceRequest.unit_id == Unit.id)
         .where(MaintenanceRequest.org_id == org_id)
         .options(selectinload(MaintenanceRequest.unit).selectinload(Unit.property), selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor)))
    if scope_clause is not None:
        q = q.where(scope_clause)
    if property_id:
        q = q.where(Unit.property_id == property_id)
    if category:
        q = q.where(MaintenanceRequest.category == category)
    if priority:
        q = q.where(MaintenanceRequest.priority == priority)
    if vendor_id:
        q = q.where(MaintenanceRequest.id.in_(select(WorkOrder.request_id).where(WorkOrder.vendor_id == vendor_id, WorkOrder.status != "cancelled")))
    # everything created in the window, plus everything still open or resolved inside the window
    q = q.where(or_(MaintenanceRequest.created_at.between(start, end), MaintenanceRequest.status.in_(OPEN_FOR_OVERDUE + ("completed",)),
                    MaintenanceRequest.completed_at.between(start, end), MaintenanceRequest.closed_at.between(start, end),
                    MaintenanceRequest.verified_at.between(start, end))).limit(ROW_CAP + 1)
    reqs = list(db.scalars(q).unique())
    truncated = len(reqs) > ROW_CAP
    reqs = reqs[:ROW_CAP]
    buckets = _buckets(start, end, gran)
    in_created = [r for r in reqs if start <= r.created_at <= end]  # includes cancelled: it is a count of requests received
    created_by = Counter(_bucket(r.created_at, gran) for r in in_created)
    res_in = [(r, resolved(r)) for r in reqs if resolved(r) and start <= resolved(r) <= end]
    resolved_by = Counter(_bucket(t, gran) for _, t in res_in)
    volume = [{"bucket": b, "created": created_by.get(b, 0), "resolved": resolved_by.get(b, 0)} for b in buckets]

    # open and overdue right now (a snapshot, independent of the window)
    open_now = [r for r in reqs if r.status in OPEN_FOR_OVERDUE or r.status == "completed"]
    overdue_now = [r for r in reqs if is_overdue(r, now)]
    ages = [(now - r.created_at).total_seconds() / 86400 for r in open_now]
    age_buckets = {"0-2 days": sum(a <= 2 for a in ages), "3-7 days": sum(2 < a <= 7 for a in ages), "8-14 days": sum(7 < a <= 14 for a in ages), "15+ days": sum(a > 14 for a in ages)}

    # resolution time (created -> resolved), requests resolved in the window
    hrs = [(t - r.created_at).total_seconds() / 3600 for r, t in res_in]
    by_cat, by_pri = defaultdict(list), defaultdict(list)
    for (r, t), h in zip(res_in, hrs):
        by_cat[r.category or "uncategorized"].append(h)
        by_pri[r.priority or "unset"].append(h)
    resolution = {"overall": _stat(hrs), "by_category": {k: _stat(v) for k, v in sorted(by_cat.items())}, "by_priority": {k: _stat(v) for k, v in sorted(by_pri.items())},
                  "unit": "hours from reported to completed"}

    # SLA compliance in the window
    met = missed = no_due = 0
    for r, t in res_in:
        if r.due_date is None:
            no_due += 1
        elif t <= r.due_date:
            met += 1
        else:
            missed += 1
    n = met + missed
    compliance = {"met": met, "missed": missed, "no_due_date": no_due, "measured": n, "rate_percent": round(100 * met / n, 1) if n >= 5 else None,
                  "note": None if n >= 5 else "Fewer than 5 resolved requests with a due date, so no rate is shown."}

    # categories, with the previous equal-length period for comparison
    prev_start = start - (end - start)
    cat_now = Counter(r.category or "uncategorized" for r in in_created)
    prev_q = (select(MaintenanceRequest.category, func.count()).join(Unit, MaintenanceRequest.unit_id == Unit.id)
              .where(MaintenanceRequest.org_id == org_id, MaintenanceRequest.created_at >= prev_start, MaintenanceRequest.created_at < start))
    if scope_clause is not None:
        prev_q = prev_q.where(scope_clause)
    if property_id:
        prev_q = prev_q.where(Unit.property_id == property_id)
    if priority:
        prev_q = prev_q.where(MaintenanceRequest.priority == priority)
    cat_prev = Counter()
    for c, k in db.execute(prev_q.group_by(MaintenanceRequest.category)).all():
        cat_prev[c or "uncategorized"] = k
    categories = [{"category": c, "count": k, "share_percent": round(100 * k / max(1, len(in_created)), 1), "previous_period": cat_prev.get(c, 0)}
                  for c, k in cat_now.most_common()]

    # work orders touched in the window
    wos = [w for r in reqs for w in r.work_orders if w.status != "cancelled"]
    vend: dict[int, dict] = {}
    for w in wos:
        if not w.vendor_id or (vendor_id and w.vendor_id != vendor_id):
            continue
        v = vend.setdefault(w.vendor_id, {"vendor_id": w.vendor_id, "vendor_name": w.vendor.name if w.vendor else str(w.vendor_id),
                                          "active_now": 0, "completed_in_period": 0, "hours": [], "late": 0, "with_due": 0, "actual_cost_cents": 0, "costed": 0})
        if w.status in ACTIVE_WO:
            v["active_now"] += 1
        if w.completed_at and start <= w.completed_at <= end:
            v["completed_in_period"] += 1
            v["hours"].append((w.completed_at - w.created_at).total_seconds() / 3600)
            if w.request.due_date:
                v["with_due"] += 1
                v["late"] += 1 if w.completed_at > w.request.due_date else 0
            if w.actual_cost_cents is not None:
                v["actual_cost_cents"] += w.actual_cost_cents
                v["costed"] += 1
    vendors = []
    for v in vend.values():
        hs = _stat(v.pop("hours"))
        v["hours_to_complete"] = hs
        v["late_share_percent"] = round(100 * v["late"] / v["with_due"]) if v["with_due"] >= MIN_N else None
        vendors.append(v)
    vendors.sort(key=lambda v: (-v["active_now"], -v["completed_in_period"]))

    # verification status
    awaiting = [w for w in wos if w.status == "completed" and not w.info_requested_at]
    info = [w for w in wos if w.status == "completed" and w.info_requested_at]
    ver_in = [w for w in wos if w.verified_at and start <= w.verified_at <= end]
    waits = [(w.verified_at - w.completed_at).total_seconds() / 3600 for w in ver_in if w.completed_at]
    wo_ids = [w.id for w in wos]
    kinds = Counter()
    if wo_ids:
        for k, c in db.execute(select(WorkOrderEvent.kind, func.count()).where(WorkOrderEvent.org_id == org_id, WorkOrderEvent.work_order_id.in_(wo_ids),
                                                                              WorkOrderEvent.created_at.between(start, end),
                                                                              WorkOrderEvent.kind.in_(("verification_rejected", "reopened", "info_requested", "verified")))
                               .group_by(WorkOrderEvent.kind)).all():
            kinds[k] = c
    verification = {"awaiting": len(awaiting), "information_requested": len(info), "verified_in_period": kinds.get("verified", 0),
                    "sent_back_in_period": kinds.get("verification_rejected", 0), "info_requested_in_period": kinds.get("info_requested", 0),
                    "reopened_in_period": kinds.get("reopened", 0), "hours_completed_to_verified": _stat(waits)}

    # property level
    props: dict[int, dict] = {}
    for r in reqs:
        p = props.setdefault(r.unit.property_id, {"property_id": r.unit.property_id, "property_name": r.unit.property.name, "created": 0, "resolved": 0,
                                                  "open_now": 0, "overdue_now": 0, "hours": [], "series": Counter()})
        if start <= r.created_at <= end:
            p["created"] += 1
            p["series"][_bucket(r.created_at, gran)] += 1
        if r in open_now:
            p["open_now"] += 1
        if is_overdue(r, now):
            p["overdue_now"] += 1
    for (r, t), h in zip(res_in, hrs):
        p = props[r.unit.property_id]
        p["resolved"] += 1
        p["hours"].append(h)
    properties = []
    for p in props.values():
        p["resolution_hours"] = _stat(p.pop("hours"))
        s = p.pop("series")
        p["trend"] = [{"bucket": b, "created": s.get(b, 0)} for b in buckets]
        properties.append(p)
    properties.sort(key=lambda p: (-p["open_now"], -p["created"]))

    # cost (only where recorded)
    done_wos = [w for w in wos if w.completed_at and start <= w.completed_at <= end]
    costed = [w for w in done_wos if w.actual_cost_cents is not None]
    cost_by = defaultdict(int)
    cost_cat = defaultdict(list)
    for w in costed:
        cost_by[_bucket(w.completed_at, gran)] += w.actual_cost_cents
        cost_cat[w.request.category or "uncategorized"].append(w.actual_cost_cents / 100)
    both = [w for w in costed if w.estimated_cost_cents]
    cost = {"completed_jobs": len(done_wos), "jobs_with_actual_cost": len(costed), "total_actual_cents": sum(w.actual_cost_cents for w in costed),
            "by_period": [{"bucket": b, "actual_cents": cost_by.get(b, 0)} for b in buckets],
            "by_category": {k: {"n": len(v), "average": round(sum(v) / len(v), 2) if len(v) >= MIN_N else None, "total": round(sum(v), 2)} for k, v in sorted(cost_cat.items())},
            "estimate_vs_actual": {"n": len(both), "estimated_cents": sum(w.estimated_cost_cents for w in both), "actual_cents": sum(w.actual_cost_cents for w in both)},
            "note": "Only completed work orders with a recorded actual cost are included. Jobs without a cost are not estimated."}

    quality = {"requests_in_view": len(reqs), "truncated_at_row_cap": truncated, "no_category": sum(1 for r in in_created if not r.category),
               "no_due_date": sum(1 for r in in_created if r.due_date is None), "completed_without_cost": len(done_wos) - len(costed)}
    return {"range": {"from": start, "to": end, "granularity": gran}, "volume": volume, "totals": {"created": len(in_created), "resolved": len(res_in), "open_now": len(open_now),
            "overdue_now": len(overdue_now)}, "backlog_age": age_buckets, "resolution": resolution, "sla_compliance": compliance, "categories": categories,
            "vendors": vendors, "verification": verification, "properties": properties, "cost": cost, "data_quality": quality}
