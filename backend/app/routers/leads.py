"""Demo requests from the public website, and the admin screens to work them.

Public side (no sign-in): GET /api/public/demo-request/form returns a short-lived signed token; POST /api/public/demo-request stores a lead.
Spam defences, none of which needs a third-party service: a hidden honeypot field (bots fill it; the reply looks like success but nothing is
stored), a signed time token (a form submitted faster than a human can type, or with an old or forged token, is rejected), a per-IP limit
(in memory, never stored), a per-email daily limit and a daily total (counted in the database), and exact-repeat detection (the same email
and message returns the same success reply without creating a second lead). Nothing public ever returns lead data.

Admin side: /api/leads... Leads are platform-level, not per-organization, so the normal role table is not enough on its own (every customer
organization has its own owners and admins). A user may manage leads only if they hold Owner or Administrator in their current organization AND
are a "lead admin": listed in PROPVERA_LEAD_ADMIN_EMAILS, or, when that list is empty, the Owner of the first organization on this install.
Everyone else gets 403.
"""
from __future__ import annotations

import hashlib
import re
import time
from datetime import timedelta
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from .. import config, ratelimit
from ..db import get_db
from ..deps import Ctx, current_ctx
from ..models import LEAD_STATUSES, Lead, Membership, Organization, User, utcnow

pub = APIRouter(prefix="/api/public", tags=["public"])
admin = APIRouter(prefix="/api/leads", tags=["leads"])

_AUD = "propvera-demo-form"
_MAX_AGE = 2 * 3600
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LINKS = re.compile(r"(https?://|www\.)", re.I)


def _clean(v: str) -> str:
    return _CTRL.sub("", v).strip()


def _one_line(v: str) -> str:
    return " ".join(_clean(v).split())


class DemoIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    company: str = Field(min_length=2, max_length=160)
    job_title: str = Field(default="", max_length=120)
    property_count: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    message: str = Field(min_length=10, max_length=2000)
    token: str = Field(min_length=10, max_length=600)
    website: str = Field(default="", max_length=200)  # honeypot: real visitors never see or fill this

    @field_validator("name", "company", "job_title", mode="before")
    @classmethod
    def _line(cls, v):
        return _one_line(v) if isinstance(v, str) else v

    @field_validator("message", mode="before")
    @classmethod
    def _msg(cls, v):
        return _clean(v) if isinstance(v, str) else v

    @field_validator("name", "company")
    @classmethod
    def _min(cls, v: str) -> str:
        if len(v) < 2:
            raise ValueError("Please enter at least 2 characters")
        return v

    @field_validator("message")
    @classmethod
    def _msg_len(cls, v: str) -> str:
        if len(v) < 10:
            raise ValueError("Please tell us a little more (at least 10 characters)")
        if len(_LINKS.findall(v)) > 2:
            raise ValueError("Please remove extra links from the message")
        return v


def _make_token() -> str:
    return jwt.encode({"aud": _AUD, "iat": int(time.time())}, config.JWT_SECRET, algorithm="HS256")


def _token_age(token: str) -> Optional[int]:
    try:
        p = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"], audience=_AUD, options={"verify_exp": False})
        return int(time.time()) - int(p["iat"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


@pub.get("/demo-request/form")
def demo_form():
    return {"token": _make_token(), "limits": {"message_max": 2000}}


@pub.post("/demo-request", status_code=status.HTTP_201_CREATED)
def submit_demo(body: DemoIn, request: Request, db: Session = Depends(get_db)):
    ok = {"received": True, "message": "Thank you. Your demo request has been received and the Propvera team will reply by email."}
    age = _token_age(body.token)
    if age is None or age > _MAX_AGE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "form_expired", "message": "This form has expired. Please reload the page and try again."})
    if age < config.LEAD_MIN_FILL_SECONDS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "too_fast", "message": "That was very quick. Please check your details and submit again."})
    ip = ratelimit.client_ip(request)
    if not ratelimit.hit(f"lead|{ip}", config.LEADS_PER_IP_PER_HOUR, 3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {"code": "rate_limited", "message": "Too many requests from your network. Please try again later."}, headers={"Retry-After": "3600"})
    if body.website.strip():
        return ok  # honeypot tripped: look like success, store nothing
    email = str(body.email).lower()
    mhash = hashlib.sha256(" ".join(body.message.lower().split()).encode()).hexdigest()
    day_ago = utcnow() - timedelta(days=1)
    if db.scalar(select(Lead.id).where(Lead.email == email, Lead.message_hash == mhash).limit(1)):
        return ok  # exact repeat (double click, retry): already have it
    if (db.scalar(select(func.count()).select_from(Lead).where(Lead.email == email, Lead.created_at >= day_ago)) or 0) >= config.LEADS_PER_EMAIL_PER_DAY:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {"code": "email_limit", "message": "We already have several requests from this email address. We will be in touch."})
    if (db.scalar(select(func.count()).select_from(Lead).where(Lead.created_at >= day_ago)) or 0) >= config.LEADS_TOTAL_PER_DAY:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {"code": "busy", "message": "We are receiving a lot of requests right now. Please try again later."})
    db.add(Lead(name=body.name, email=email, company=body.company, job_title=body.job_title, property_count=body.property_count,
                message=body.message, message_hash=mhash))
    db.commit()
    return ok


# ------------------------------- admin -------------------------------
def is_lead_admin(db: Session, ctx: Ctx) -> bool:
    if ctx.role not in ("owner", "admin"):
        return False
    if config.LEAD_ADMIN_EMAILS:
        return ctx.user.email.lower() in config.LEAD_ADMIN_EMAILS
    first = db.scalar(select(Organization.id).order_by(Organization.id).limit(1))
    return ctx.role == "owner" and ctx.org_id == first


def lead_admin(ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)) -> Ctx:
    if not is_lead_admin(db, ctx):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the platform administrator can view demo requests")
    return ctx


def _out(l: Lead, full: bool = False) -> dict:
    d = {"id": l.id, "name": l.name, "email": l.email, "company": l.company, "job_title": l.job_title, "property_count": l.property_count,
         "status": l.status, "created_at": l.created_at, "updated_at": l.updated_at, "snippet": l.message[:140]}
    if full:
        d.update(message=l.message, internal_notes=l.internal_notes)
    return d


@admin.get("/access")
def access(ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)):
    return {"allowed": is_lead_admin(db, ctx)}


@admin.get("")
def list_leads(q: str = Query("", max_length=100), status_: str = Query("", alias="status"), page: int = Query(1, ge=1), per_page: int = Query(25, ge=1, le=100),
               ctx: Ctx = Depends(lead_admin), db: Session = Depends(get_db)):
    if status_ and status_ not in LEAD_STATUSES:
        raise HTTPException(422, "Unknown status")
    stmt = select(Lead)
    if status_:
        stmt = stmt.where(Lead.status == status_)
    if q.strip():
        like = f"%{q.strip().lower().replace('%', '').replace('_', '')}%"
        stmt = stmt.where(or_(func.lower(Lead.name).like(like), func.lower(Lead.email).like(like), func.lower(Lead.company).like(like),
                              func.lower(Lead.message).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Lead.created_at.desc(), Lead.id.desc()).offset((page - 1) * per_page).limit(per_page)).all()
    counts = dict(db.execute(select(Lead.status, func.count()).group_by(Lead.status)).all())
    return {"items": [_out(l) for l in rows], "total": total, "page": page, "per_page": per_page, "counts": {s: counts.get(s, 0) for s in LEAD_STATUSES}}


def _get(db: Session, lead_id: int) -> Lead:
    l = db.get(Lead, lead_id)
    if l is None:
        raise HTTPException(404, "Lead not found")
    return l


@admin.get("/{lead_id}")
def get_lead(lead_id: int, ctx: Ctx = Depends(lead_admin), db: Session = Depends(get_db)):
    return _out(_get(db, lead_id), full=True)


class LeadPatch(BaseModel):
    status: Optional[str] = None
    internal_notes: Optional[str] = Field(default=None, max_length=5000)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v is not None and v not in LEAD_STATUSES:
            raise ValueError("Status must be one of: " + ", ".join(LEAD_STATUSES))
        return v


@admin.patch("/{lead_id}")
def update_lead(lead_id: int, body: LeadPatch, ctx: Ctx = Depends(lead_admin), db: Session = Depends(get_db)):
    l = _get(db, lead_id)
    if body.status is None and body.internal_notes is None:
        raise HTTPException(422, "Nothing to update")
    if body.status is not None:
        l.status = body.status
    if body.internal_notes is not None:
        l.internal_notes = _clean(body.internal_notes)
    l.updated_at = utcnow()
    db.commit()
    return _out(l, full=True)
