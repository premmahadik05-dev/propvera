"""Request dependencies: authenticated context, permission checks, org-scoped lookups, activity logging."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, TypeVar

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import ActivityLog, Membership, Organization, User
from .permissions import ROLE_LABELS, can
from .security import decode_token

bearer = HTTPBearer(auto_error=False)
T = TypeVar("T")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class Ctx:
    user: User
    membership: Membership
    request: Request

    @property
    def org_id(self) -> int:
        return self.membership.org_id

    @property
    def role(self) -> str:
        return self.membership.role

    def can(self, capability: str) -> bool:
        return can(self.role, capability)

    @property
    def ip(self) -> Optional[str]:
        return self.request.client.host if self.request.client else None


def current_ctx(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                db: Session = Depends(get_db)) -> Ctx:
    token = creds.credentials if creds else None
    via_cookie = False
    if token is None:
        token = request.cookies.get(config.COOKIE_NAME)
        via_cookie = token is not None
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    # CSRF defence for cookie sessions: browsers cannot add a custom header cross-site without a CORS preflight,
    # and CORS only allows our own origins.
    if via_cookie and request.method not in SAFE_METHODS and request.headers.get("x-propvera-client") != "web":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing client header")
    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active or user.token_version != payload["tv"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    m = db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.org_id == payload["org"],
                                           Membership.status == "active"))
    if m is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    return Ctx(user, m, request)


def require(capability: str):
    def dep(ctx: Ctx = Depends(current_ctx)) -> Ctx:
        if not ctx.can(capability):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Your role ({ROLE_LABELS[ctx.role]}) cannot do this")
        return ctx
    return dep


def require_org_wide(capability: str):
    """Like require(), and additionally refuses members who are restricted to specific properties.

    For actions that change organization-wide configuration or read organization-wide data that is not tagged by property."""
    base = require(capability)

    def dep(ctx: Ctx = Depends(base), db: Session = Depends(get_db)) -> Ctx:
        from .scope import forbid_if_restricted
        forbid_if_restricted(db, ctx, "change organization-wide settings")
        return ctx
    return dep


def get_owned(db: Session, model: type[T], obj_id: int, ctx: Ctx, label: str | None = None) -> T:
    """Fetch a row by id only if it belongs to the caller's organization.

    Rows from other organizations return 404 (not 403) so ids from other tenants are not disclosed.
    """
    obj = db.scalar(select(model).where(model.id == obj_id, model.org_id == ctx.org_id))  # type: ignore[attr-defined]
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label or model.__name__} not found")
    from .scope import assert_allowed
    assert_allowed(db, ctx, obj, label or model.__name__)  # property-level access (no-op for unrestricted members)
    return obj


def log(db: Session, ctx: Ctx, action: str, entity_type: str, entity_id: int | None, summary: str) -> None:
    db.add(ActivityLog(org_id=ctx.org_id, actor_id=ctx.user.id, action=action, entity_type=entity_type,
                       entity_id=entity_id, summary=summary, ip_address=ctx.ip))


def org_of(db: Session, ctx: Ctx) -> Organization:
    return db.get(Organization, ctx.org_id)
