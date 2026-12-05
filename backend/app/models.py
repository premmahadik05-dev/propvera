"""Database tables. Every organization-owned table carries org_id and every query is scoped by it."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        TypeDecorator, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

# ---- controlled vocabularies (also enforced with CHECK constraints) ----
ROLE_VALUES = ("owner", "admin", "property_manager", "maintenance_coordinator", "staff")
PROPERTY_TYPES = ("apartment_building", "single_family", "townhome", "duplex", "condo", "mixed_use", "other")
PROPERTY_STATUSES = ("active", "inactive", "archived")
UNIT_TYPES = ("studio", "apartment", "house", "townhome", "room", "other")
OCCUPANCY = ("occupied", "vacant", "unavailable")
TENANCY = ("pending", "active", "former")
REQUEST_STATUSES = ("new", "under_review", "approved", "assigned", "scheduled", "in_progress", "waiting_for_parts",
                    "waiting_for_approval", "completed", "verified", "closed", "cancelled")
REQUEST_TERMINAL = ("completed", "verified", "closed", "cancelled")  # no longer "open" for overdue purposes
REQUEST_OPEN = tuple(s for s in REQUEST_STATUSES if s not in ("closed", "cancelled", "verified", "completed"))
PRIORITIES = ("emergency", "high", "normal", "low")
CATEGORIES = ("plumbing", "electrical", "hvac", "appliance", "structural", "roofing", "pest_control",
              "locks_security", "flooring", "painting", "landscaping", "general", "other")
TRADES = ("plumber", "electrician", "hvac_technician", "appliance_repair", "general_contractor", "roofer",
          "pest_control", "locksmith", "flooring", "painter", "landscaper", "handyman")
WO_STATUSES = ("open", "pending_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts", "completed",
               "verified", "cancelled")
WO_ACTIVE = ("open", "pending_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts", "completed")
VERIFICATION_POLICY_DEFAULT = {"require_photo": False, "require_report": False, "require_cost": False,
                               "require_independent_verifier": False}
SLA_POLICY_DEFAULT = {
    "review_hours": 24,                                                       # new request -> a person reviews it
    "assign_hours": {"emergency": 1, "high": 8, "normal": 24, "low": 72},     # approved -> vendor assigned
    "start_hours": {"emergency": 2, "high": 24, "normal": 72, "low": 168},    # assigned -> work started
    "stalled_hours": {"emergency": 4, "high": 24, "normal": 72, "low": 168},  # no activity at all on an open request
    "verify_hours": 48,                                                       # completed -> a person verifies
    "warn_percent": 75,                                                       # "approaching deadline" at this share of the window
}
LEAD_STATUSES = ("new", "contacted", "qualified", "closed")
COMM_STATUSES = ("draft", "approved", "sent", "failed", "copied")
ATTACH_ENTITIES = ("property", "unit", "request", "work_order")
ATTACH_KINDS = ("photo", "document", "completion_evidence")


def _in(col: str, values: tuple, name: str) -> CheckConstraint:
    return CheckConstraint(f"{col} IN ({', '.join(repr(v) for v in values)})", name=name)


class UTCDateTime(TypeDecorator):
    """Stores UTC; always returns timezone-aware datetimes (SQLite drops tzinfo)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ============================== tenancy / auth ==============================
class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    settings: Mapped["OrganizationSettings"] = relationship(back_populates="org", uselist=False)


class OrganizationSettings(Base):
    __tablename__ = "organization_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), unique=True)
    approval_threshold_cents: Mapped[int] = mapped_column(Integer, default=50000)  # vendor spend needing approval
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    timezone: Mapped[str] = mapped_column(String(60), default="America/New_York")
    country: Mapped[str] = mapped_column(String(2), default="US")
    date_format: Mapped[str] = mapped_column(String(12), default="MDY")  # MDY | DMY | YMD
    # hours from approval to due date, by priority
    due_hours: Mapped[dict] = mapped_column(JSON, default=lambda: {"emergency": 4, "high": 48, "normal": 168, "low": 336})
    # Per-organization switches for AI features (all on by default; AI still needs a configured provider to run).
    ai_features: Mapped[dict] = mapped_column(JSON, default=lambda: {"classification": True, "drafts": True, "history_summary": True, "copilot_ai_routing": True})
    # Evidence requirements enforced when a person verifies completed work. All off by default (checks are still shown).
    verification_policy: Mapped[dict] = mapped_column(JSON, default=lambda: dict(VERIFICATION_POLICY_DEFAULT))
    sla_policy: Mapped[dict] = mapped_column(JSON, default=lambda: dict(SLA_POLICY_DEFAULT))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    org: Mapped[Organization] = relationship(back_populates="settings")
    __table_args__ = (CheckConstraint("approval_threshold_cents >= 0", name="threshold_nonneg"),)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(40), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # bump to revoke every session
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    memberships: Mapped[list["Membership"]] = relationship(back_populates="user")


class Membership(Base):
    """A user's role in one organization. A user can belong to several organizations."""
    __tablename__ = "memberships"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    role: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | suspended
    notification_prefs: Mapped[dict] = mapped_column(JSON, default=lambda: {"in_app": True, "overdue": True,
                                                                              "approvals": True, "assignments": True})
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    user: Mapped[User] = relationship(back_populates="memberships")
    org: Mapped[Organization] = relationship()
    __table_args__ = (UniqueConstraint("user_id", "org_id"), _in("role", ROLE_VALUES, "role_valid"),
                      _in("status", ("active", "suspended"), "status_valid"))


class MembershipProperty(Base):
    """Restricts a member to specific properties. A member with NO rows here is unrestricted (org-wide)."""
    __tablename__ = "membership_properties"
    id: Mapped[int] = mapped_column(primary_key=True)
    membership_id: Mapped[int] = mapped_column(ForeignKey("memberships.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("membership_id", "property_id"),)


class Invitation(Base):
    __tablename__ = "invitations"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
    role: Mapped[str] = mapped_column(String(30))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    property_ids: Mapped[list] = mapped_column(JSON, default=list)  # [] = org-wide; otherwise restrict to these properties
    invited_by: Mapped[User] = relationship()
    __table_args__ = (_in("role", ROLE_VALUES, "role_valid"),)


# ============================== property graph ==============================
class Property(Base):
    __tablename__ = "properties"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str] = mapped_column(String(200))
    property_type: Mapped[str] = mapped_column(String(30), default="apartment_building")
    status: Mapped[str] = mapped_column(String(12), default="active")
    address_line1: Mapped[str] = mapped_column(String(300))
    city: Mapped[str] = mapped_column(String(120))
    region: Mapped[str] = mapped_column(String(60), default="")  # state / emirate / county
    postal_code: Mapped[str] = mapped_column(String(20), default="")
    country: Mapped[str] = mapped_column(String(2), default="US")
    notes: Mapped[str] = mapped_column(Text, default="")
    archived_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    units: Mapped[list["Unit"]] = relationship(back_populates="property")
    __table_args__ = (Index("ix_properties_org_status", "org_id", "status"),
                      _in("property_type", PROPERTY_TYPES, "type_valid"),
                      _in("status", PROPERTY_STATUSES, "status_valid"))


class Unit(Base):
    __tablename__ = "units"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"), index=True)
    unit_number: Mapped[str] = mapped_column(String(40))
    unit_type: Mapped[str] = mapped_column(String(20), default="apartment")
    occupancy_status: Mapped[str] = mapped_column(String(12), default="vacant")
    bedrooms: Mapped[float] = mapped_column(Float, default=1)
    bathrooms: Mapped[float] = mapped_column(Float, default=1)
    notes: Mapped[str] = mapped_column(Text, default="")
    archived_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    property: Mapped[Property] = relationship(back_populates="units")
    tenants: Mapped[list["Tenant"]] = relationship(back_populates="unit")
    __table_args__ = (UniqueConstraint("property_id", "unit_number"), _in("unit_type", UNIT_TYPES, "type_valid"),
                      _in("occupancy_status", OCCUPANCY, "occupancy_valid"))


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    unit_id: Mapped[Optional[int]] = mapped_column(ForeignKey("units.id"), index=True, nullable=True)
    full_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(12), default="active")  # tenancy status
    move_in_date: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    move_out_date: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    unit: Mapped[Optional[Unit]] = relationship(back_populates="tenants")
    __table_args__ = (_in("status", TENANCY, "status_valid"),)


class Vendor(Base):
    __tablename__ = "vendors"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(254), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    service_areas: Mapped[str] = mapped_column(Text, default="")
    availability_notes: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    archived_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    trades: Mapped[list["VendorTrade"]] = relationship(cascade="all, delete-orphan")


class VendorTrade(Base):
    __tablename__ = "vendor_trades"
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    trade: Mapped[str] = mapped_column(String(30))
    __table_args__ = (UniqueConstraint("vendor_id", "trade"), _in("trade", TRADES, "trade_valid"))


# ============================== maintenance ==============================
class MaintenanceRequest(Base):
    __tablename__ = "maintenance_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id"), index=True)
    tenant_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tenants.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="phone")  # phone|email|portal|staff
    entry_permission: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(24), default="new")
    category: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)  # set by a person
    priority: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)  # set by a person
    due_date: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    assigned_staff_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolution_notes: Mapped[str] = mapped_column(Text, default="")
    cancel_reason: Mapped[str] = mapped_column(Text, default="")

    ai_status: Mapped[str] = mapped_column(String(12), default="not_run")  # not_run|succeeded|failed
    ai_provider: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # anthropic|stub
    ai_model: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    ai_result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    ai_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_ran_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    ai_overridden: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)

    reviewed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)

    unit: Mapped[Unit] = relationship()
    tenant: Mapped[Optional[Tenant]] = relationship()
    assigned_staff: Mapped[Optional[User]] = relationship(foreign_keys=[assigned_staff_id])
    work_orders: Mapped[list["WorkOrder"]] = relationship(back_populates="request", order_by="WorkOrder.id")
    __table_args__ = (
        Index("ix_requests_org_status", "org_id", "status"),
        Index("ix_requests_org_created", "org_id", "created_at"),
        Index("ix_requests_org_due", "org_id", "due_date"),
        _in("status", REQUEST_STATUSES, "status_valid"),
        CheckConstraint("priority IS NULL OR priority IN ('emergency','high','normal','low')", name="priority_valid"),
    )


class RequestEvent(Base):
    """Request timeline: status changes, internal notes, AI runs, assignments, verification, communications."""
    __tablename__ = "request_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    request_id: Mapped[int] = mapped_column(ForeignKey("maintenance_requests.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # created|status|note|ai|review|assignment|priority|attachment|communication|verification
    from_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    to_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    body: Mapped[str] = mapped_column(Text, default="")
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    actor: Mapped[Optional[User]] = relationship()
    __table_args__ = (Index("ix_request_events_org_request", "org_id", "request_id"),)


class WorkOrder(Base):
    __tablename__ = "work_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    request_id: Mapped[int] = mapped_column(ForeignKey("maintenance_requests.id"), index=True)
    vendor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vendors.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(24), default="open")
    instructions: Mapped[str] = mapped_column(Text, default="")
    work_description: Mapped[str] = mapped_column(Text, default="")  # what was actually done / progress
    estimated_cost_cents: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    actual_cost_cents: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    scheduled_for: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    completion_notes: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    verified_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    verification_note: Mapped[str] = mapped_column(Text, default="")
    # --- evidence-based completion (P2.1)
    completion_report: Mapped[dict] = mapped_column(JSON, default=dict)  # structured report, see services/verification.py
    completed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    info_requested_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    info_request_note: Mapped[str] = mapped_column(Text, default="")
    reopen_count: Mapped[int] = mapped_column(Integer, default=0)
    verification_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)  # evidence checks as the verifier saw them

    request: Mapped[MaintenanceRequest] = relationship(back_populates="work_orders")
    vendor: Mapped[Optional[Vendor]] = relationship()
    verified_by: Mapped[Optional[User]] = relationship(foreign_keys=[verified_by_id])
    events: Mapped[list["WorkOrderEvent"]] = relationship(order_by="WorkOrderEvent.id")
    __table_args__ = (Index("ix_work_orders_org_status", "org_id", "status"), _in("status", WO_STATUSES, "status_valid"),
                      CheckConstraint("estimated_cost_cents IS NULL OR estimated_cost_cents >= 0", name="est_nonneg"),
                      CheckConstraint("actual_cost_cents IS NULL OR actual_cost_cents >= 0", name="actual_nonneg"))


class WorkOrderEvent(Base):
    __tablename__ = "work_order_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    work_order_id: Mapped[int] = mapped_column(ForeignKey("work_orders.id"), index=True)
    from_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(Text, default="")
    # status | report_submitted | info_requested | info_provided | verified | verification_rejected | reopened
    kind: Mapped[str] = mapped_column(String(24), default="status")
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    actor: Mapped[User] = relationship()
    __table_args__ = (Index("ix_wo_events_org", "org_id"),)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    kind: Mapped[str] = mapped_column(String(40))  # vendor_assignment
    work_order_id: Mapped[int] = mapped_column(ForeignKey("work_orders.id"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    reason: Mapped[str] = mapped_column(Text, default="")
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    decided_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    requested_by: Mapped[User] = relationship(foreign_keys=[requested_by_id])
    decided_by: Mapped[Optional[User]] = relationship(foreign_keys=[decided_by_id])
    work_order: Mapped[WorkOrder] = relationship()
    __table_args__ = (Index("ix_approvals_org_status", "org_id", "status"),
                      _in("status", ("pending", "approved", "rejected"), "status_valid"))


# ============================== supporting records ==============================
class Attachment(Base):
    __tablename__ = "attachments"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    entity_type: Mapped[str] = mapped_column(String(16))
    entity_id: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(24), default="photo")
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(120), unique=True)
    content_type: Mapped[str] = mapped_column(String(80))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    uploaded_by: Mapped[User] = relationship()
    __table_args__ = (Index("ix_attachments_entity", "org_id", "entity_type", "entity_id"),
                      _in("entity_type", ATTACH_ENTITIES, "entity_valid"), _in("kind", ATTACH_KINDS, "kind_valid"))


class Communication(Base):
    __tablename__ = "communications"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    request_id: Mapped[Optional[int]] = mapped_column(ForeignKey("maintenance_requests.id"), nullable=True, index=True)
    work_order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("work_orders.id"), nullable=True)
    tenant_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tenants.id"), nullable=True, index=True)
    vendor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vendors.id"), nullable=True, index=True)
    recipient_type: Mapped[str] = mapped_column(String(12))  # tenant | vendor
    to_email: Mapped[str] = mapped_column(String(254), default="")
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="draft")
    source: Mapped[str] = mapped_column(String(12), default="template")  # template | ai | manual
    delivery_method: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)  # smtp | manual
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approved_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    created_by: Mapped[User] = relationship(foreign_keys=[created_by_id])
    approved_by: Mapped[Optional[User]] = relationship(foreign_keys=[approved_by_id])
    __table_args__ = (Index("ix_comms_org_status", "org_id", "status"), _in("status", COMM_STATUSES, "status_valid"),
                      _in("recipient_type", ("tenant", "vendor"), "recipient_valid"))


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # approval|assignment|overdue|emergency|info
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(200), default="")
    dedupe_key: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key"), Index("ix_notifications_user_read", "user_id", "read_at"))


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    actor: Mapped[Optional[User]] = relationship()
    __table_args__ = (Index("ix_activity_org_created", "org_id", "created_at"),)


class Lead(Base):
    """A demo request from the public website. Platform-level (no org_id): it belongs to the operator of this install.

    Only the fields the visitor typed are stored. No IP address, user agent or tracking data is kept.
    """
    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), index=True)  # stored lower-cased
    company: Mapped[str] = mapped_column(String(160))
    job_title: Mapped[str] = mapped_column(String(120), default="")
    property_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    message: Mapped[str] = mapped_column(Text)
    message_hash: Mapped[str] = mapped_column(String(64))  # sha256 of the normalised message, to block exact repeats
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)
    internal_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (_in("status", LEAD_STATUSES, "ck_leads_status"), Index("ix_leads_email_created", "email", "created_at"))


class AILiveCheck(Base):
    """A real call to the configured AI provider, made on purpose from the AI Control Center. Only an ok=True row from a
    non-stub provider counts as "live AI tested". Stores no prompt text and never any key."""
    __tablename__ = "ai_live_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    ok: Mapped[bool] = mapped_column(Boolean)
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(80), default="")
    error_code: Mapped[str] = mapped_column(String(40), default="")
    detail: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class SLAAlert(Base):
    """A detected delay, with the measurements that triggered it. Opened and resolved by the scan (services/sla.py)."""
    __tablename__ = "sla_alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"), index=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("maintenance_requests.id"), index=True)
    work_order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("work_orders.id"), nullable=True)
    vendor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vendors.id"), nullable=True)
    # due_soon | overdue | stalled | unreviewed | unassigned | vendor_not_started | awaiting_verification
    kind: Mapped[str] = mapped_column(String(24))
    severity: Mapped[str] = mapped_column(String(10))  # notice | warning | critical
    peak_severity: Mapped[str] = mapped_column(String(10))
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    acknowledged_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    ack_note: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    recommendation: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (Index("ix_sla_alerts_org_open", "org_id", "resolved_at"),
                      Index("ix_sla_alerts_lookup", "org_id", "kind", "request_id"),
                      _in("severity", ("notice", "warning", "critical"), "severity_valid"))


class RecurringReview(Base):
    """A person's decision about a detected recurring pattern. A pattern reappears if it grows after the review."""
    __tablename__ = "recurring_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    pattern_key: Mapped[str] = mapped_column(String(80))
    property_id: Mapped[Optional[int]] = mapped_column(ForeignKey("properties.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(16))  # reviewed | dismissed | action_planned
    note: Mapped[str] = mapped_column(Text, default="")
    count_at_review: Mapped[int] = mapped_column(Integer)
    reviewed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("org_id", "pattern_key"),
                      _in("status", ("reviewed", "dismissed", "action_planned"), "status_valid"))


class KnowledgeDocument(Base):
    """A document the organization uploaded for the knowledge assistant. Only its extracted text is kept (as chunks)."""
    __tablename__ = "knowledge_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    property_id: Mapped[Optional[int]] = mapped_column(ForeignKey("properties.id"), nullable=True)  # None = whole organization
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(8))
    size_bytes: Mapped[int] = mapped_column(Integer)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # PDFs only
    extraction_note: Mapped[str] = mapped_column(Text, default="")  # e.g. pages with no extractable text
    resident_visible: Mapped[bool] = mapped_column(Boolean, default=False)  # may be quoted to residents of the property
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(cascade="all, delete-orphan", order_by="KnowledgeChunk.ordinal")
    uploaded_by: Mapped[User] = relationship()


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # PDF page number, 1-based
    embedding: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    embedding_model: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)


# ============================== residents (separate sign-in realm; see routers/resident.py) ==============================
class ResidentInvite(Base):
    """Staff invite a registered tenant to the resident portal. The tenant record decides the unit, so a resident can never choose one."""
    __tablename__ = "resident_invites"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ResidentAccount(Base):
    """A resident's login. One account is bound to exactly one tenant record (and through it one unit)."""
    __tablename__ = "resident_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), unique=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    tenant: Mapped[Tenant] = relationship()


class ResidentReport(Base):
    """An issue a resident submitted. Staff review it; accepting creates a normal maintenance request. Nothing reaches vendors without staff."""
    __tablename__ = "resident_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    resident_id: Mapped[int] = mapped_column(ForeignKey("resident_accounts.id"), index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id"), index=True)  # copied from the tenant record at submission
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    entry_permission: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(12), default="submitted")  # submitted | accepted | declined
    request_id: Mapped[Optional[int]] = mapped_column(ForeignKey("maintenance_requests.id"), nullable=True)
    reply_to_resident: Mapped[str] = mapped_column(Text, default="")  # the only staff text a resident ever sees
    decided_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    __table_args__ = (_in("status", ("submitted", "accepted", "declined"), "status_valid"),)
