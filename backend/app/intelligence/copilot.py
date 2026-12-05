"""Property Manager Copilot.

Design (this is what makes it safe):
  * The question is mapped to ONE of a fixed list of intents (keyword rules; optionally an AI router when AI is configured and
    the keyword rules find nothing). The AI never sees data and never writes SQL.
  * Each intent runs fixed, organization-scoped queries. Answers are built from the rows by templates, so nothing can be invented.
  * Tenant names, phones and emails are never returned. Rows link to Propvera records.
  * If the data cannot answer, it says so.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Approval, MaintenanceRequest, Property, Unit, Vendor, WorkOrder, REQUEST_OPEN
from ..services.workflow import is_overdue

INTENTS: dict[str, str] = {
    "attention_today": "What needs attention today (emergencies, overdue, awaiting review, pending approvals)",
    "backlog": "Current maintenance backlog by status",
    "unresolved_by_property": "Which properties have the most unresolved requests",
    "overdue_work_orders": "Which work orders are overdue",
    "overdue_requests": "Which requests are overdue",
    "vendor_completion": "Vendors ranked by completion time",
    "common_issues_month": "Most common maintenance categories this month",
    "repeated_complaints": "Buildings with repeated complaints in the same category",
    "needs_review": "Requests that need human review",
    "property_summary": "Operational summary of one named property",
    "weekly_summary": "Completed and pending work in the last 7 days",
}
_PATTERNS: dict[str, list[str]] = {
    "attention_today": [r"attention", r"today", r"urgent", r"priorit", r"what should i"],
    "backlog": [r"backlog", r"how many (open|requests)", r"open requests", r"outstanding"],
    "unresolved_by_property": [r"most unresolved", r"unresolved", r"which propert\w+ (have|has)", r"most (open|requests)", r"buildings? .*most"],
    "overdue_work_orders": [r"overdue work", r"late work", r"work orders? .*overdue", r"overdue .*work orders?"],
    "overdue_requests": [r"overdue (request|ticket|issue)s?", r"past due", r"overdue"],
    "vendor_completion": [r"vendor", r"contractor", r"completion time", r"slowest", r"fastest", r"longest"],
    "common_issues_month": [r"common", r"frequent", r"most (popular|typical)", r"this month", r"categories"],
    "repeated_complaints": [r"repeat", r"recurring", r"again and again", r"same (issue|problem)", r"repeated"],
    "needs_review": [r"needs? (human )?review", r"awaiting review", r"unreviewed", r"to review", r"human review"],
    "property_summary": [r"summar\w+ .*(property|building)", r"status of", r"how is .* doing", r"summary of"],
    "weekly_summary": [r"this week", r"last 7 days", r"past week", r"weekly", r"week's"],
}
_BOOST = {"vendor_completion": 2, "repeated_complaints": 2, "needs_review": 2, "overdue_work_orders": 3, "weekly_summary": 2, "property_summary": 2, "unresolved_by_property": 2, "common_issues_month": 1}
SUGGESTIONS = ["What requires attention today?", "Which properties have the most unresolved maintenance requests?", "Which work orders are overdue?",
               "Which vendors have the longest completion times?", "What are the most common maintenance issues this month?", "Which buildings have repeated plumbing complaints?",
               "Which requests need human review?", "Show the current maintenance backlog.", "Summarize this week's completed and pending work."]


def keyword_intent(q: str) -> tuple[str | None, int]:
    t = q.lower()
    best, score = None, 0
    for intent, pats in _PATTERNS.items():
        n = sum(1 for p in pats if re.search(p, t))
        n = n * _BOOST.get(intent, 1) if n else 0
        if n > score:
            best, score = intent, n
    return best, score


def _r(r: MaintenanceRequest) -> dict:
    return {"id": r.id, "title": r.title, "property": r.unit.property.name, "unit": r.unit.unit_number, "status": r.status.replace("_", " "), "priority": r.priority or "unset", "link": f"/requests/{r.id}"}


def _load(db: Session, org_id: int) -> list[MaintenanceRequest]:
    return db.scalars(select(MaintenanceRequest).where(MaintenanceRequest.org_id == org_id)
                      .options(selectinload(MaintenanceRequest.unit).selectinload(Unit.property))).all()


def _plain(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def answer(db: Session, org_id: int, intent: str, question: str, now: datetime) -> dict:
    reqs = _load(db, org_id)
    open_ = [r for r in reqs if r.status in REQUEST_OPEN or r.status == "waiting_for_approval"]
    base = {"intent": intent, "intent_label": INTENTS[intent], "limitations": [
        "Answers use this organization's Propvera records only. Tenant contact details are never shown.",
        "The Copilot reads organization-wide records, so it is unavailable to members restricted to specific properties."], "data_used": []}
    cols, rows, text = [], [], ""
    if intent == "backlog":
        c = Counter(r.status for r in open_)
        text = f"There are {_plain(len(open_), 'open request')}." if open_ else "There are no open requests."
        cols, rows = ["Status", "Requests"], [{"Status": k.replace("_", " "), "Requests": v} for k, v in c.most_common()]
        base["data_used"] = [f"{len(reqs)} requests in your organization, {len(open_)} not completed, closed or cancelled"]
    elif intent == "unresolved_by_property":
        c = Counter(r.unit.property.name for r in open_)
        pid = {r.unit.property.name: r.unit.property_id for r in open_}
        text = (f"{c.most_common(1)[0][0]} has the most unresolved requests ({c.most_common(1)[0][1]})." if c else "No property has unresolved requests.")
        cols, rows = ["Property", "Unresolved"], [{"Property": k, "Unresolved": v, "link": f"/properties/{pid[k]}"} for k, v in c.most_common(10)]
        base["data_used"] = [f"{len(open_)} unresolved requests grouped by property"]
    if intent == "overdue_requests":
        od = [r for r in reqs if is_overdue(r, now)]
        text = f"{_plain(len(od), 'request is', 'requests are')} overdue (past their due date and not completed)." if od else "No requests are overdue."
        cols, rows = ["Request", "Property", "Priority", "Status"], [{"Request": f"#{x['id']} {x['title']}", "Property": f"{x['property']} {x['unit']}", "Priority": x["priority"], "Status": x["status"], "link": x["link"]} for x in map(_r, od)]
        base["data_used"] = [f"{len(reqs)} requests checked against their due dates"]
    elif intent == "overdue_work_orders":
        wos = db.scalars(select(WorkOrder).where(WorkOrder.org_id == org_id, WorkOrder.status.in_(("open", "pending_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts")))
                         .options(selectinload(WorkOrder.vendor))).all()
        by = {r.id: r for r in reqs}
        od = [w for w in wos if by.get(w.request_id) is not None and is_overdue(by[w.request_id], now)]
        text = (f"{_plain(len(od), 'active work order is', 'active work orders are')} overdue. A work order counts as overdue when its request is past its due date." if od else "No active work orders are overdue.")
        cols, rows = ["Work order", "Request", "Vendor", "Status"], [{"Work order": f"#{w.id}", "Request": f"#{w.request_id} {by[w.request_id].title}", "Vendor": (w.vendor.name if w.vendor else "Not assigned"), "Status": w.status.replace("_", " "), "link": f"/work-orders/{w.id}"} for w in od]
        base["data_used"] = [f"{len(wos)} active work orders checked against their request due dates"]
    elif intent == "needs_review":
        nr = [r for r in reqs if r.status in ("new", "under_review")]
        flagged = [r for r in nr if r.ai_status == "succeeded" and r.ai_result and (r.ai_result.get("flagged") or r.ai_result.get("safety_concern"))]
        text = (f"{_plain(len(nr), 'request needs', 'requests need')} human review" + (f", {len(flagged)} of them flagged by AI for urgency or safety." if flagged else ".")) if nr else "No requests are waiting for review."
        cols, rows = ["Request", "Property", "AI flag"], [{"Request": f"#{r.id} {r.title}", "Property": f"{r.unit.property.name} {r.unit.unit_number}", "AI flag": "Flagged" if r in flagged else "-", "link": f"/requests/{r.id}"} for r in sorted(nr, key=lambda r: (r not in flagged, r.created_at))]
        base["data_used"] = ["Requests in status new or under review; AI flags only where AI was run"]
    elif intent == "vendor_completion":
        wos = db.scalars(select(WorkOrder).where(WorkOrder.org_id == org_id, WorkOrder.vendor_id.is_not(None), WorkOrder.completed_at.is_not(None)).options(selectinload(WorkOrder.vendor))).all()
        per: dict[str, list[float]] = defaultdict(list)
        vid = {}
        for w in wos:
            per[w.vendor.name].append((w.completed_at - w.created_at).total_seconds() / 3600); vid[w.vendor.name] = w.vendor_id
        ranked = sorted(((n, statistics.median(h), len(h)) for n, h in per.items()), key=lambda x: -x[1])
        text = (f"{ranked[0][0]} has the longest median time from work order created to completed ({ranked[0][1]:.1f} hours over {_plain(ranked[0][2], 'job')})." if ranked else "No vendor has a completed work order yet, so completion times cannot be calculated.")
        cols, rows = ["Vendor", "Median hours", "Completed jobs"], [{"Vendor": n, "Median hours": round(m, 1), "Completed jobs": c, "link": f"/vendors/{vid[n]}"} for n, m, c in ranked]
        base["data_used"] = [f"{len(wos)} completed work orders with a vendor", "Time measured from work order created to completed"]
        if ranked and min(c for _, _, c in ranked) < 3:
            base["limitations"].append("Some vendors have fewer than 3 completed jobs, so their times are weak evidence.")
    elif intent == "common_issues_month":
        m = [r for r in reqs if r.created_at.year == now.year and r.created_at.month == now.month]
        c = Counter(r.category or ((r.ai_result or {}).get("category") if r.ai_status == "succeeded" else None) or "unclassified" for r in m)
        text = (f"{_plain(len(m), 'request was', 'requests were')} logged this month. Most common: {c.most_common(1)[0][0].replace('_', ' ')} ({c.most_common(1)[0][1]})." if m else "No requests were logged this month.")
        cols, rows = ["Category", "Requests"], [{"Category": k.replace("_", " "), "Requests": v} for k, v in c.most_common()]
        base["data_used"] = [f"{len(m)} requests created in the current calendar month", "Category set by a person, else the AI suggestion if AI was run, else unclassified"]
    elif intent == "repeated_complaints":
        want = next((k for k in ("plumbing", "electrical", "hvac", "appliance", "roofing", "pest", "locks", "flooring", "painting") if k in question.lower()), None)
        since = now - timedelta(days=90)
        grp: dict[tuple, list] = defaultdict(list)
        for r in reqs:
            cat = r.category or ((r.ai_result or {}).get("category") if r.ai_status == "succeeded" else None)
            if cat and r.created_at >= since and (not want or want in cat):
                grp[(r.unit.property_id, r.unit.property.name, cat)].append(r)
        rep = sorted(((k, v) for k, v in grp.items() if len(v) >= 2), key=lambda kv: -len(kv[1]))
        text = (f"{_plain(len(rep), 'building has', 'buildings have')} the same category reported 2 or more times in the last 90 days" + (f" ({want})." if want else ".")) if rep else "No building has 2 or more requests in the same category in the last 90 days" + (f" ({want})." if want else ".")
        cols, rows = ["Property", "Category", "Requests (90 days)"], [{"Property": k[1], "Category": k[2].replace("_", " "), "Requests (90 days)": len(v), "link": f"/properties/{k[0]}"} for k, v in rep]
        base["data_used"] = ["Requests created in the last 90 days that have a category (person-set, else AI suggestion)"]
    elif intent == "weekly_summary":
        since = now - timedelta(days=7)
        done = [r for r in reqs if r.completed_at and r.completed_at >= since]
        new = [r for r in reqs if r.created_at >= since]
        text = f"In the last 7 days: {len(new)} new, {len(done)} completed. {len(open_)} are still unresolved."
        cols, rows = ["Measure", "Count"], [{"Measure": "New requests", "Count": len(new)}, {"Measure": "Completed requests", "Count": len(done)}, {"Measure": "Unresolved now", "Count": len(open_)}]
        base["data_used"] = ["Requests created or completed in the last 7 days"]
    elif intent == "property_summary":
        props = db.scalars(select(Property).where(Property.org_id == org_id, Property.archived_at.is_(None))).all()
        q = question.lower()
        hit = [p for p in props if p.name.lower() in q]
        if not hit:
            text = "Tell me which property. For example: \"Summarize the operational status of " + (props[0].name if props else "Oak Plaza") + "\"."
            base["limitations"].append("No property name was found in the question. Available: " + (", ".join(p.name for p in props) or "none"))
        else:
            p = max(hit, key=lambda x: len(x.name))
            pr = [r for r in reqs if r.unit.property_id == p.id]
            po = [r for r in pr if r in open_]
            od = [r for r in pr if is_overdue(r, now)]
            top = Counter(r.category or "unclassified" for r in pr).most_common(3)
            text = f"{p.name}: {len(pr)} requests recorded, {len(po)} unresolved, {len(od)} overdue." + (f" Most frequent categories: {', '.join(f'{c.replace(chr(95), chr(32))} ({n})' for c, n in top)}." if top else "")
            cols, rows = ["Request", "Status", "Priority"], [{"Request": f"#{x['id']} {x['title']}", "Status": x["status"], "Priority": x["priority"], "link": x["link"]} for x in map(_r, po)]
            base["data_used"] = [f"{len(pr)} requests for {p.name}"]
    elif intent == "attention_today":
        em = [r for r in open_ if r.priority == "emergency"]
        od = [r for r in reqs if is_overdue(r, now)]
        nr = [r for r in reqs if r.status in ("new", "under_review")]
        ap = db.scalars(select(Approval).where(Approval.org_id == org_id, Approval.status == "pending")).all()
        wait = [r for r in reqs if r.status == "completed"]
        items = [("Open emergencies", len(em), "/requests"), ("Overdue requests", len(od), "/requests"), ("Awaiting review", len(nr), "/requests"), ("Pending spend approvals", len(ap), "/approvals"), ("Completed, awaiting verification", len(wait), "/requests")]
        total = sum(n for _, n, _ in items)
        text = "Nothing urgent stands out in your records." if total == 0 else "Needs attention: " + ", ".join(f"{n} {k.lower()}" for k, n, _ in items if n) + "."
        cols, rows = ["Area", "Count"], [{"Area": k, "Count": n, "link": l} for k, n, l in items]
        base["data_used"] = ["Open requests with priority emergency", "Requests past due", "Requests new or under review", "Pending approvals", "Requests completed but not yet verified"]
    return {**base, "answer": text, "columns": cols, "rows": rows}


def run(db: Session, org_id: int, question: str, now: datetime, ai_router=None) -> dict:
    q = " ".join(question.split())[:500]
    intent, score = keyword_intent(q)
    via = "keyword rules"
    if intent is None and ai_router is not None:
        try:
            routed = ai_router(q, INTENTS)
        except Exception:  # AI unavailable: fall back to the honest "could not understand"
            routed = None
        if routed in INTENTS:
            intent, via = routed, "AI router (picked the question type only; it saw no records)"
    if intent is None:
        return {"intent": None, "answer": "I could not match that to a question Propvera can answer from your records. Try one of the suggestions below.", "columns": [], "rows": [],
                "data_used": [], "limitations": ["The Copilot answers a fixed set of operational questions from real data; it does not guess."], "suggestions": SUGGESTIONS, "routed_by": via}
    out = answer(db, org_id, intent, q, now)
    out["routed_by"] = via
    return out
