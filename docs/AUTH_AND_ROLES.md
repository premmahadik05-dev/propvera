# Authentication, sessions and roles

## Sessions
- Sign-in sets an **httpOnly, SameSite=Strict** cookie (`Secure` automatically in production). JavaScript in the page never sees the token.
- Browser writes must send `X-Propvera-Client: web` (a cross-site page cannot add this header without CORS permission, which only your own origins have). Scripts/tests may use `Authorization: Bearer <token>`; the token is returned only to non-browser clients.
- Sessions last `SESSION_HOURS` (default 12). Changing your password or "Sign out of all devices" bumps a per-user `token_version`, which invalidates every existing session immediately. Suspending a member also takes effect on their next request.
- Passwords: PBKDF2-SHA256 (390,000 iterations, per-user salt), minimum 10 characters, common passwords and your own email rejected. Failed sign-ins are locked per email+IP (default 10 per 15 minutes); the error never says whether the email exists.
- Invitations: single-use, expire after 7 days, only the token hash is stored. The link is **shown once and not emailed**; copy it to the person yourself.
- Not built: password reset by email, two-factor authentication, single sign-on. See KNOWN_LIMITATIONS.md.

## Roles

| Role | What it is for |
|---|---|
| Owner | Full control, including roles and organization settings. Cannot be removed by others; an organization always keeps at least one active owner. |
| Administrator | Users, settings, audit log, data export, plus all operational work. |
| Property manager | Properties, tenants, vendors, requests; approves spend; verifies completed work; sends messages; deletes attachments. |
| Maintenance coordinator | Day-to-day: logs and reviews requests, creates work orders, assigns vendors under the approval limit, drafts messages, exports reports. |
| Staff (read-only) | Can view records. Tenant contact details are hidden. Cannot change anything. |

### Capability matrix (enforced by the server)
| Capability | Organization Owner | Administrator | Property Manager | Maintenance Coordinator | Staff (read-only) |
|---|---|---|---|---|---|
| `attachment.delete` | yes | yes | yes | - | - |
| `attachment.write` | yes | yes | yes | yes | - |
| `audit.view` | yes | yes | - | - | - |
| `comms.draft` | yes | yes | yes | yes | - |
| `comms.send` | yes | yes | yes | - | - |
| `data.export` | yes | yes | - | - | - |
| `org.manage` | yes | yes | - | - | - |
| `property.write` | yes | yes | yes | - | - |
| `records.view` | yes | yes | yes | yes | yes |
| `reports.export` | yes | yes | yes | yes | - |
| `reports.view` | yes | yes | yes | yes | yes |
| `request.close` | yes | yes | yes | - | - |
| `request.review` | yes | yes | yes | yes | - |
| `request.write` | yes | yes | yes | yes | - |
| `spend.approve` | yes | yes | yes | - | - |
| `tenant.pii` | yes | yes | yes | yes | - |
| `tenant.write` | yes | yes | yes | - | - |
| `unit.write` | yes | yes | yes | - | - |
| `users.manage` | yes | yes | - | - | - |
| `vendor.write` | yes | yes | yes | yes | - |
| `workorder.manage` | yes | yes | yes | yes | - |
| `workorder.verify` | yes | yes | yes | - | - |

## Separation of duties
- A person cannot approve a spend they requested themselves (they can reject it).
- Spend at or above the organization's threshold (default $500, owner/admin-editable) cannot be assigned without an authorised second person's approval.
- Lowering the priority of a request the AI flagged as an emergency or safety concern requires a written reason.

## Organization isolation
Other organizations' ids always return 404. A user may belong to several organizations and switches between them from the user menu; each switch re-issues the session for that organization. Isolation is covered by an automated test that touches every resource type (read, write, attachment download, approvals, messages) from a second organization.

## Property access (P2)
Roles decide what a member can do. Optionally a member is also restricted to chosen properties; see PROPERTY_ACCESS.md for behavior and limits.
