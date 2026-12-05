"""Recurring maintenance issues: detected patterns with supporting records, and a person's review of each."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Ctx, log, require
from ..models import RecurringReview, utcnow
from ..scope import request_clause
from ..services import recurring as rec
from .requests import load_request

router = APIRouter(prefix="/api", tags=["recurring"])
TYPES = ("repeat_in_unit", "reopened_work", "building_pattern", "category_trend", "vendor_recurring", "equipment_mentioned")


def _detect(db: Session, ctx: Ctx, days: int, property_id: Optional[int]):
    return rec.detect(db, ctx.org_id, days=days, scope_clause=request_clause(db, ctx), property_id=property_id)


@router.get("/recurring")
def recurring(days: int = Query(180, ge=30, le=730), property_id: Optional[int] = None,
              type: Optional[Literal["repeat_in_unit", "reopened_work", "building_pattern", "category_trend", "vendor_recurring", "equipment_mentioned"]] = None,
              strength: Optional[Literal["strong", "moderate", "weak"]] = None, include_reviewed: bool = False,
              ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    pats = _detect(db, ctx, days, property_id)
    if type:
        pats = [p for p in pats if p["type"] == type]
    if strength:
        pats = [p for p in pats if p["strength"] == strength]
    pats = rec.apply_reviews(db, ctx.org_id, pats, include_reviewed)
    return {"days": days, "patterns": pats, "total": len(pats),
            "counts": {s: sum(1 for p in pats if p["strength"] == s) for s in ("strong", "moderate", "weak")},
            "method": "Rules over recorded requests and work orders. See 'why' on each pattern. Patterns are not diagnoses.",
            "not_available": ["Asset or equipment records do not exist in Propvera. Equipment patterns come from words in request text.",
                              "Requests without a category set by a person are left out of category-based patterns."]}


@router.get("/requests/{rid}/recurring")
def request_recurring(rid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    load_request(db, rid, ctx)
    pats = [p for p in _detect(db, ctx, 365, None) if any(r["id"] == rid for r in p["records"])]
    return {"patterns": rec.apply_reviews(db, ctx.org_id, pats, True)}


class ReviewIn(BaseModel):
    pattern_key: str = Field(min_length=3, max_length=80)
    status: Literal["reviewed", "dismissed", "action_planned"]
    note: str = Field(default="", max_length=2000)


@router.post("/recurring/review")
def review(body: ReviewIn, ctx: Ctx = Depends(require("workorder.manage")), db: Session = Depends(get_db)):
    pats = {p["key"]: p for p in _detect(db, ctx, 730, None)}
    p = pats.get(body.pattern_key)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pattern not found")
    if body.status in ("dismissed", "action_planned") and len(body.note.strip()) < 5:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "note: Say why (at least 5 characters)")
    row = db.scalar(select(RecurringReview).where(RecurringReview.org_id == ctx.org_id, RecurringReview.pattern_key == body.pattern_key))
    if row is None:
        row = RecurringReview(org_id=ctx.org_id, pattern_key=body.pattern_key, property_id=p["property_id"], status=body.status, note=body.note,
                              count_at_review=p["count"], reviewed_by_id=ctx.user.id)
        db.add(row)
    else:
        row.status, row.note, row.count_at_review, row.reviewed_by_id, row.reviewed_at = body.status, body.note, p["count"], ctx.user.id, utcnow()
    log(db, ctx, "recurring.reviewed", "organization", ctx.org_id, f"Marked recurring pattern '{p['title']}' as {body.status.replace('_', ' ')}")
    db.commit()
    return {"key": body.pattern_key, "status": row.status, "count_at_review": row.count_at_review}
