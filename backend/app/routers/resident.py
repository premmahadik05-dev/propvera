"""Resident portal: a separate sign-in realm, resident-only endpoints, and the staff endpoints that manage residents and review their reports.

Isolation rules (tested in tests/test_resident.py):
  * A resident token is signed with a different key and carries typ=resident. Staff endpoints reject it and resident endpoints reject staff tokens.
  * Every resident query is filtered by the resident's own tenant id. The unit comes from the tenant record, never from the request.
  * A resident sees only: their own reports, the simplified status of requests created from those reports, staff replies written for residents,
    and knowledge documents a manager marked "visible to residents" for their property or organization. No vendors, costs, notes, other residents or other units.
  * A resident's report is only a message to staff. Staff accept it (creating a normal request) or decline it. Nothing else happens automatically.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import config, ratelimit
from ..db import get_db
from ..deps import Ctx, log, require
from ..intelligence import rules
from ..models import (ActivityLog, KnowledgeDocument, MaintenanceRequest, Organization, Property, ResidentAccount, ResidentInvite, ResidentReport,
                      Tenant, Unit, utcnow)
from ..scope import assert_allowed, unit_clause, narrow
from ..security import (burn_password_check, create_resident_token, decode_resident_token, hash_password, hash_token, new_secret_token, password_problem,
                        verify_password)
from ..services import knowledge as kb
from ..services import notify, workflow as wf
from .. import schemas as s

router = APIRouter(prefix="/api/resident", tags=["resident"])
staff = APIRouter(prefix="/api", tags=["resident-admin"])

RESIDENT_STATUS = {"new": "Received", "under_review": "Being reviewed", "approved": "Being reviewed", "assigned": "Scheduled", "scheduled": "Scheduled",
                   "in_progress": "Work in progress", "waiting_for_parts": "Work in progress", "waiting_for_approval": "Work in progress",
                   "completed": "Completed", "verified": "Completed", "closed": "Completed", "cancelled": "Closed"}


# ------------------------------------------------------------------ identity
class RCtx:
    def __init__(self, account: ResidentAccount, tenant: Tenant, unit: Unit, prop: Property, request: Request):
        self.account, self.tenant, self.unit, self.prop, self.request = account, tenant, unit, prop, request

    @property
    def org_id(self) -> int:
        return self.account.org_id


def _cookie(response: Response, token: str) -> None:
    response.set_cookie(config.RESIDENT_COOKIE_NAME, token, max_age=config.SESSION_HOURS * 3600, httponly=True, samesite="strict", secure=config.COOKIE_SECURE, path="/")


def resident_ctx(request: Request, db: Session = Depends(get_db)) -> RCtx:
    # Residents authenticate only with their own cookie (or a Bearer token). The staff cookie is never read here.
    token = request.cookies.get(config.RESIDENT_COOKIE_NAME)
    auth = request.headers.get("authorization", "")
    if token is None and auth.lower().startswith("bearer "):
        token = auth[7:]
    elif token is not None and request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-propvera-client") != "web":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing client header")
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    try:
        p = decode_resident_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    acct = db.get(ResidentAccount, int(p["sub"]))
    if acct is None or not acct.is_active or acct.token_version != p["tv"] or acct.org_id != p["org"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    tenant = db.get(Tenant, acct.tenant_id)
    if tenant is None or tenant.org_id != acct.org_id or tenant.status != "active" or tenant.archived_at or tenant.unit_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your portal access is no longer active. Contact your property manager.")
    unit = db.get(Unit, tenant.unit_id)
    prop = db.get(Property, unit.property_id) if unit else None
    if unit is None or prop is None or unit.archived_at or prop.archived_at:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your portal access is no longer active. Contact your property manager.")
    return RCtx(acct, tenant, unit, prop, request)


def _audit(db: Session, r: RCtx, action: str, entity: str, eid: Optional[int], summary: str) -> None:
    db.add(ActivityLog(org_id=r.org_id, actor_id=None, action=action, entity_type=entity, entity_id=eid, summary=f"Resident (tenant #{r.tenant.id}): {summary}", ip_address=ratelimit.client_ip(r.request)))


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class AcceptIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


def _me(r: RCtx) -> dict:
    return {"name": r.tenant.full_name, "email": r.account.email, "unit": r.unit.unit_number, "property": r.prop.name,
            "address": f"{r.prop.address_line1}, {r.prop.city}"}


@router.get("/invitations/{raw}")
def invite_info(raw: str, db: Session = Depends(get_db), _rl=Depends(ratelimit.limiter("rinvite", "AUTH_RATE_LIMIT_PER_15MIN", 900))):
    inv = db.scalar(select(ResidentInvite).where(ResidentInvite.token_hash == hash_token(raw)))
    if not inv or inv.accepted_at or inv.revoked_at or inv.expires_at < utcnow():
        raise HTTPException(404, "This invitation is not valid. Ask your property manager for a new one.")
    t = db.get(Tenant, inv.tenant_id)
    return {"email": inv.email, "name": t.full_name, "organization": db.get(Organization, inv.org_id).name}


@router.post("/invitations/{raw}/accept", status_code=201)
def accept_invite(raw: str, body: AcceptIn, request: Request, response: Response, db: Session = Depends(get_db),
                  _rl=Depends(ratelimit.limiter("rinvite", "AUTH_RATE_LIMIT_PER_15MIN", 900))):
    inv = db.scalar(select(ResidentInvite).where(ResidentInvite.token_hash == hash_token(raw)))
    if not inv or inv.accepted_at or inv.revoked_at or inv.expires_at < utcnow():
        raise HTTPException(404, "This invitation is not valid. Ask your property manager for a new one.")
    t = db.get(Tenant, inv.tenant_id)
    if not t or t.status != "active" or t.archived_at or t.unit_id is None:
        raise HTTPException(409, "This tenancy is not active")
    prob = password_problem(body.password, inv.email)
    if prob:
        raise HTTPException(422, f"password: {prob}")
    if db.scalar(select(ResidentAccount).where(or_(ResidentAccount.tenant_id == t.id, func.lower(ResidentAccount.email) == inv.email.lower()))):
        raise HTTPException(409, "A portal account already exists for this tenancy or email")
    acct = ResidentAccount(org_id=inv.org_id, tenant_id=t.id, email=inv.email.lower(), password_hash=hash_password(body.password), last_login_at=utcnow())
    db.add(acct)
    inv.accepted_at = utcnow()
    db.flush()
    db.add(ActivityLog(org_id=inv.org_id, actor_id=None, action="resident.account_created", entity_type="resident", entity_id=acct.id, summary=f"Resident portal account created for tenant #{t.id}", ip_address=ratelimit.client_ip(request)))
    db.commit()
    _cookie(response, create_resident_token(acct.id, acct.org_id, acct.token_version))
    return {"ok": True}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"rlogin|{body.email.lower()}|{ratelimit.client_ip(request)}"
    if ratelimit.peek_blocked(key, config.AUTH_RATE_LIMIT_PER_15MIN, 900):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed sign-in attempts. Wait 15 minutes.")
    a = db.scalar(select(ResidentAccount).where(func.lower(ResidentAccount.email) == body.email.lower()))
    if a is None or not a.is_active or not verify_password(body.password, a.password_hash):
        if a is None:
            burn_password_check(body.password)
        ratelimit.record(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect")
    ratelimit.clear(key)
    a.last_login_at = utcnow()
    db.commit()
    _cookie(response, create_resident_token(a.id, a.org_id, a.token_version))
    return {"ok": True}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(config.RESIDENT_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(r: RCtx = Depends(resident_ctx)):
    return _me(r)


# ------------------------------------------------------------------ reports
def _report_out(db: Session, rep: ResidentReport) -> dict:
    req = db.get(MaintenanceRequest, rep.request_id) if rep.request_id else None
    state = ("Waiting for review by your property manager" if rep.status == "submitted" else
             "Declined" if rep.status == "declined" else RESIDENT_STATUS.get(req.status, "Received") if req else "Received")
    return {"id": rep.id, "title": rep.title, "description": rep.description, "entry_permission": rep.entry_permission, "status": state,
            "submitted_at": rep.created_at.isoformat(), "reply": rep.reply_to_resident}


class ReportIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    entry_permission: bool = False


@router.get("/reports")
def reports(r: RCtx = Depends(resident_ctx), db: Session = Depends(get_db)):
    rows = db.scalars(select(ResidentReport).where(ResidentReport.org_id == r.org_id, ResidentReport.resident_id == r.account.id).order_by(ResidentReport.id.desc()).limit(100)).all()
    return {"items": [_report_out(db, x) for x in rows]}


@router.get("/reports/{rid}")
def report(rid: int, r: RCtx = Depends(resident_ctx), db: Session = Depends(get_db)):
    x = db.scalar(select(ResidentReport).where(ResidentReport.id == rid, ResidentReport.org_id == r.org_id, ResidentReport.resident_id == r.account.id))
    if not x:
        raise HTTPException(404, "Report not found")
    return _report_out(db, x)


@router.post("/reports", status_code=201)
def submit(body: ReportIn, r: RCtx = Depends(resident_ctx), db: Session = Depends(get_db), _rl=Depends(ratelimit.limiter("rreport", "RATE_LIMIT_PER_MINUTE"))):
    day = db.scalar(select(func.count()).select_from(ResidentReport).where(ResidentReport.resident_id == r.account.id, ResidentReport.created_at >= utcnow() - timedelta(days=1)))
    if day >= 10:
        raise HTTPException(429, "You have sent several reports today. Please wait for your property manager to respond.")
    rep = ResidentReport(org_id=r.org_id, resident_id=r.account.id, tenant_id=r.tenant.id, unit_id=r.unit.id, title=body.title.strip(), description=body.description.strip(),
                         entry_permission=body.entry_permission)
    db.add(rep)
    db.flush()
    _audit(db, r, "resident.report_submitted", "resident_report", rep.id, f"submitted '{rep.title}'")
    notify.notify_capability(db, r.org_id, "request.write", "resident_report", "New resident report", f"{r.prop.name}, unit {r.unit.unit_number}: {rep.title}", "/resident-reports", property_id=r.prop.id)
    db.commit()
    out = _report_out(db, rep)
    t = rules.triage(rep.title, rep.description)
    # Shown to the resident immediately; it does not change how staff handle the report.
    out["safety_notice"] = ("If anyone is in danger, or you smell gas or see fire or flooding, call your local emergency number now. Reports here are read by staff during working hours."
                            if t.safety_concern or (t.suggested_priority == "emergency") else None)
    return out


# ------------------------------------------------------------------ assistant (no AI: fixed routing and quoted documents)
class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)


@router.post("/assistant")
def assistant(body: AskIn, r: RCtx = Depends(resident_ctx), db: Session = Depends(get_db), _rl=Depends(ratelimit.limiter("rassist", "AI_RATE_LIMIT_PER_MINUTE"))):
    q = body.question.lower()
    out: dict = {"answers": [], "your_reports": [], "suggested_report": None, "notice": None,
                 "method": "Answers are quotes from documents your property manager shared with residents, plus the status of your own reports. Nothing is generated, and nothing is sent or changed unless you press Submit."}
    t = rules.triage(body.question, "")
    if t.suggested_priority == "emergency":
        out["notice"] = "If anyone is in danger, or you smell gas or see fire or flooding, call your local emergency number now. Do not wait for a reply here."
    if any(w in q for w in ("status", "update", "progress", "when will", "any news", "my request", "my report", "heard back")):
        rows = db.scalars(select(ResidentReport).where(ResidentReport.org_id == r.org_id, ResidentReport.resident_id == r.account.id).order_by(ResidentReport.id.desc()).limit(5)).all()
        out["your_reports"] = [_report_out(db, x) for x in rows]
    where = [KnowledgeDocument.org_id == r.org_id, KnowledgeDocument.deleted_at.is_(None), KnowledgeDocument.resident_visible.is_(True),
             or_(KnowledgeDocument.property_id.is_(None), KnowledgeDocument.property_id == r.prop.id)]
    found = kb.rank(db, r.org_id, where, body.question, 3)
    out["answers"] = [{"document": x["document"], "page": x["page"], "text": x["text"]} for x in found["results"]]
    if not out["answers"] and not out["your_reports"]:
        out["suggested_report"] = {"title": body.question[:80].strip().rstrip("?."), "description": body.question.strip()}
        out["message"] = "I could not find this in the documents shared with residents. You can send it to your property manager as a report. Review it and press Submit; nothing is sent until you do."
    _audit(db, r, "resident.assistant_asked", "resident_assistant", None, f"asked the assistant ({len(out['answers'])} passage(s))")  # the question text is not logged
    db.commit()
    return out


# ------------------------------------------------------------------ staff side
class InviteOut(BaseModel):
    invite_path: str
    expires_at: str


@staff.post("/tenants/{tid}/resident-invite", status_code=201)
def invite_resident(tid: int, ctx: Ctx = Depends(require("tenant.write")), db: Session = Depends(get_db)):
    from ..deps import get_owned
    t = get_owned(db, Tenant, tid, ctx, "Tenant")
    if t.archived_at or t.status != "active" or t.unit_id is None:
        raise HTTPException(409, "Only an active tenant registered to a unit can be invited")
    email = (t.email or "").strip().lower()
    if "@" not in email:
        raise HTTPException(422, "Add an email address to the tenant first")
    if db.scalar(select(ResidentAccount).where(ResidentAccount.tenant_id == t.id)):
        raise HTTPException(409, "This tenant already has a portal account")
    if db.scalar(select(ResidentAccount).where(func.lower(ResidentAccount.email) == email)):
        raise HTTPException(409, "That email already belongs to another resident account")
    for old in db.scalars(select(ResidentInvite).where(ResidentInvite.tenant_id == t.id, ResidentInvite.accepted_at.is_(None), ResidentInvite.revoked_at.is_(None))):
        old.revoked_at = utcnow()
    raw, h = new_secret_token()
    inv = ResidentInvite(org_id=ctx.org_id, tenant_id=t.id, email=email, token_hash=h, invited_by_id=ctx.user.id, expires_at=utcnow() + timedelta(days=7))
    db.add(inv)
    log(db, ctx, "resident.invited", "tenant", t.id, f"Invited tenant #{t.id} to the resident portal")
    db.commit()
    return {"invite_path": f"/resident/accept/{raw}", "expires_at": inv.expires_at.isoformat(), "email": email,
            "note": "Send this link to the resident yourself. It works once, for 7 days, and is not emailed by Propvera."}


@staff.get("/tenants/{tid}/resident-access")
def resident_access(tid: int, ctx: Ctx = Depends(require("tenant.write")), db: Session = Depends(get_db)):
    from ..deps import get_owned
    t = get_owned(db, Tenant, tid, ctx, "Tenant")
    a = db.scalar(select(ResidentAccount).where(ResidentAccount.tenant_id == t.id))
    pending = db.scalar(select(func.count()).select_from(ResidentInvite).where(ResidentInvite.tenant_id == t.id, ResidentInvite.accepted_at.is_(None), ResidentInvite.revoked_at.is_(None), ResidentInvite.expires_at > utcnow()))
    return {"has_account": bool(a), "active": bool(a and a.is_active), "last_login_at": a.last_login_at.isoformat() if a and a.last_login_at else None, "pending_invite": bool(pending)}


@staff.post("/tenants/{tid}/resident-access/revoke")
def revoke_access(tid: int, ctx: Ctx = Depends(require("tenant.write")), db: Session = Depends(get_db)):
    from ..deps import get_owned
    t = get_owned(db, Tenant, tid, ctx, "Tenant")
    a = db.scalar(select(ResidentAccount).where(ResidentAccount.tenant_id == t.id))
    for inv in db.scalars(select(ResidentInvite).where(ResidentInvite.tenant_id == t.id, ResidentInvite.accepted_at.is_(None), ResidentInvite.revoked_at.is_(None))):
        inv.revoked_at = utcnow()
    if a:
        a.is_active = False
        a.token_version += 1
    log(db, ctx, "resident.access_revoked", "tenant", t.id, f"Revoked resident portal access for tenant #{t.id}")
    db.commit()
    return {"ok": True}


def _staff_out(db: Session, x: ResidentReport) -> dict:
    t, u = db.get(Tenant, x.tenant_id), db.get(Unit, x.unit_id)
    p = db.get(Property, u.property_id)
    return {"id": x.id, "title": x.title, "description": x.description, "entry_permission": x.entry_permission, "status": x.status, "request_id": x.request_id,
            "reply_to_resident": x.reply_to_resident, "submitted_at": x.created_at.isoformat(), "decided_at": x.decided_at.isoformat() if x.decided_at else None,
            "tenant_name": t.full_name, "unit": u.unit_number, "property": p.name, "property_id": p.id, "unit_id": u.id,
            "safety_wording": [sg.label for sg in rules.triage(x.title, x.description).signals if sg.safety]}


def _load_report(db: Session, ctx: Ctx, rid: int) -> ResidentReport:
    x = db.scalar(select(ResidentReport).where(ResidentReport.id == rid, ResidentReport.org_id == ctx.org_id))
    if not x:
        raise HTTPException(404, "Report not found")
    assert_allowed(db, ctx, x, "Report")
    return x


@staff.get("/resident-reports")
def staff_reports(status_: Optional[str] = None, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    stmt = select(ResidentReport).where(ResidentReport.org_id == ctx.org_id)
    stmt = narrow(stmt, db, ctx, unit_clause, ResidentReport.unit_id)
    if status_ in ("submitted", "accepted", "declined"):
        stmt = stmt.where(ResidentReport.status == status_)
    rows = db.scalars(stmt.order_by(ResidentReport.id.desc()).limit(200)).all()
    return {"items": [_staff_out(db, x) for x in rows]}


class DeclineIn(BaseModel):
    reply: str = Field(min_length=3, max_length=1000)


class AcceptReportIn(BaseModel):
    reply: str = Field(default="", max_length=1000)


@staff.post("/resident-reports/{rid}/accept")
def accept_report(rid: int, body: AcceptReportIn, ctx: Ctx = Depends(require("request.write")), db: Session = Depends(get_db)):
    x = _load_report(db, ctx, rid)
    if x.status != "submitted":
        raise HTTPException(409, "This report has already been decided")
    u = db.get(Unit, x.unit_id)
    if u.archived_at:
        raise HTTPException(409, "That unit is archived")
    req = MaintenanceRequest(org_id=ctx.org_id, created_by_id=ctx.user.id, status="new", unit_id=x.unit_id, tenant_id=x.tenant_id, title=x.title,
                             description=x.description, source="portal", entry_permission=x.entry_permission)
    db.add(req)
    db.flush()
    wf.add_event(db, ctx, req, "created", "Created from a resident report (accepted by staff)", None, "new")
    x.status, x.request_id, x.reply_to_resident, x.decided_by_id, x.decided_at = "accepted", req.id, body.reply.strip(), ctx.user.id, utcnow()
    log(db, ctx, "resident.report_accepted", "resident_report", x.id, f"Accepted resident report #{x.id} as request #{req.id}")
    db.commit()
    return _staff_out(db, x)


@staff.post("/resident-reports/{rid}/decline")
def decline_report(rid: int, body: DeclineIn, ctx: Ctx = Depends(require("request.write")), db: Session = Depends(get_db)):
    x = _load_report(db, ctx, rid)
    if x.status != "submitted":
        raise HTTPException(409, "This report has already been decided")
    x.status, x.reply_to_resident, x.decided_by_id, x.decided_at = "declined", body.reply.strip(), ctx.user.id, utcnow()
    log(db, ctx, "resident.report_declined", "resident_report", x.id, f"Declined resident report #{x.id}")
    db.commit()
    return _staff_out(db, x)
