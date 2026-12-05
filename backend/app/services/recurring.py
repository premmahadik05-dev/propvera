"""Recurring maintenance issue detection.

Rules over recorded requests and work orders. Each pattern lists the requests that support it and the rule that fired.
A pattern is an observation about records, never a diagnosis: Propvera does not know why things recur, and every
pattern says so. Propvera has no asset or equipment records, so "equipment" patterns come from words used in the request
text and are labelled that way.

Strength (a documented category, not a score)
  strong    a verified work order was reopened, or the same unit reported the same category again within 30 days
            after an earlier request in it was resolved
  moderate  3 or more requests for the same category in one unit; or 3 or more requests for one category across at
            least 2 units of a property within 60 days; a category rising at least 2x with at least 5 requests;
            a vendor with 2 or more repeat or reopened jobs
  weak      2 requests for the same category (or the same named equipment) in one unit
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..intelligence.rules import tokens
from ..models import MaintenanceRequest, RecurringReview, Unit, WorkOrder, utcnow

REPEAT_AFTER_DAYS = 30
BUILDING_DAYS = 60
EQUIPMENT = {"water heater": r"water heater|hot water (?:tank|heater)", "boiler": r"boiler", "furnace": r"furnace",
             "thermostat": r"thermostat", "radiator": r"radiator", "air conditioner": r"air condition\w*|\ba/?c\b|\bhvac\b",
             "breaker": r"breaker|fuse box", "refrigerator": r"fridge|refrigerator", "dishwasher": r"dishwasher",
             "oven": r"\boven\b", "stove": r"\bstove\b|\bcooktop\b", "washer": r"\bwasher\b|washing machine", "dryer": r"\bdryer\b",
             "toilet": r"toilet", "faucet": r"faucet|\btap\b", "sink": r"\bsink\b", "drain": r"\bdrain\w*",
             "elevator": r"elevator|\blift\b", "smoke detector": r"smoke (?:detector|alarm)", "lock": r"\block\w*"}
_EQ = {k: re.compile(v, re.I) for k, v in EQUIPMENT.items()}
CAVEAT = ("This is a pattern in recorded requests. It is not a diagnosis and does not show why the problem keeps happening. "
          "Consider an inspection, and ask the vendor to record a root-cause note in the next completion report.")
STRENGTH_RANK = {"strong": 0, "moderate": 1, "weak": 2}


def resolved_at(r: MaintenanceRequest) -> Optional[datetime]:
    return min([t for t in (r.completed_at, r.verified_at, r.closed_at) if t], default=None)


def _last_vendor(r: MaintenanceRequest):
    ws = [w for w in r.work_orders if w.status != "cancelled" and w.vendor_id]
    return ws[-1] if ws else None


def _rec(r: MaintenanceRequest) -> dict:
    w = _last_vendor(r)
    return {"id": r.id, "title": r.title, "category": r.category, "status": r.status, "created_at": r.created_at,
            "resolved_at": resolved_at(r), "unit_number": r.unit.unit_number, "property_name": r.unit.property.name,
            "vendor_id": w.vendor_id if w else None, "vendor_name": w.vendor.name if w and w.vendor else None,
            "link": f"/requests/{r.id}"}


def _pat(key, ptype, strength, title, why, reqs, property_id, **extra) -> dict:
    ids = sorted({r.id for r in reqs})
    return {"key": key, "type": ptype, "strength": strength, "title": title, "why": why, "count": len(ids), "property_id": property_id,
            "records": [_rec(r) for r in sorted(reqs, key=lambda x: x.created_at)], "caveat": CAVEAT,
            "last_activity": max(r.created_at for r in reqs), **extra}


def detect(db: Session, org_id: int, now: Optional[datetime] = None, days: int = 180, scope_clause=None,
           property_id: Optional[int] = None) -> list[dict]:
    now = now or utcnow()
    since = now - timedelta(days=days)
    q = (select(MaintenanceRequest).join(Unit, MaintenanceRequest.unit_id == Unit.id)
         .where(MaintenanceRequest.org_id == org_id, MaintenanceRequest.created_at >= since, MaintenanceRequest.status != "cancelled")
         .options(selectinload(MaintenanceRequest.unit).selectinload(Unit.property),
                  selectinload(MaintenanceRequest.work_orders).selectinload(WorkOrder.vendor)))
    if scope_clause is not None:
        q = q.where(scope_clause)
    if property_id:
        q = q.where(Unit.property_id == property_id)
    reqs = list(db.scalars(q).unique())
    out: list[dict] = []

    # 1. same unit + same category; came back after resolution
    by_uc: dict[tuple, list] = defaultdict(list)
    for r in reqs:
        if r.category:
            by_uc[(r.unit_id, r.category)].append(r)
    repeat_pairs = []  # (earlier, later) for vendor analysis
    for (uid, cat), rs in by_uc.items():
        if len(rs) < 2:
            continue
        rs.sort(key=lambda x: x.created_at)
        came_back = []
        for i, a in enumerate(rs):
            ra = resolved_at(a)
            for b in rs[i + 1:]:
                if ra and ra <= b.created_at <= ra + timedelta(days=REPEAT_AFTER_DAYS):
                    came_back.append((a, b, (b.created_at - ra).days))
        repeat_pairs += [(a, b) for a, b, _ in came_back]
        u = rs[0].unit
        label = cat.replace("_", " ")
        strength = "strong" if came_back else ("moderate" if len(rs) >= 3 else "weak")
        why = f"{len(rs)} requests for {label} in unit {u.unit_number} at {u.property.name} in the last {days} days."
        if came_back:
            a, b, d = came_back[0]
            why += f" Request #{b.id} was reported {d} day{'s' if d != 1 else ''} after #{a.id} was resolved" + (f" ({len(came_back)} such case{'s' if len(came_back) != 1 else ''})." if len(came_back) > 1 else ".")
        out.append(_pat(f"unit:{uid}:{cat}", "repeat_in_unit", strength, f"Repeated {label} requests in unit {u.unit_number}", why, rs, u.property_id,
                        came_back=len(came_back)))

    # 2. verified work reopened
    for r in reqs:
        for w in r.work_orders:
            if (w.reopen_count or 0) >= 1:
                out.append(_pat(f"reopen:{w.id}", "reopened_work", "strong", f"Work order #{w.id} was reopened after verification",
                                f"Work order #{w.id} on '{r.title}' was verified and later reopened {w.reopen_count} time{'s' if w.reopen_count != 1 else ''}, which means the fix did not hold at least once.",
                                [r], r.unit.property_id, work_order_id=w.id, vendor_name=w.vendor.name if w.vendor else None))

    # 3. building-level
    recent = [r for r in reqs if r.created_at >= now - timedelta(days=BUILDING_DAYS) and r.category]
    by_pc: dict[tuple, list] = defaultdict(list)
    for r in recent:
        by_pc[(r.unit.property_id, r.category)].append(r)
    for (pid, cat), rs in by_pc.items():
        units = {r.unit_id for r in rs}
        if len(rs) >= 3 and len(units) >= 2:
            cnt = Counter(t for r in rs for t in tokens(f"{r.title} {r.description}"))
            shared = [w for w, n in cnt.most_common(12) if n >= max(2, len(rs) // 2)][:5]
            p = rs[0].unit.property
            label = cat.replace("_", " ")
            out.append(_pat(f"building:{pid}:{cat}", "building_pattern", "moderate", f"{label.capitalize()} requests across {len(units)} units at {p.name}",
                            f"{len(rs)} {label} requests from {len(units)} different units at {p.name} in the last {BUILDING_DAYS} days. Several units reporting the same category can point to a shared system, but it can also be coincidence.",
                            rs, pid, units=len(units), shared_words=shared))

    # 4. category trend (last 30 days vs the 30 before)
    cur_from, prev_from = now - timedelta(days=30), now - timedelta(days=60)
    trend = defaultdict(lambda: [0, 0, []])
    for r in reqs:
        if not r.category:
            continue
        if r.created_at >= cur_from:
            tr = trend[(r.unit.property_id, r.category)]
            tr[0] += 1; tr[2].append(r)
        elif r.created_at >= prev_from:
            trend[(r.unit.property_id, r.category)][1] += 1
    for (pid, cat), (cur, prev, rs) in trend.items():
        if cur >= 3 and (prev == 0 or cur >= 2 * prev):
            p = rs[0].unit.property
            label = cat.replace("_", " ")
            out.append(_pat(f"trend:{pid}:{cat}", "category_trend", "moderate" if cur >= 5 and cur >= 2 * prev else "weak",
                            f"{label.capitalize()} requests are rising at {p.name}",
                            f"{cur} {label} requests in the last 30 days compared with {prev} in the 30 days before, at {p.name}. Counts this small can swing by chance.",
                            rs, pid, current=cur, previous=prev))

    # 5. vendor-related repeats
    vend: dict[int, list] = defaultdict(list)
    for a, b in repeat_pairs:
        w = _last_vendor(a)
        if w:
            vend[w.vendor_id].append((a, b, w))
    for r in reqs:
        for w in r.work_orders:
            if (w.reopen_count or 0) >= 1 and w.vendor_id:
                vend[w.vendor_id].append((r, r, w))
    for vid, items in vend.items():
        if len(items) >= 2:
            rs = list({x.id: x for a, b, _ in items for x in (a, b)}.values())
            name = items[0][2].vendor.name if items[0][2].vendor else f"vendor {vid}"
            out.append(_pat(f"vendor:{vid}", "vendor_recurring", "moderate", f"Repeat issues after work by {name}",
                            f"{len(items)} cases where the same unit reported the same category again within {REPEAT_AFTER_DAYS} days of {name}'s work, or where {name}'s verified work was reopened. "
                            "This is an association in the records. Parts, building condition or use may also explain it, so it is not a finding about the vendor's quality.",
                            rs, rs[0].unit.property_id, vendor_id=vid, vendor_name=name, cases=len(items)))

    # 6. equipment named in the text (not an asset record)
    by_eq: dict[tuple, list] = defaultdict(list)
    for r in reqs:
        text = f"{r.title} {r.description}"
        for term, rx in _EQ.items():
            if rx.search(text):
                by_eq[(r.unit_id, term)].append(r)
    for (uid, term), rs in by_eq.items():
        if len(rs) >= 2:
            u = rs[0].unit
            out.append(_pat(f"equip:{uid}:{term.replace(' ', '_')}", "equipment_mentioned", "moderate" if len(rs) >= 3 else "weak",
                            f"'{term}' mentioned in {len(rs)} requests for unit {u.unit_number}",
                            f"The words for a {term} appear in {len(rs)} requests for unit {u.unit_number} at {u.property.name}. Propvera has no equipment records, so this is based on the text people wrote and may group different items together.",
                            rs, u.property_id, equipment_term=term))
    # drop equipment patterns that are exactly a unit pattern already shown (same requests), keep the stronger
    seen_sets = {frozenset(x["records"][i]["id"] for i in range(len(x["records"]))) for x in out if x["type"] == "repeat_in_unit"}
    out = [x for x in out if not (x["type"] == "equipment_mentioned" and frozenset(r["id"] for r in x["records"]) in seen_sets)]
    out.sort(key=lambda x: (STRENGTH_RANK[x["strength"]], -x["count"], -x["last_activity"].timestamp()))
    return out


def apply_reviews(db: Session, org_id: int, patterns: list[dict], include_reviewed: bool) -> list[dict]:
    reviews = {r.pattern_key: r for r in db.scalars(select(RecurringReview).where(RecurringReview.org_id == org_id))}
    res = []
    for p in patterns:
        rv = reviews.get(p["key"])
        if rv is None:
            p["review"] = None
        else:
            grew = p["count"] > rv.count_at_review
            p["review"] = {"status": rv.status, "note": rv.note, "reviewed_at": rv.reviewed_at, "count_at_review": rv.count_at_review,
                           "grew_since": grew}
            if not grew and not include_reviewed:
                continue
        res.append(p)
    return res
