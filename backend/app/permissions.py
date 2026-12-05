"""Role-based access control. One table, used by the API and exposed to the UI so both always agree."""
from __future__ import annotations

ROLES = ["owner", "admin", "property_manager", "maintenance_coordinator", "staff"]
ROLE_LABELS = {
    "owner": "Organization Owner",
    "admin": "Administrator",
    "property_manager": "Property Manager",
    "maintenance_coordinator": "Maintenance Coordinator",
    "staff": "Staff (read-only)",
}
ROLE_DESCRIPTIONS = {
    "owner": "Full control, including roles and organization settings. Cannot be removed by others.",
    "admin": "Manages users, settings, audit log and data export, plus all operational work.",
    "property_manager": "Manages properties, tenants, vendors and requests; approves spend and verifies completed work.",
    "maintenance_coordinator": "Runs day-to-day maintenance: logs and reviews requests, creates work orders, assigns vendors below the approval limit.",
    "staff": "Read-only access. Tenant contact details are hidden.",
}

_ALL = ["owner", "admin", "property_manager", "maintenance_coordinator", "staff"]
_OPS = ["owner", "admin", "property_manager", "maintenance_coordinator"]
_MGMT = ["owner", "admin", "property_manager"]
_ADMIN = ["owner", "admin"]

# capability -> roles that hold it
CAPABILITIES: dict[str, list[str]] = {
    "org.manage": _ADMIN,
    "users.manage": _ADMIN,
    "audit.view": _ADMIN,
    "data.export": _ADMIN,
    "property.write": _MGMT,
    "unit.write": _MGMT,
    "tenant.write": _MGMT,
    "tenant.pii": _OPS,
    "vendor.write": _OPS,
    "request.write": _OPS,       # log / edit requests, notes, due dates
    "request.review": _OPS,      # run AI, approve / cancel requests, set priority
    "request.close": _MGMT,
    "workorder.manage": _OPS,    # create, assign below threshold, update status, record evidence
    "workorder.verify": _MGMT,
    "spend.approve": _MGMT,
    "comms.draft": _OPS,
    "comms.send": _MGMT,
    "attachment.write": _OPS,
    "attachment.delete": _MGMT,
    "reports.view": _ALL,
    "reports.export": _OPS,
    "records.view": _ALL,
    "copilot.use": _OPS,         # Property Manager Copilot (organization-scoped, no tenant contact details)
    "knowledge.manage": _MGMT,   # upload and delete knowledge documents
}


def can(role: str | None, capability: str) -> bool:
    return role in CAPABILITIES.get(capability, [])


def capabilities_for(role: str) -> list[str]:
    return sorted(c for c, roles in CAPABILITIES.items() if role in roles)


def role_rank(role: str) -> int:
    return len(ROLES) - ROLES.index(role)  # owner highest
