# Property-level access (added in P2)

Before P2, every role applied to the whole organization. Now an Owner or Administrator can restrict a member to specific
properties. This page says exactly what that does, what the automated tests prove, and what is not covered.

## How it works
- **Table `membership_properties`** (migration 0004). A member with **no rows** is unrestricted, exactly as before. A member with
  one or more rows can only see and change records that belong to those properties.
- **Where it is set:** Settings, Team, "Property access" for each member. Invitations can carry the properties too, so a person
  can arrive already restricted (`property_ids` on the invitation). Changes are audited (`member.property_access`).
- **Where it is enforced:** on the server, in one place per kind of access.
  - Single records: `get_owned`, `load_request`, `load_wo` and the approval and unit/tenant loaders call `assert_allowed`. A record
    outside the member's properties answers **404**, not 403, so its existence is not disclosed.
  - Lists, dashboards, reports, analytics, SLA alerts, recurring patterns, property health and the verification queue add a
    property filter to the database query.
  - Notifications that are created for a property (emergencies, approvals, SLA alerts, work ready to verify) skip members who
    cannot see that property.
- **Property-owned records:** properties, units, tenants, requests, work orders, approvals, attachments, messages (communications),
  SLA alerts. A record's property is found through its unit.
- The role still decides **what** a member can do. Property access only narrows **where**.

## Organization-wide things a restricted member cannot use
These are not tagged by property, so they are refused (403) rather than narrowed: the audit log, the full data export, the Copilot
(it reads organization-wide records), creating properties, inviting people, changing roles or property access, and changing
organization settings, SLA policy or AI switches. The member list shows names only. The dashboard's recent-activity feed is empty.

## What the tests prove
`tests/test_property_access.py` (13 tests) and `tests/test_route_inventory.py`, plus the property-scope tests inside the P2 test files:
- A member restricted to property A sees only A in properties, units, tenants, requests, work orders, approvals and messages lists,
  and an explicit filter for property B returns nothing.
- Reads of B's records by id (property, unit, tenant, request, work order, attachment download and list, intelligence, vendor matches,
  verification, SLA alerts, recurring review, property health) return 404.
- 17 write attempts against B's records (edit, archive, notes, priority, cancel, create work order, assign, status, approve spend,
  approve message, delete attachment, create request / tenant / unit inside B) are all refused, and B's records are unchanged.
- Dashboard, reports (requests, work orders, properties, vendors), analytics and the vendor detail page only count A.
- A restricted member is not notified about B, cannot read the audit log or export, cannot use the Copilot, and cannot change
  organization-wide settings.
- Another **organization's** member gets 404 for every id above, and cannot grant access to a property of a different organization.
- Access changes apply on the next request (nothing is cached in the sign-in token), and removing the restriction restores access.
- **Route inventory:** every API route is listed in `test_route_inventory.py` as public, user-only, property-scoped, blocked for
  restricted members, organization-wide by design, or platform-level. A new route fails that test until someone classifies it.
- The whole suite also passed on PostgreSQL 16.

## What is NOT proven or not covered
- **No external security review or penetration test.** "Verified" here means the automated tests above passed.
- Not every property-scoped route has its own dedicated isolation test. The ones listed above are tested directly; the others rely
  on the shared loaders (`get_owned`, `load_request`, `load_wo`) and the route inventory. Treat the inventory as a review checklist, not as proof.
- Organization-wide aggregates that carry no record text remain visible to a restricted member: the vendor directory and vendor
  match workload counts, and the AI Control Center usage counts.
- Notifications **already delivered** keep their title after a member's access is narrowed. They link to records the member can no longer open.
- Tenants with no unit are invisible to restricted members, and restricted members cannot create a tenant without a unit.
- Files are stored on local disk under random keys and are only served through an authorized endpoint. They are not encrypted at rest.
- Free-text fields can contain anything a person types, for example another property's name in a note. Propvera does not scan text.
- The Copilot is simply unavailable to restricted members; a property-scoped Copilot is not built.
- Property access is not a substitute for deployment security (HTTPS, backups, secrets handling). See `DEPLOYMENT.md`.
