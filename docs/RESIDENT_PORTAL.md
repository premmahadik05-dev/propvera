# Resident portal and assistant

Residents have their own sign-in, separate from staff. They can ask questions answered from documents their property manager chose to share,
send reports, and see the status of their own reports. **No AI model is involved.**

## Identity and mapping
- Staff invite a **tenant record** (Tenants, open a tenant, "Resident portal"). The tenant must be active, registered to a unit and have an email.
  Propvera shows a one-time link (valid 7 days); it does **not** email it. The resident sets a password (same strength rules as staff).
- A resident account is bound to exactly one tenant record, and through it to one unit and property. The resident never chooses a unit or property.
- A separate realm: resident sessions are signed with a different key and carry a type claim, use their own cookie, and are rejected by every staff endpoint; staff sessions are rejected by resident endpoints (tested both ways).
- Access ends when staff remove portal access, or the tenant is archived, moves out, or the unit or property is archived (a live session then gets 403/401).
- Sign-in failures are rate limited and do not reveal whether an email exists. Invitation links are redacted from the server's access log.

## What a resident can see and do
- **See:** their own name, unit, property and address; their own reports; a simplified status (Received, Being reviewed, Scheduled, Work in progress, Completed, Closed); the one message staff write for them; and passages from documents marked "Residents may see answers from this document" for their property or the whole organization.
- **Never:** other residents, other units, vendors, costs, internal notes, work orders, staff lists, unshared documents.
- **Do:** submit a report (max 10 per day), ask the assistant. The assistant never submits anything: when it finds no answer it offers a draft the resident must press Submit on.
- **Safety:** wording like gas, fire, flooding shows a notice telling the resident to call their local emergency number. Propvera does not monitor reports around the clock and says so.

## Human approval
A report is only a message. Staff see it in **Resident reports** (property-scoped like everything else), with a safety-wording flag from keyword rules, and either accept it
(creating a normal request in status "new", which still goes through review, assignment and verification) or decline it with a message. Nothing reaches a vendor automatically.

## Tests
`tests/test_resident.py` (15): invitation, login, realm separation both ways, isolation between residents and between organizations, field whitelist, staff property scope, revocation, archived tenant, document visibility (own property vs other property vs internal), safety notice, audit without question text, CSRF header, token redaction in logs. Browser: `e2e/p5.e2e.cjs` (mobile viewport).

## Limits
Not verified by anyone outside this project. No password reset or email verification flow (staff re-invite). No multi-factor authentication. Residents cannot attach photos or see appointments. A tenant shared by two people has one account. The invitation link must be delivered by staff.
