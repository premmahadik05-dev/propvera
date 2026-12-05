"""Sign in/out, sign up, session, profile, organizations, invitations."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config, ratelimit
from .. import schemas as s
from ..ai import ai_status
from ..db import get_db
from ..deps import Ctx, current_ctx, log, require
from ..models import (CATEGORIES, PRIORITIES, TRADES, Invitation, Membership, MembershipProperty, Property, Organization, OrganizationSettings, User,
                      utcnow)
from ..permissions import CAPABILITIES, ROLE_DESCRIPTIONS, ROLE_LABELS, ROLES, capabilities_for
from ..security import (burn_password_check, create_token, hash_password, hash_token, new_secret_token, password_problem,
                        verify_password)

router = APIRouter(prefix="/api", tags=["auth"])


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(config.COOKIE_NAME, token, max_age=config.SESSION_HOURS * 3600, httponly=True,
                        samesite="strict", secure=config.COOKIE_SECURE, path="/")


def _memberships(db: Session, user: User) -> list[dict]:
    rows = db.scalars(select(Membership).where(Membership.user_id == user.id, Membership.status == "active")).all()
    return [{"org_id": m.org_id, "org_name": m.org.name, "role": m.role, "role_label": ROLE_LABELS[m.role]} for m in rows]


def _me(db: Session, ctx: Ctx) -> dict:
    from ..scope import scope_of
    org = db.get(Organization, ctx.org_id)
    sc = scope_of(db, ctx)
    caps = capabilities_for(ctx.role)
    if sc is not None:  # UI hint only; the API enforces these independently
        caps = [c for c in caps if c not in ("copilot.use", "audit.view", "data.export", "property.write", "users.manage", "org.manage")]
    return {"user": s.user_out(ctx.user), "org": s.settings_out(org, org.settings), "role": ctx.role,
            "role_label": ROLE_LABELS[ctx.role], "capabilities": caps, "property_ids": sorted(sc) if sc else [],
            "memberships": _memberships(db, ctx.user), "notification_prefs": ctx.membership.notification_prefs}


def _session_response(request: Request, response: Response, user: User, mem: Membership, db: Session) -> dict:
    token = create_token(user.id, mem.org_id, user.token_version)
    _set_cookie(response, token)
    ctx = Ctx(user, mem, request)
    body = _me(db, ctx)
    # The browser app sends this header and relies on the httpOnly cookie, so JavaScript never sees the token.
    # Other API clients (scripts, tests) get the token in the body to use as a Bearer token.
    if request.headers.get("x-propvera-client") != "web":
        body["access_token"] = token
    return body


def _first_membership(db: Session, user: User) -> Membership | None:
    return db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.status == "active")
                     .order_by(Membership.id))


def _new_org(db: Session, name: str, owner: User) -> Membership:
    org = Organization(name=name)
    db.add(org)
    db.flush()
    db.add(OrganizationSettings(org_id=org.id))
    mem = Membership(user_id=owner.id, org_id=org.id, role="owner")
    db.add(mem)
    db.flush()
    return mem


# ---------------------------------------------------------------- public
@router.get("/public/config")
def public_config():
    return {"demo_mode": config.DEMO_MODE, "env": config.ENV}


@router.post("/auth/login")
def login(body: s.LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"login|{body.email.lower()}|{ratelimit.client_ip(request)}"
    if ratelimit.peek_blocked(key, config.AUTH_RATE_LIMIT_PER_15MIN, 900):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed sign-in attempts. Wait 15 minutes.")
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    mem = _first_membership(db, user) if user else None
    if user is None or not user.is_active or mem is None or not verify_password(body.password, user.password_hash):
        if user is None:
            burn_password_check(body.password)
        ratelimit.record(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect")
    ratelimit.clear(key)
    user.last_login_at = utcnow()
    db.commit()
    return _session_response(request, response, user, mem, db)


@router.post("/auth/signup", status_code=201)
def signup(body: s.SignupIn, request: Request, response: Response, db: Session = Depends(get_db),
           _rl=Depends(ratelimit.limiter("signup", "AUTH_RATE_LIMIT_PER_15MIN", 900))):
    problem = password_problem(body.password, body.email)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"password: {problem}")
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(email=body.email.lower(), name=body.name, password_hash=hash_password(body.password),
                last_login_at=utcnow())
    db.add(user)
    db.flush()
    mem = _new_org(db, body.org_name, user)
    ctx = Ctx(user, mem, request)
    log(db, ctx, "org.created", "organization", mem.org_id, f"Created organization {body.org_name}")
    db.commit()
    return _session_response(request, response, user, mem, db)


@router.post("/auth/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(config.COOKIE_NAME, path="/")


# ---------------------------------------------------------------- session / profile
@router.get("/auth/me")
def me(ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)):
    return _me(db, ctx)


@router.get("/meta")
def meta(ctx: Ctx = Depends(current_ctx)):
    return {"ai": ai_status(), "categories": list(CATEGORIES), "priorities": list(PRIORITIES), "trades": list(TRADES),
            "roles": [{"id": r, "label": ROLE_LABELS[r], "description": ROLE_DESCRIPTIONS[r],
                       "capabilities": capabilities_for(r)} for r in ROLES],
            "email_configured": bool(config.SMTP_HOST and config.SMTP_FROM), "demo_mode": config.DEMO_MODE}


@router.patch("/auth/profile")
def update_profile(body: s.ProfileIn, ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)):
    ctx.user.name, ctx.user.phone = body.name, body.phone
    log(db, ctx, "user.profile_updated", "user", ctx.user.id, "Updated own profile")
    db.commit()
    return _me(db, ctx)


@router.post("/auth/password")
def change_password(body: s.PasswordChangeIn, request: Request, response: Response, ctx: Ctx = Depends(current_ctx),
                    db: Session = Depends(get_db)):
    if not verify_password(body.current_password, ctx.user.password_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Current password is incorrect")
    problem = password_problem(body.new_password, ctx.user.email)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"new_password: {problem}")
    ctx.user.password_hash = hash_password(body.new_password)
    ctx.user.token_version += 1  # signs out every other session
    log(db, ctx, "user.password_changed", "user", ctx.user.id, "Changed own password")
    db.commit()
    return _session_response(request, response, ctx.user, ctx.membership, db)


@router.post("/auth/sign-out-everywhere", status_code=204)
def sign_out_everywhere(response: Response, ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)):
    ctx.user.token_version += 1
    log(db, ctx, "user.sessions_revoked", "user", ctx.user.id, "Signed out of all sessions")
    db.commit()
    response.delete_cookie(config.COOKIE_NAME, path="/")


@router.put("/auth/notification-prefs")
def set_prefs(body: s.PrefsIn, ctx: Ctx = Depends(current_ctx), db: Session = Depends(get_db)):
    ctx.membership.notification_prefs = body.model_dump()
    db.commit()
    return ctx.membership.notification_prefs


@router.post("/auth/switch-org")
def switch_org(body: s.SwitchOrgIn, request: Request, response: Response, ctx: Ctx = Depends(current_ctx),
               db: Session = Depends(get_db)):
    mem = db.scalar(select(Membership).where(Membership.user_id == ctx.user.id, Membership.org_id == body.org_id,
                                             Membership.status == "active"))
    if mem is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    return _session_response(request, response, ctx.user, mem, db)


@router.post("/orgs", status_code=201)
def create_org(body: s.NewOrgIn, request: Request, response: Response, ctx: Ctx = Depends(current_ctx),
               db: Session = Depends(get_db)):
    mem = _new_org(db, body.name, ctx.user)
    log(db, Ctx(ctx.user, mem, request), "org.created", "organization", mem.org_id, f"Created organization {body.name}")
    db.commit()
    return _session_response(request, response, ctx.user, mem, db)


# ---------------------------------------------------------------- invitations
def _invite_out(i: Invitation) -> dict:
    state = "accepted" if i.accepted_at else "revoked" if i.revoked_at else "expired" if i.expires_at < utcnow() else "pending"
    return {"id": i.id, "email": i.email, "role": i.role, "role_label": ROLE_LABELS[i.role], "state": state,
            "expires_at": i.expires_at, "created_at": i.created_at, "invited_by_name": i.invited_by.name,
            "property_ids": i.property_ids or []}


@router.get("/invitations")
def list_invitations(ctx: Ctx = Depends(require("users.manage")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Invitation).where(Invitation.org_id == ctx.org_id).order_by(Invitation.id.desc())).all()
    return [_invite_out(i) for i in rows]


@router.post("/invitations", status_code=201)
def create_invitation(body: s.InviteIn, ctx: Ctx = Depends(require("users.manage")), db: Session = Depends(get_db)):
    if body.role == "admin" and ctx.role not in ("owner", "admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner or administrator can invite administrators")
    exists = db.scalar(select(Membership).join(User, User.id == Membership.user_id).where(
        Membership.org_id == ctx.org_id, func.lower(User.email) == body.email.lower()))
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "That person is already a member of this organization")
    raw, hashed = new_secret_token()
    from ..scope import forbid_if_restricted
    forbid_if_restricted(db, ctx, "invite people")
    pids = sorted(set(body.property_ids))
    if pids:
        found = set(db.scalars(select(Property.id).where(Property.org_id == ctx.org_id, Property.id.in_(pids))).all())
        if found != set(pids):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "property_ids: unknown property")
    inv = Invitation(org_id=ctx.org_id, email=body.email.lower(), role=body.role, token_hash=hashed,
                     invited_by_id=ctx.user.id, expires_at=utcnow() + timedelta(days=7), property_ids=pids)
    db.add(inv)
    db.flush()
    log(db, ctx, "invitation.created", "invitation", inv.id, f"Invited {inv.email} as {ROLE_LABELS[inv.role]}")
    db.commit()
    db.refresh(inv)
    # The link is shown ONCE. Propvera does not email it; copy it to the invitee yourself.
    return {**_invite_out(inv), "invite_path": f"/accept-invite/{raw}"}


@router.delete("/invitations/{iid}", status_code=204)
def revoke_invitation(iid: int, ctx: Ctx = Depends(require("users.manage")), db: Session = Depends(get_db)):
    inv = db.scalar(select(Invitation).where(Invitation.id == iid, Invitation.org_id == ctx.org_id))
    if inv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    if inv.accepted_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "That invitation was already accepted")
    inv.revoked_at = utcnow()
    log(db, ctx, "invitation.revoked", "invitation", inv.id, f"Revoked invitation for {inv.email}")
    db.commit()


def _find_invite(db: Session, raw: str) -> Invitation:
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(raw)))
    if inv is None or inv.accepted_at or inv.revoked_at or inv.expires_at < utcnow():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This invitation is invalid, expired or already used")
    return inv


@router.get("/invitations/by-token/{raw}")
def invitation_info(raw: str, db: Session = Depends(get_db),
                    _rl=Depends(ratelimit.limiter("invite", "AUTH_RATE_LIMIT_PER_15MIN", 900))):
    inv = _find_invite(db, raw)
    org = db.get(Organization, inv.org_id)
    exists = db.scalar(select(User.id).where(func.lower(User.email) == inv.email)) is not None
    return {"email": inv.email, "role_label": ROLE_LABELS[inv.role], "org_name": org.name, "existing_account": exists}


@router.post("/invitations/by-token/{raw}/accept")
def accept_invitation(raw: str, body: s.AcceptInviteIn, request: Request, response: Response,
                      db: Session = Depends(get_db),
                      _rl=Depends(ratelimit.limiter("invite", "AUTH_RATE_LIMIT_PER_15MIN", 900))):
    inv = _find_invite(db, raw)
    user = db.scalar(select(User).where(func.lower(User.email) == inv.email))
    if user is not None:
        if not verify_password(body.password, user.password_hash):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Enter the password of your existing Propvera account")
    else:
        if not body.name:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "name: Enter your name")
        problem = password_problem(body.password, inv.email)
        if problem:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"password: {problem}")
        user = User(email=inv.email, name=body.name, password_hash=hash_password(body.password))
        db.add(user)
        db.flush()
    mem = Membership(user_id=user.id, org_id=inv.org_id, role=inv.role)
    db.add(mem)
    db.flush()
    for pid in (inv.property_ids or []):
        db.add(MembershipProperty(membership_id=mem.id, property_id=pid))
    inv.accepted_at = utcnow()
    user.last_login_at = utcnow()
    db.flush()
    log(db, Ctx(user, mem, request), "invitation.accepted", "invitation", inv.id, f"{user.name} joined as {ROLE_LABELS[inv.role]}")
    db.commit()
    return _session_response(request, response, user, mem, db)
