"""P3: maintenance memory, cost reference and potential risks. Rule-based, from the organization's own records."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Ctx, require
from ..scope import assert_allowed
from ..services import history
from .requests import load_request

router = APIRouter(prefix="/api", tags=["history"])


@router.get("/requests/{rid}/memory")
def request_memory(rid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    return history.memory(db, ctx, load_request(db, rid, ctx))


@router.get("/requests/{rid}/cost-reference")
def request_cost(rid: int, ctx: Ctx = Depends(require("workorder.manage")), db: Session = Depends(get_db)):
    return history.cost_reference(db, ctx, load_request(db, rid, ctx))


@router.get("/risks")
def potential_risks(property_id: Optional[int] = None, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    if property_id is not None:
        from ..models import Property
        p = db.get(Property, property_id)
        if not p or p.org_id != ctx.org_id:
            from fastapi import HTTPException
            raise HTTPException(404, "Property not found")
        assert_allowed(db, ctx, p, "Property")
    return history.risks(db, ctx, property_id)
