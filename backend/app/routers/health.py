"""Explainable property health: factors, evidence and recommended actions per property."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Ctx, get_owned, require
from ..models import Property, utcnow
from ..scope import narrow, property_clause
from ..services import health

router = APIRouter(prefix="/api", tags=["health"])
MAX_PROPERTIES = 100


@router.get("/property-health")
def overview(ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    now = utcnow()
    stmt = narrow(select(Property).where(Property.org_id == ctx.org_id, Property.archived_at.is_(None)), db, ctx, property_clause, Property.id)
    props = list(db.scalars(stmt.order_by(Property.name).limit(MAX_PROPERTIES + 1)))
    truncated = len(props) > MAX_PROPERTIES
    rows = []
    for p in props[:MAX_PROPERTIES]:
        a = health.assess(db, ctx.org_id, p, now)
        rows.append({k: a[k] for k in ("property_id", "property_name", "city", "units", "attention_level", "assessed")}
                    | {"concerns": [{"key": f["key"], "label": f["label"], "status": f["status"], "measure": f["measure"]} for f in a["factors"] if f["status"] in ("watch", "action")]})
    rank = {"action_needed": 0, "watch": 1, "not_enough_data": 2, "no_concerns": 3}
    rows.sort(key=lambda r: (rank[r["attention_level"]], r["property_name"]))
    return {"properties": rows, "truncated": truncated, "rules": health.RULES, "method": health.__doc__.split("\n\n")[0].strip()}


@router.get("/properties/{pid}/health")
def detail(pid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    p = get_owned(db, Property, pid, ctx, "Property")
    return health.assess(db, ctx.org_id, p, utcnow())
