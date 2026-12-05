"""Operational analytics: aggregates of real records, with filters and CSV export."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Ctx, log, require
from ..models import CATEGORIES, PRIORITIES, utcnow
from ..scope import request_clause
from ..services import analytics as an

router = APIRouter(prefix="/api", tags=["analytics"])


def _range(date_from: Optional[datetime], date_to: Optional[datetime], days: int):
    now = utcnow()
    end = date_to or now
    start = date_from or (end - timedelta(days=days))
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if start >= end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "date_from: must be before date_to")
    if (end - start).days > 1100:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "date_from: the range cannot exceed 3 years")
    return start, end, now


def _data(db, ctx, date_from, date_to, days, property_id, category, priority, vendor_id):
    start, end, now = _range(date_from, date_to, days)
    return an.compute(db, ctx.org_id, start, end, now, scope_clause=request_clause(db, ctx), property_id=property_id,
                      category=category, priority=priority, vendor_id=vendor_id)


@router.get("/analytics")
def analytics(date_from: Optional[datetime] = None, date_to: Optional[datetime] = None, days: int = Query(90, ge=7, le=1100),
              property_id: Optional[int] = None, category: Optional[str] = Query(None), priority: Optional[Literal["emergency", "high", "normal", "low"]] = None,
              vendor_id: Optional[int] = None, ctx: Ctx = Depends(require("reports.view")), db: Session = Depends(get_db)):
    if category and category not in CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "category: unknown category")
    out = _data(db, ctx, date_from, date_to, days, property_id, category, priority, vendor_id)
    out["filters"] = {"property_id": property_id, "category": category, "priority": priority, "vendor_id": vendor_id}
    out["method"] = ("Counts, sums, medians and means of recorded values. Medians and means are shown only with 3 or more records, "
                     "and the on-time rate only with 5 or more. Nothing is estimated or projected.")
    return out


@router.get("/analytics/export")
def export(section: Literal["volume", "categories", "vendors", "properties", "cost"] = "volume", date_from: Optional[datetime] = None,
           date_to: Optional[datetime] = None, days: int = Query(90, ge=7, le=1100), property_id: Optional[int] = None,
           ctx: Ctx = Depends(require("reports.export")), db: Session = Depends(get_db)):
    d = _data(db, ctx, date_from, date_to, days, property_id, None, None, None)
    if section == "volume":
        head, rows = ["period", "created", "resolved"], [[x["bucket"], x["created"], x["resolved"]] for x in d["volume"]]
    elif section == "categories":
        head, rows = ["category", "count", "share_percent", "previous_period"], [[x["category"], x["count"], x["share_percent"], x["previous_period"]] for x in d["categories"]]
    elif section == "vendors":
        head = ["vendor", "active_now", "completed_in_period", "median_hours_to_complete", "late_share_percent", "actual_cost"]
        rows = [[v["vendor_name"], v["active_now"], v["completed_in_period"], v["hours_to_complete"]["median"], v["late_share_percent"], f"{v['actual_cost_cents'] / 100:.2f}"] for v in d["vendors"]]
    elif section == "properties":
        head = ["property", "created", "resolved", "open_now", "overdue_now", "median_resolution_hours"]
        rows = [[p["property_name"], p["created"], p["resolved"], p["open_now"], p["overdue_now"], p["resolution_hours"]["median"]] for p in d["properties"]]
    else:
        head, rows = ["period", "actual_cost"], [[x["bucket"], f"{x['actual_cents'] / 100:.2f}"] for x in d["cost"]["by_period"]]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    w.writerows(["" if c is None else c for c in r] for r in rows)
    log(db, ctx, "analytics.exported", "report", None, f"Exported analytics section '{section}'")
    db.commit()
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="propvera-{section}.csv"', "X-Content-Type-Options": "nosniff"})
