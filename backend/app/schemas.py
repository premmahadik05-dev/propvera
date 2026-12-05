"""Request bodies (validated input) and serializers (output)."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from . import models as m
from .models import (CATEGORIES, OCCUPANCY, PRIORITIES, PROPERTY_STATUSES, PROPERTY_TYPES, TENANCY, TRADES, UNIT_TYPES)
from .permissions import ROLE_LABELS, ROLES

Str200 = Field(min_length=1, max_length=200)
MASK = "hidden"


class Clean(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


def _empty_to_none(v):
    return None if v in ("", None) else v


# ---------------------------------------------------------------- auth / org
class LoginIn(Clean):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class SignupIn(Clean):
    org_name: str = Str200
    name: str = Str200
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class PasswordChangeIn(Clean):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class ProfileIn(Clean):
    name: str = Str200
    phone: str = Field(default="", max_length=40)


class NewOrgIn(Clean):
    name: str = Str200


class SwitchOrgIn(BaseModel):
    org_id: int


class InviteIn(Clean):
    email: EmailStr
    role: Literal["admin", "property_manager", "maintenance_coordinator", "staff"]
    property_ids: list[int] = Field(default_factory=list, max_length=200)


class MemberPropertiesIn(Clean):
    property_ids: list[int] = Field(default_factory=list, max_length=200)


class AcceptInviteIn(Clean):
    name: str = Field(default="", max_length=200)
    password: str = Field(min_length=1, max_length=200)


class MemberUpdateIn(Clean):
    role: Optional[Literal["owner", "admin", "property_manager", "maintenance_coordinator", "staff"]] = None
    status: Optional[Literal["active", "suspended"]] = None


class OrgSettingsIn(Clean):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    approval_threshold_cents: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)
    currency: Optional[str] = Field(default=None, pattern=r"^[A-Z]{3}$")
    timezone: Optional[str] = Field(default=None, min_length=3, max_length=60)
    country: Optional[str] = Field(default=None, pattern=r"^[A-Z]{2}$")
    date_format: Optional[Literal["MDY", "DMY", "YMD"]] = None
    due_hours: Optional[dict[str, int]] = None
    verification_policy: Optional[dict[str, bool]] = None

    @field_validator("verification_policy")
    @classmethod
    def _policy(cls, v):
        if v is None:
            return v
        bad = set(v) - {"require_photo", "require_report", "require_cost", "require_independent_verifier"}
        if bad:
            raise ValueError(f"unknown policy keys: {', '.join(sorted(bad))}")
        return v

    @field_validator("due_hours")
    @classmethod
    def _hours(cls, v):
        if v is None:
            return v
        for k, h in v.items():
            if k not in PRIORITIES or not (1 <= h <= 24 * 365):
                raise ValueError("due_hours needs priorities emergency/high/normal/low with 1 to 8760 hours")
        return v

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v is None:
            return v
        from zoneinfo import ZoneInfo
        try:
            ZoneInfo(v)
        except Exception:
            raise ValueError("unknown time zone (use e.g. America/New_York or Asia/Dubai)")
        return v


class PrefsIn(BaseModel):
    in_app: bool = True
    overdue: bool = True
    approvals: bool = True
    assignments: bool = True


# ---------------------------------------------------------------- directory
class PropertyIn(Clean):
    name: str = Str200
    property_type: str = "apartment_building"
    status: str = "active"
    address_line1: str = Field(min_length=1, max_length=300)
    city: str = Field(min_length=1, max_length=120)
    region: str = Field(default="", max_length=60)
    postal_code: str = Field(default="", max_length=20)
    country: str = Field(default="US", pattern=r"^[A-Za-z]{2}$")
    notes: str = Field(default="", max_length=5000)

    @field_validator("property_type")
    @classmethod
    def _t(cls, v):
        if v not in PROPERTY_TYPES:
            raise ValueError(f"property_type must be one of {', '.join(PROPERTY_TYPES)}")
        return v

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in ("active", "inactive"):
            raise ValueError("status must be active or inactive (use Archive to archive)")
        return v

    @field_validator("country")
    @classmethod
    def _c(cls, v):
        return v.upper()

    @model_validator(mode="after")
    def _us(self):
        if self.country == "US":
            if not re.fullmatch(r"[A-Za-z]{2}", self.region or ""):
                raise ValueError("region: use the 2-letter US state code, e.g. OH")
            self.region = self.region.upper()
            if not re.fullmatch(r"\d{5}(-\d{4})?", self.postal_code or ""):
                raise ValueError("postal_code: enter a 5-digit ZIP code")
        return self


class UnitIn(Clean):
    property_id: int
    unit_number: str = Field(min_length=1, max_length=40)
    unit_type: str = "apartment"
    occupancy_status: Optional[str] = None
    bedrooms: float = Field(default=1, ge=0, le=20)
    bathrooms: float = Field(default=1, ge=0, le=20)
    notes: str = Field(default="", max_length=5000)

    @field_validator("unit_type")
    @classmethod
    def _t(cls, v):
        if v not in UNIT_TYPES:
            raise ValueError(f"unit_type must be one of {', '.join(UNIT_TYPES)}")
        return v

    @field_validator("occupancy_status")
    @classmethod
    def _o(cls, v):
        if v is not None and v not in ("vacant", "unavailable"):
            raise ValueError("occupancy_status can be vacant or unavailable; it becomes occupied automatically when a tenant is registered")
        return v


class TenantIn(Clean):
    full_name: str = Str200
    email: Optional[EmailStr] = None
    phone: str = Field(default="", max_length=40)
    unit_id: Optional[int] = None
    status: str = "active"
    move_in_date: Optional[datetime] = None
    move_out_date: Optional[datetime] = None

    _e = field_validator("email", "move_in_date", "move_out_date", mode="before")(_empty_to_none)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in TENANCY:
            raise ValueError(f"status must be one of {', '.join(TENANCY)}")
        return v


class VendorIn(Clean):
    name: str = Str200
    trades: list[str] = Field(min_length=1)
    contact_name: str = Field(default="", max_length=200)
    email: Optional[EmailStr] = None
    phone: str = Field(default="", max_length=40)
    service_areas: str = Field(default="", max_length=2000)
    availability_notes: str = Field(default="", max_length=2000)
    is_active: bool = True
    notes: str = Field(default="", max_length=5000)

    _e = field_validator("email", mode="before")(_empty_to_none)

    @field_validator("trades")
    @classmethod
    def _tr(cls, v):
        bad = [t for t in v if t not in TRADES]
        if bad:
            raise ValueError(f"unknown trade: {', '.join(bad)}")
        return sorted(set(v))


# ---------------------------------------------------------------- maintenance
class RequestIn(Clean):
    unit_id: int
    tenant_id: Optional[int] = None
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=5000)
    source: Literal["phone", "email", "portal", "staff"] = "phone"
    entry_permission: bool = False
    due_date: Optional[datetime] = None

    _d = field_validator("due_date", mode="before")(_empty_to_none)


class RequestUpdateIn(Clean):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, min_length=5, max_length=5000)
    entry_permission: Optional[bool] = None
    tenant_id: Optional[int] = None
    due_date: Optional[datetime] = None
    assigned_staff_id: Optional[int] = None


class ReviewIn(Clean):
    decision: Literal["approve"] = "approve"
    category: Optional[str] = None
    priority: Optional[str] = None
    note: str = Field(default="", max_length=2000)

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if v is not None and v not in CATEGORIES:
            raise ValueError("unknown category")
        return v

    @field_validator("priority")
    @classmethod
    def _pri(cls, v):
        if v is not None and v not in PRIORITIES:
            raise ValueError("unknown priority")
        return v


class CancelIn(Clean):
    reason: str = Field(min_length=3, max_length=2000)


class NoteIn(Clean):
    body: str = Field(min_length=1, max_length=5000)


class PriorityIn(Clean):
    priority: Literal["emergency", "high", "normal", "low"]
    note: str = Field(default="", max_length=2000)


class CloseIn(Clean):
    resolution_notes: str = Field(default="", max_length=5000)


class WorkOrderIn(Clean):
    instructions: str = Field(default="", max_length=5000)
    estimated_cost_cents: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)


class AssignIn(Clean):
    vendor_id: int
    estimated_cost_cents: int = Field(ge=0, le=1_000_000_000)
    scheduled_for: Optional[datetime] = None
    note: str = Field(default="", max_length=2000)

    _d = field_validator("scheduled_for", mode="before")(_empty_to_none)


class StatusIn(Clean):
    status: Literal["scheduled", "in_progress", "waiting_for_parts", "completed", "cancelled"]
    note: str = Field(default="", max_length=2000)
    scheduled_for: Optional[datetime] = None
    actual_cost_cents: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)
    completion_notes: str = Field(default="", max_length=5000)
    work_description: str = Field(default="", max_length=5000)


class VerifyIn(Clean):
    decision: Literal["approve", "reject", "request_info"]
    note: str = Field(default="", max_length=2000)
    override_reason: str = Field(default="", max_length=2000)  # approve despite missing REQUIRED evidence


class DecisionIn(Clean):
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=2000)


# ---------------------------------------------------------------- communications
class DraftIn(Clean):
    request_id: int
    recipient_type: Literal["tenant", "vendor"]
    use_ai: bool = False
    work_order_id: Optional[int] = None


class CommUpdateIn(Clean):
    subject: Optional[str] = Field(default=None, min_length=1, max_length=300)
    body: Optional[str] = Field(default=None, min_length=1, max_length=10000)
    to_email: Optional[EmailStr] = None


# ---------------------------------------------------------------- serializers
def _pii(value: str, allowed: bool) -> str:
    return value if allowed or not value else MASK


def user_out(u: m.User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "phone": u.phone, "created_at": u.created_at,
            "last_login_at": u.last_login_at}


def member_out(mem: m.Membership, property_ids: list[int] | None = None) -> dict:
    return {"id": mem.id, "user_id": mem.user_id, "name": mem.user.name, "email": mem.user.email, "role": mem.role,
            "role_label": ROLE_LABELS[mem.role], "status": mem.status, "created_at": mem.created_at,
            "last_login_at": mem.user.last_login_at, "property_ids": property_ids or []}


def settings_out(o: m.Organization, s: m.OrganizationSettings) -> dict:
    return {"id": o.id, "name": o.name, "approval_threshold_cents": s.approval_threshold_cents, "currency": s.currency,
            "timezone": s.timezone, "country": s.country, "date_format": s.date_format, "due_hours": s.due_hours,
            "verification_policy": {**m.VERIFICATION_POLICY_DEFAULT, **(s.verification_policy or {})}}


def attachment_out(a: m.Attachment) -> dict:
    return {"id": a.id, "entity_type": a.entity_type, "entity_id": a.entity_id, "kind": a.kind,
            "filename": a.original_filename, "content_type": a.content_type, "size_bytes": a.size_bytes,
            "uploaded_by_name": a.uploaded_by.name, "created_at": a.created_at,
            "is_image": a.content_type.startswith("image/")}


def property_out(p: m.Property, unit_count: int | None = None, open_requests: int | None = None) -> dict:
    return {"id": p.id, "name": p.name, "property_type": p.property_type, "status": p.status,
            "address_line1": p.address_line1, "city": p.city, "region": p.region, "postal_code": p.postal_code,
            "country": p.country, "notes": p.notes, "archived_at": p.archived_at, "created_at": p.created_at,
            "unit_count": unit_count, "open_requests": open_requests}


def unit_out(u: m.Unit) -> dict:
    active = [t for t in u.tenants if t.status == "active" and t.archived_at is None]
    return {"id": u.id, "property_id": u.property_id, "property_name": u.property.name, "unit_number": u.unit_number,
            "unit_type": u.unit_type, "occupancy_status": u.occupancy_status, "bedrooms": u.bedrooms,
            "bathrooms": u.bathrooms, "notes": u.notes, "archived_at": u.archived_at,
            "tenants": [{"id": t.id, "full_name": t.full_name} for t in active]}


def tenant_out(t: m.Tenant, pii: bool = True) -> dict:
    return {"id": t.id, "full_name": t.full_name, "email": _pii(t.email, pii), "phone": _pii(t.phone, pii),
            "status": t.status, "unit_id": t.unit_id, "move_in_date": t.move_in_date, "move_out_date": t.move_out_date,
            "unit_number": t.unit.unit_number if t.unit else None,
            "property_id": t.unit.property_id if t.unit else None,
            "property_name": t.unit.property.name if t.unit else None, "archived_at": t.archived_at,
            "created_at": t.created_at, "contact_hidden": not pii}


def vendor_out(v: m.Vendor) -> dict:
    return {"id": v.id, "name": v.name, "trades": sorted(t.trade for t in v.trades), "contact_name": v.contact_name,
            "email": v.email, "phone": v.phone, "service_areas": v.service_areas,
            "availability_notes": v.availability_notes, "is_active": v.is_active, "notes": v.notes,
            "archived_at": v.archived_at, "created_at": v.created_at}


def wo_brief(w: m.WorkOrder) -> dict:
    return {"id": w.id, "status": w.status, "vendor_name": w.vendor.name if w.vendor else None}


def _active_wo(r: m.MaintenanceRequest):
    for w in reversed(r.work_orders):
        if w.status != "cancelled":
            return w
    return None


def request_out(r: m.MaintenanceRequest, detail: bool = False, pii: bool = True) -> dict:
    from .services.workflow import is_overdue
    aw = _active_wo(r)
    ai = r.ai_result or {}
    out = {
        "id": r.id, "title": r.title, "status": r.status, "category": r.category, "priority": r.priority,
        "source": r.source, "entry_permission": r.entry_permission, "due_date": r.due_date,
        "is_overdue": is_overdue(r),
        "unit_id": r.unit_id, "unit_number": r.unit.unit_number, "property_id": r.unit.property_id,
        "property_name": r.unit.property.name,
        "tenant_id": r.tenant_id, "tenant_name": r.tenant.full_name if r.tenant else None,
        "assigned_staff_id": r.assigned_staff_id,
        "assigned_staff_name": r.assigned_staff.name if r.assigned_staff else None,
        "assigned_vendor_name": aw.vendor.name if aw and aw.vendor else None,
        "ai_status": r.ai_status, "ai_provider": r.ai_provider, "ai_summary": ai.get("summary"),
        "ai_category": ai.get("category"), "ai_priority": ai.get("suggested_priority"),
        "ai_flagged": bool(ai.get("flagged") or ai.get("safety_concern")),
        "created_at": r.created_at, "completed_at": r.completed_at, "verified_at": r.verified_at,
        "closed_at": r.closed_at,
        "work_orders": [wo_brief(w) for w in r.work_orders],
    }
    if detail:
        out.update({
            "description": r.description, "ai_model": r.ai_model, "ai_result": r.ai_result, "ai_error": r.ai_error,
            "ai_ran_at": r.ai_ran_at, "ai_overridden": r.ai_overridden, "reviewed_at": r.reviewed_at,
            "review_note": r.review_note, "resolution_notes": r.resolution_notes, "cancel_reason": r.cancel_reason,
            "tenant_phone": _pii(r.tenant.phone, pii) if r.tenant else None,
            "tenant_email": _pii(r.tenant.email, pii) if r.tenant else None,
        })
    return out


def timeline_out(e: m.RequestEvent) -> dict:
    return {"id": e.id, "kind": e.kind, "from_status": e.from_status, "to_status": e.to_status, "body": e.body,
            "actor_name": e.actor.name if e.actor else "System", "created_at": e.created_at}


def event_out(e: m.WorkOrderEvent) -> dict:
    return {"id": e.id, "from_status": e.from_status, "to_status": e.to_status, "note": e.note, "kind": e.kind,
            "actor_name": e.actor.name, "created_at": e.created_at}


def work_order_out(w: m.WorkOrder, detail: bool = False, pii: bool = True) -> dict:
    r = w.request
    out = {
        "id": w.id, "status": w.status, "request_id": r.id, "request_title": r.title, "priority": r.priority,
        "category": r.category, "property_name": r.unit.property.name, "unit_number": r.unit.unit_number,
        "vendor_id": w.vendor_id, "vendor_name": w.vendor.name if w.vendor else None,
        "estimated_cost_cents": w.estimated_cost_cents, "actual_cost_cents": w.actual_cost_cents,
        "scheduled_for": w.scheduled_for, "created_at": w.created_at, "completed_at": w.completed_at,
        "verified_at": w.verified_at, "due_date": r.due_date,
    }
    if detail:
        out.update({"completion_report": w.completion_report or {}, "info_requested_at": w.info_requested_at,
                    "info_request_note": w.info_request_note, "reopen_count": w.reopen_count,
                    "completed_by_id": w.completed_by_id,
                    "instructions": w.instructions, "work_description": w.work_description,
                    "completion_notes": w.completion_notes, "verification_note": w.verification_note,
                    "verified_by_name": w.verified_by.name if w.verified_by else None,
                    "vendor_phone": w.vendor.phone if w.vendor else None,
                    "vendor_email": w.vendor.email if w.vendor else None,
                    "tenant_name": r.tenant.full_name if r.tenant else None,
                    "entry_permission": r.entry_permission,
                    "events": [event_out(e) for e in w.events]})
    return out


def approval_out(a: m.Approval) -> dict:
    w = a.work_order
    return {"id": a.id, "kind": a.kind, "status": a.status, "reason": a.reason, "payload": a.payload,
            "work_order_id": w.id, "request_title": w.request.title,
            "property_name": w.request.unit.property.name, "unit_number": w.request.unit.unit_number,
            "requested_by_id": a.requested_by_id, "requested_by_name": a.requested_by.name,
            "decided_by_name": a.decided_by.name if a.decided_by else None,
            "decided_at": a.decided_at, "decision_note": a.decision_note, "created_at": a.created_at}


def comm_out(c: m.Communication, can_send: bool = False) -> dict:
    return {"id": c.id, "request_id": c.request_id, "work_order_id": c.work_order_id, "tenant_id": c.tenant_id,
            "vendor_id": c.vendor_id, "recipient_type": c.recipient_type, "to_email": c.to_email, "subject": c.subject,
            "body": c.body, "status": c.status, "source": c.source, "delivery_method": c.delivery_method,
            "error": c.error, "created_by_name": c.created_by.name,
            "approved_by_name": c.approved_by.name if c.approved_by else None, "approved_at": c.approved_at,
            "sent_at": c.sent_at, "created_at": c.created_at}


def notification_out(n: m.Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link, "read": n.read_at is not None,
            "created_at": n.created_at}


def activity_out(a: m.ActivityLog) -> dict:
    return {"id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
            "summary": a.summary, "actor_name": a.actor.name if a.actor else "System", "created_at": a.created_at,
            "ip_address": a.ip_address}


# ---------------------------------------------------------------- evidence-based completion
class CompletionReportIn(Clean):
    performed_by: str = Field(min_length=2, max_length=200)
    work_performed: str = Field(min_length=10, max_length=5000)
    parts_used: str = Field(default="", max_length=2000)
    labor_hours: Optional[float] = Field(default=None, ge=0, le=1000)
    issue_resolved: Literal["yes", "partially", "no"]
    follow_up_needed: bool = False
    follow_up_notes: str = Field(default="", max_length=2000)


class ProvideInfoIn(Clean):
    note: str = Field(min_length=5, max_length=2000)


class ReopenIn(Clean):
    reason: str = Field(min_length=10, max_length=2000)
