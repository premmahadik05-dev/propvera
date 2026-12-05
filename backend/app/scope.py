"""Property-level access scope.

A membership with NO rows in ``membership_properties`` is unrestricted inside its organization (the original
behaviour). A membership with one or more rows is restricted to exactly those properties: every record that
belongs to a property (units, tenants, requests, work orders, approvals, attachments, messages, and all
aggregates built from them) is hidden from that member, and hidden records answer 404, not 403.

Organization-wide records (vendors, settings, members, audit log) are not property-owned and are not narrowed.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import false, select
from sqlalchemy.orm import Session

from .models import (ResidentReport, SLAAlert, Approval, Attachment, Communication, MaintenanceRequest, MembershipProperty, Property, Tenant,
                     Unit, WorkOrder)


def scope_of(db: Session, ctx) -> Optional[frozenset[int]]:
    """None = unrestricted. Otherwise the set of property ids this member may see (cached on the context)."""
    cached = ctx.__dict__.get("_scope", "unset")
    if cached != "unset":
        return cached
    ids = frozenset(db.scalars(select(MembershipProperty.property_id).where(
        MembershipProperty.membership_id == ctx.membership.id)).all())
    val = ids if ids else None
    ctx.__dict__["_scope"] = val
    return val


def is_restricted(db: Session, ctx) -> bool:
    return scope_of(db, ctx) is not None


def unit_clause(db: Session, ctx, unit_col=Unit.id):
    """SQL clause limiting a unit-id column to allowed properties; None when unrestricted."""
    sc = scope_of(db, ctx)
    if sc is None:
        return None
    return unit_col.in_(select(Unit.id).where(Unit.property_id.in_(sc)))


def property_clause(db: Session, ctx, prop_col=Property.id):
    sc = scope_of(db, ctx)
    return None if sc is None else prop_col.in_(sc)


def request_clause(db: Session, ctx, req_col=MaintenanceRequest.id):
    sc = scope_of(db, ctx)
    if sc is None:
        return None
    return req_col.in_(select(MaintenanceRequest.id).where(
        MaintenanceRequest.unit_id.in_(select(Unit.id).where(Unit.property_id.in_(sc)))))


def narrow(stmt, db: Session, ctx, clause_fn, col):
    c = clause_fn(db, ctx, col)
    return stmt if c is None else stmt.where(c)


def _unit_property(db: Session, unit_id: Optional[int]) -> Optional[int]:
    if unit_id is None:
        return None
    u = db.get(Unit, unit_id)
    return u.property_id if u else None


def property_of(db: Session, obj) -> Optional[int]:
    """The property a record belongs to, or None if it is not property-owned (or has no property)."""
    if isinstance(obj, Property):
        return obj.id
    if isinstance(obj, Unit):
        return obj.property_id
    if isinstance(obj, MaintenanceRequest):
        return _unit_property(db, obj.unit_id)
    if isinstance(obj, WorkOrder):
        r = db.get(MaintenanceRequest, obj.request_id)
        return _unit_property(db, r.unit_id) if r else None
    if isinstance(obj, Tenant):
        return _unit_property(db, obj.unit_id)
    if isinstance(obj, ResidentReport):
        return _unit_property(db, obj.unit_id)
    if isinstance(obj, SLAAlert):
        return obj.property_id
    if isinstance(obj, Approval):
        w = db.get(WorkOrder, obj.work_order_id)
        return property_of(db, w) if w else None
    if isinstance(obj, Communication):
        if obj.request_id:
            r = db.get(MaintenanceRequest, obj.request_id)
            return _unit_property(db, r.unit_id) if r else None
        if obj.tenant_id:
            t = db.get(Tenant, obj.tenant_id)
            return _unit_property(db, t.unit_id) if t else None
        return None
    if isinstance(obj, Attachment):
        model = {"property": Property, "unit": Unit, "request": MaintenanceRequest, "work_order": WorkOrder}[obj.entity_type]
        parent = db.get(model, obj.entity_id)
        return property_of(db, parent) if parent else None
    return -1  # not property-owned (vendors, etc.)


PROPERTY_OWNED = (ResidentReport, SLAAlert, Property, Unit, MaintenanceRequest, WorkOrder, Tenant, Approval, Communication, Attachment)


def allowed(db: Session, ctx, obj) -> bool:
    sc = scope_of(db, ctx)
    if sc is None or not isinstance(obj, PROPERTY_OWNED):
        return True
    pid = property_of(db, obj)
    return pid is not None and pid in sc  # restricted members never see records with no property


def assert_allowed(db: Session, ctx, obj, label: str = "Record") -> None:
    if not allowed(db, ctx, obj):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label} not found")


def forbid_if_restricted(db: Session, ctx, what: str) -> None:
    """Org-level actions a property-restricted member must not perform (e.g. creating new properties)."""
    if is_restricted(db, ctx):
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Your access is limited to specific properties; you cannot {what}")


NONE = false()


def comm_clause(db: Session, ctx):
    sc = scope_of(db, ctx)
    if sc is None:
        return None
    from sqlalchemy import or_
    return or_(
        Communication.request_id.in_(select(MaintenanceRequest.id).where(
            MaintenanceRequest.unit_id.in_(select(Unit.id).where(Unit.property_id.in_(sc))))),
        (Communication.request_id.is_(None)) & Communication.tenant_id.in_(select(Tenant.id).where(
            Tenant.unit_id.in_(select(Unit.id).where(Unit.property_id.in_(sc))))))
