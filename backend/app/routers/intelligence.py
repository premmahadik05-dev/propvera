"""Operational intelligence endpoints: triage rules, duplicates, vendor matching, the Copilot, and the AI Control Center."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import ai, ratelimit
from ..db import get_db
from ..deps import Ctx, log, org_of, require, require_org_wide
from ..intelligence import copilot, features, rules, vendors
from ..models import AILiveCheck, MaintenanceRequest, Unit, utcnow
from .requests import load_request

router = APIRouter(prefix="/api", tags=["intelligence"])
OPEN = ("new", "under_review", "approved", "assigned", "scheduled", "in_progress", "waiting_for_parts", "waiting_for_approval")


@router.get("/requests/{rid}/intelligence")
def request_intelligence(rid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    due = org_of(db, ctx).settings.due_hours
    t = rules.triage(r.title, r.description, r.entry_permission, due)
    now = utcnow()
    cands = db.scalars(select(MaintenanceRequest).where(MaintenanceRequest.org_id == ctx.org_id, MaintenanceRequest.id != r.id, MaintenanceRequest.status.in_(OPEN),
                                                        MaintenanceRequest.created_at >= now - timedelta(days=30)).options(selectinload(MaintenanceRequest.unit))).all()
    mine = f"{r.title} {r.description}"
    dups = []
    for c in cands:
        sim = rules.similarity(mine, f"{c.title} {c.description}")
        same_unit, same_prop = c.unit_id == r.unit_id, c.unit.property_id == r.unit.property_id
        if (same_unit and sim >= 0.3) or (same_prop and not same_unit and sim >= 0.5):
            dups.append({"id": c.id, "title": c.title, "unit": c.unit.unit_number, "status": c.status, "similarity": round(sim, 2), "link": f"/requests/{c.id}",
                         "reason": ("Same unit, " if same_unit else "Same building, different unit (possible building-wide issue), ") + f"{round(sim * 100)}% of the distinctive words overlap."})
    dups.sort(key=lambda d: -d["similarity"])
    return {"triage": t.as_dict(), "duplicates": dups[:5], "duplicate_note": "Text-overlap score over the last 30 days of open requests. It is not AI and not a confidence."}


@router.get("/requests/{rid}/vendor-matches")
def vendor_matches(rid: int, ctx: Ctx = Depends(require("workorder.manage")), db: Session = Depends(get_db)):
    r = load_request(db, rid, ctx)
    cat = r.category or ((r.ai_result or {}).get("category") if r.ai_status == "succeeded" else None)
    out = vendors.match(db, ctx.org_id, r, cat, utcnow())
    out["category_source"] = "set by a person" if r.category else ("AI suggestion (not yet confirmed)" if cat else "none")
    return out


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.get("/copilot/suggestions")
def copilot_suggestions(ctx: Ctx = Depends(require("copilot.use"))):
    return {"suggestions": copilot.SUGGESTIONS, "intents": copilot.INTENTS}


@router.post("/copilot/ask")
def copilot_ask(body: AskIn, ctx: Ctx = Depends(require("copilot.use")), db: Session = Depends(get_db), _rl=Depends(ratelimit.limiter("ai", "AI_RATE_LIMIT_PER_MINUTE"))):
    from ..scope import forbid_if_restricted
    forbid_if_restricted(db, ctx, "use the Copilot (it reads organization-wide records)")
    router_fn = ai.route_question if features.enabled(db, ctx.org_id, "copilot_ai_routing") else None
    out = copilot.run(db, ctx.org_id, body.question, utcnow(), router_fn)
    log(db, ctx, "copilot.asked", "copilot", None, f"Copilot question answered as '{out.get('intent') or 'unmatched'}' via {out.get('routed_by')}")
    db.commit()
    return out


@router.get("/ai/control-center")
def control_center(ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    out = features.report(db, ctx.org_id)
    out["can_manage"] = ctx.can("org.manage")
    return out


class SwitchesIn(BaseModel):
    classification: bool | None = None
    drafts: bool | None = None
    history_summary: bool | None = None
    copilot_ai_routing: bool | None = None


@router.put("/ai/control-center/switches")
def set_switches(body: SwitchesIn, ctx: Ctx = Depends(require_org_wide("org.manage")), db: Session = Depends(get_db)):
    st = org_of(db, ctx).settings
    cur = features.switches(db, ctx.org_id)
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    st.ai_features = {**cur, **changes}
    log(db, ctx, "ai.switches", "organization", ctx.org_id, "AI feature switches changed: " + ", ".join(f"{k}={'on' if v else 'off'}" for k, v in changes.items()))
    db.commit()
    return features.report(db, ctx.org_id)


@router.post("/ai/live-check")
def live_check(ctx: Ctx = Depends(require_org_wide("org.manage")), db: Session = Depends(get_db), _rl=Depends(ratelimit.limiter("ai-live", "AI_LIVE_CHECK_PER_MINUTE"))):
    """Makes ONE real call to the configured provider. Records the outcome (never any key or prompt text)."""
    s = ai.ai_status()
    if s["provider"] == "stub":
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "stub", "message": "The test stub is active. A live check needs the real provider."})
    if not s["configured"]:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {"code": "not_configured", "message": s["message"]})
    try:
        o = ai.live_check()
        row = AILiveCheck(org_id=ctx.org_id, user_id=ctx.user.id, ok=True, provider=o.provider, model=o.model, detail="Returned a valid structured result")
        db.add(row); log(db, ctx, "ai.live_check", "organization", ctx.org_id, f"Live AI check succeeded ({o.model})"); db.commit()
    except ai.AIError as e:
        db.add(AILiveCheck(org_id=ctx.org_id, user_id=ctx.user.id, ok=False, provider=s["provider"], model=s["model"], error_code=e.code, detail=e.message[:290]))
        log(db, ctx, "ai.live_check", "organization", ctx.org_id, f"Live AI check failed ({e.code})"); db.commit()
    return features.report(db, ctx.org_id)
