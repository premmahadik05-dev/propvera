"""Organization settings, members and roles, audit log, data export."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from .. import ai, schemas as s
from ..common import PageParams, page_out, paginate
from ..db import get_db
from ..deps import Ctx, log, org_of, require, require_org_wide
from ..scope import forbid_if_restricted, is_restricted
from ..models import (VERIFICATION_POLICY_DEFAULT, ActivityLog, MaintenanceRequest, Membership, MembershipProperty, Property, Tenant, Unit, User, Vendor, WorkOrder)
from ..permissions import ROLE_LABELS
from ..services import email as mail

router = APIRouter(prefix="/api", tags=["organization"])


@router.get("/org/settings")
def get_settings(ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    o = org_of(db, ctx)
    return s.settings_out(o, o.settings)


@router.put("/org/settings")
def update_settings(body: s.OrgSettingsIn, ctx: Ctx = Depends(require_org_wide("org.manage")), db: Session = Depends(get_db)):
    o = org_of(db, ctx)
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in data:
        o.name = data.pop("name")
    if "due_hours" in data:
        o.settings.due_hours = {**o.settings.due_hours, **data.pop("due_hours")}
    if "verification_policy" in data:
        o.settings.verification_policy = {**VERIFICATION_POLICY_DEFAULT, **(o.settings.verification_policy or {}),
                                          **data.pop("verification_policy")}
    for k, v in data.items():
        setattr(o.settings, k, v)
    log(db, ctx, "org.settings_updated", "organization", o.id, "Updated organization settings")
    db.commit()
    db.refresh(o)
    return s.settings_out(o, o.settings)


@router.get("/org/members")
def members(ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Membership).where(Membership.org_id == ctx.org_id).options(selectinload(Membership.user))
                      .order_by(Membership.id)).all()
    if not ctx.can("users.manage") or is_restricted(db, ctx):  # assignable-staff picker: names only, no contact details or login times
        return [{"user_id": m.user_id, "name": m.user.name, "role": m.role, "role_label": ROLE_LABELS[m.role]}
                for m in rows if m.status == "active"]
    pmap = _prop_map(db, [m.id for m in rows])
    return [s.member_out(m, pmap.get(m.id)) for m in rows]


def _prop_map(db: Session, mids: list[int]) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    if mids:
        for mid, pid in db.execute(select(MembershipProperty.membership_id, MembershipProperty.property_id)
                                   .where(MembershipProperty.membership_id.in_(mids)).order_by(MembershipProperty.property_id)):
            out.setdefault(mid, []).append(pid)
    return out


@router.put("/org/members/{user_id}/properties")
def set_member_properties(user_id: int, body: s.MemberPropertiesIn, ctx: Ctx = Depends(require("users.manage")),
                          db: Session = Depends(get_db)):
    """Restrict a member to specific properties (empty list = organization-wide access again)."""
    forbid_if_restricted(db, ctx, "change other people's property access")
    m = db.scalar(select(Membership).where(Membership.org_id == ctx.org_id, Membership.user_id == user_id)
                  .options(selectinload(Membership.user)))
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    if m.user_id == ctx.user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own role or access")
    if ctx.role != "owner" and m.role in ("owner", "admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can change property access for owners and administrators")
    pids = sorted(set(body.property_ids))
    if pids:
        found = set(db.scalars(select(Property.id).where(Property.org_id == ctx.org_id, Property.id.in_(pids))).all())
        if found != set(pids):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "property_ids: unknown property")
    before = sorted(_prop_map(db, [m.id]).get(m.id, []))
    db.execute(delete(MembershipProperty).where(MembershipProperty.membership_id == m.id))
    for pid in pids:
        db.add(MembershipProperty(membership_id=m.id, property_id=pid))
    log(db, ctx, "member.property_access", "user", m.user_id,
        f"Property access for {m.user.email}: {'all properties' if not before else before} -> {'all properties' if not pids else pids}")
    db.commit()
    return s.member_out(m, pids)


@router.patch("/org/members/{user_id}")
def update_member(user_id: int, body: s.MemberUpdateIn, ctx: Ctx = Depends(require("users.manage")),
                  db: Session = Depends(get_db)):
    forbid_if_restricted(db, ctx, "manage team members")
    m = db.scalar(select(Membership).where(Membership.org_id == ctx.org_id, Membership.user_id == user_id)
                  .options(selectinload(Membership.user)))
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    if m.user_id == ctx.user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own role or access")
    if ctx.role != "owner" and (m.role == "owner" or body.role == "owner"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can change owners or grant ownership")
    if m.role == "owner" and (body.role not in (None, "owner") or body.status == "suspended"):
        owners = db.scalar(select(func.count()).select_from(Membership).where(
            Membership.org_id == ctx.org_id, Membership.role == "owner", Membership.status == "active"))
        if owners <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "An organization must keep at least one active owner")
    changes = []
    if body.role and body.role != m.role:
        changes.append(f"role {ROLE_LABELS[m.role]} -> {ROLE_LABELS[body.role]}")
        m.role = body.role
    if body.status and body.status != m.status:
        changes.append(f"status {m.status} -> {body.status}")
        m.status = body.status
    if changes:
        log(db, ctx, "member.updated", "user", m.user_id, f"Changed {m.user.email}: {', '.join(changes)}")
        db.commit()
    return s.member_out(m)


@router.get("/org/activity")
def activity(action: Optional[str] = None, entity_type: Optional[str] = None, actor_id: Optional[int] = None,
             pp: PageParams = Depends(), ctx: Ctx = Depends(require("audit.view")), db: Session = Depends(get_db)):
    forbid_if_restricted(db, ctx, "view the organization-wide audit log")
    stmt = select(ActivityLog).where(ActivityLog.org_id == ctx.org_id)
    if action:
        stmt = stmt.where(ActivityLog.action.like(action.replace("%", "") + "%"))
    if entity_type:
        stmt = stmt.where(ActivityLog.entity_type == entity_type)
    if actor_id:
        stmt = stmt.where(ActivityLog.actor_id == actor_id)
    total, rows = paginate(db, stmt.order_by(ActivityLog.id.desc()), pp, (selectinload(ActivityLog.actor),))
    return page_out([s.activity_out(a) for a in rows], total, pp)


@router.get("/org/export")
def export(ctx: Ctx = Depends(require("data.export")), db: Session = Depends(get_db)):
    """Full JSON export of this organization's records (includes tenant contact details; handle accordingly)."""
    forbid_if_restricted(db, ctx, "export organization-wide data")
    org = ctx.org_id

    def rows(model, cols):
        return [{c: getattr(r, c) for c in cols} for r in db.scalars(select(model).where(model.org_id == org)).all()]
    data = {
        "properties": rows(Property, ["id", "name", "address_line1", "city", "region", "postal_code", "status"]),
        "units": rows(Unit, ["id", "property_id", "unit_number", "occupancy_status"]),
        "tenants": rows(Tenant, ["id", "unit_id", "full_name", "email", "phone", "status"]),
        "vendors": rows(Vendor, ["id", "name", "email", "phone", "is_active"]),
        "requests": rows(MaintenanceRequest, ["id", "title", "description", "status", "priority", "category",
                                              "unit_id", "tenant_id", "created_at", "due_date", "closed_at"]),
        "work_orders": rows(WorkOrder, ["id", "request_id", "vendor_id", "status", "estimated_cost_cents",
                                        "actual_cost_cents", "created_at"]),
    }
    log(db, ctx, "org.exported", "organization", org, "Exported organization data")
    db.commit()
    return data


@router.get("/org/system-status")
def system_status(ctx: Ctx = Depends(require("org.manage"))):
    """Admin diagnostics: what is configured. Never returns key values."""
    return {"ai": ai.ai_status(), "email": {"configured": mail.configured()}}
