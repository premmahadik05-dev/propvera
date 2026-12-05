"""Evidence checks and complaint comparison for completed work.

Everything here is a deterministic rule over recorded data. Nothing is inferred by AI and nothing is a score:
each check is either met or not, with the reason shown. A person still decides (approve, reject, request more
information); the checks only make the evidence visible and can block approval when the organization's
verification policy says a piece of evidence is required.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..intelligence.rules import tokens
from ..models import VERIFICATION_POLICY_DEFAULT, Attachment, WorkOrder

RESOLVED = ("yes", "partially", "no")
MIN_NOTES = 20


def policy_of(settings) -> dict:
    return {**VERIFICATION_POLICY_DEFAULT, **((settings.verification_policy if settings else None) or {})}


def evidence_files(db: Session, w: WorkOrder) -> list[Attachment]:
    return list(db.scalars(select(Attachment).where(
        Attachment.org_id == w.org_id, Attachment.entity_type == "work_order", Attachment.entity_id == w.id,
        Attachment.deleted_at.is_(None)).order_by(Attachment.id)))


def checks(db: Session, w: WorkOrder, policy: dict, verifier_id: Optional[int] = None) -> dict:
    rep = w.completion_report or {}
    files = evidence_files(db, w)
    photos = [a for a in files if a.kind == "completion_evidence" and a.content_type.startswith("image/")]
    items = []

    def add(key, label, met, required, detail):
        items.append({"key": key, "label": label, "met": bool(met), "required": bool(required), "detail": detail})

    notes = (w.completion_notes or "").strip()
    add("notes", "Completion notes describe the work", len(notes) >= MIN_NOTES, policy["require_report"],
        f"{len(notes)} characters recorded" + ("" if len(notes) >= MIN_NOTES else f" (at least {MIN_NOTES} expected)"))
    report_ok = bool((rep.get("work_performed") or "").strip() and (rep.get("performed_by") or "").strip()
                     and rep.get("issue_resolved") in RESOLVED)
    add("report", "Structured completion report (who, what, outcome)", report_ok, policy["require_report"],
        "Submitted" if report_ok else "Not submitted. Needs the technician, the work performed and the outcome.")
    add("photo", "At least one completion photo", bool(photos), policy["require_photo"],
        f"{len(photos)} completion photo(s) attached" if photos else "No photo is attached as completion evidence.")
    add("cost", "Actual cost recorded", w.actual_cost_cents is not None, policy["require_cost"],
        "Recorded" if w.actual_cost_cents is not None else "No actual cost recorded.")
    indep = verifier_id is None or w.completed_by_id is None or verifier_id != w.completed_by_id
    add("independent", "Verified by someone other than the person who recorded completion", indep,
        policy["require_independent_verifier"],
        "Different people" if indep else "The same person recorded the completion and is verifying it.")
    # Information-only observations (never block)
    flags = []
    if rep.get("issue_resolved") in ("partially", "no"):
        flags.append(f"The report says the issue is '{rep['issue_resolved']}' resolved.")
    if rep.get("follow_up_needed"):
        flags.append("The report says follow-up work is needed" + (f": {rep.get('follow_up_notes')}" if rep.get("follow_up_notes") else "."))
    if w.estimated_cost_cents and w.actual_cost_cents and w.actual_cost_cents > w.estimated_cost_cents * 1.2:
        flags.append("Actual cost is more than 20% above the estimate.")
    if w.vendor_id is None:
        flags.append("No vendor is recorded on this work order.")
    required_failed = [i["key"] for i in items if i["required"] and not i["met"]]
    return {"items": items, "flags": flags, "required_failed": required_failed, "policy": policy,
            "evidence_count": len(files), "photo_count": len(photos)}


def compare(w: WorkOrder) -> dict:
    """Side by side: what was reported vs. what was recorded as done. Word overlap only; not a judgement."""
    r = w.request
    complaint = f"{r.title}. {r.description}"
    done = " ".join(filter(None, [w.completion_notes, w.work_description,
                                  (w.completion_report or {}).get("work_performed", "")]))
    ct, dt = tokens(complaint), tokens(done)
    missing = sorted(ct - dt)
    return {"complaint": {"title": r.title, "description": r.description, "category": r.category,
                          "priority": r.priority, "reported_at": r.created_at},
            "completion": {"notes": w.completion_notes, "work_description": w.work_description,
                           "report": w.completion_report or {}},
            "terms_in_complaint": sorted(ct), "terms_not_mentioned_in_completion": missing,
            "note": "This lists words from the original complaint that the completion text does not mention. "
                    "It is a prompt for the verifier to look, not a finding that the work failed to address the problem."}
