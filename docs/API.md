# API reference

Generated from the running FastAPI app. All routes are under `/api`, return JSON, and (except those marked public) need a signed-in session.
Writes from the browser need the `X-Propvera-Client: web` header (CSRF defence). Scripts may use `Authorization: Bearer <token>` instead.
Interactive docs are served at `/api/docs` in development only.

| Method | Path | Summary |
|---|---|---|
| GET | `/api/approvals` | List Approvals |
| POST | `/api/approvals/{aid}/decide` | Decide |
| POST | `/api/attachments` | Upload |
| GET | `/api/attachments` | List Attachments |
| DELETE | `/api/attachments/{aid}` | Delete |
| GET | `/api/attachments/{aid}/download` | Download |
| POST | `/api/auth/login` | Login (public) |
| GET | `/api/public/ai-demo` | Whether the website's live AI demo is available, and why not (public) |
| POST | `/api/public/ai-demo` | Classify one typed sample issue (10-600 chars; public, rate-limited, off by default, nothing stored) |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/auth/me` | Me |
| PUT | `/api/auth/notification-prefs` | Set Prefs |
| POST | `/api/auth/password` | Change Password |
| PATCH | `/api/auth/profile` | Update Profile |
| POST | `/api/auth/sign-out-everywhere` | Sign Out Everywhere |
| POST | `/api/auth/signup` | Signup (public) |
| POST | `/api/auth/switch-org` | Switch Org |
| GET | `/api/communications` | List Comms |
| POST | `/api/communications/draft` | Draft |
| PUT | `/api/communications/{cid}` | Edit |
| DELETE | `/api/communications/{cid}` | Discard |
| POST | `/api/communications/{cid}/approve` | Approve |
| POST | `/api/communications/{cid}/mark-copied` | Mark Copied |
| POST | `/api/communications/{cid}/send` | Send |
| GET | `/api/dashboard` | Dashboard |
| GET | `/api/health` | Health (public) |
| GET | `/api/invitations` | List Invitations |
| POST | `/api/invitations` | Create Invitation |
| GET | `/api/invitations/by-token/{raw}` | Invitation Info (public) |
| POST | `/api/invitations/by-token/{raw}/accept` | Accept Invitation (public) |
| DELETE | `/api/invitations/{iid}` | Revoke Invitation |
| GET | `/api/meta` | Meta |
| GET | `/api/notifications` | Inbox |
| POST | `/api/notifications/read-all` | Read All |
| POST | `/api/notifications/{nid}/read` | Mark Read |
| GET | `/api/org/activity` | Activity |
| GET | `/api/org/export` | Export |
| GET | `/api/org/members` | Members |
| PATCH | `/api/org/members/{user_id}` | Update Member |
| GET | `/api/org/settings` | Get Settings |
| PUT | `/api/org/settings` | Update Settings |
| GET | `/api/org/system-status` | System Status |
| POST | `/api/orgs` | Create Org |
| GET | `/api/properties` | List Properties |
| POST | `/api/properties` | Create Property |
| GET | `/api/properties/{pid}` | Get Property |
| PUT | `/api/properties/{pid}` | Update Property |
| POST | `/api/properties/{pid}/archive` | Archive Property |
| POST | `/api/properties/{pid}/history-summary` | Property History |
| POST | `/api/properties/{pid}/restore` | Restore Property |
| GET | `/api/public/config` | Public Config (public) |
| GET | `/api/ready` | Ready (public) |
| GET | `/api/reports/{kind}` | Report |
| GET | `/api/requests` | List Requests |
| POST | `/api/requests` | Create Request |
| GET | `/api/requests/{rid}` | Get Request |
| PUT | `/api/requests/{rid}` | Update Request |
| POST | `/api/requests/{rid}/cancel` | Cancel Request |
| POST | `/api/requests/{rid}/classify` | Classify Request |
| POST | `/api/requests/{rid}/close` | Close Request |
| POST | `/api/requests/{rid}/notes` | Add Note |
| POST | `/api/requests/{rid}/priority` | Change Priority |
| POST | `/api/requests/{rid}/review` | Review Request |
| POST | `/api/requests/{rid}/start-review` | Start Review |
| POST | `/api/requests/{rid}/work-orders` | Create Work Order |
| GET | `/api/tenants` | List Tenants |
| POST | `/api/tenants` | Create Tenant |
| GET | `/api/tenants/{tid}` | Get Tenant |
| PUT | `/api/tenants/{tid}` | Update Tenant |
| POST | `/api/tenants/{tid}/archive` | Archive Tenant |
| POST | `/api/tenants/{tid}/restore` | Restore Tenant |
| GET | `/api/units` | List Units |
| POST | `/api/units` | Create Unit |
| GET | `/api/units/{uid}` | Get Unit |
| PUT | `/api/units/{uid}` | Update Unit |
| POST | `/api/units/{uid}/archive` | Archive Unit |
| POST | `/api/units/{uid}/history-summary` | Unit History |
| POST | `/api/units/{uid}/restore` | Restore Unit |
| GET | `/api/vendors` | List Vendors |
| POST | `/api/vendors` | Create Vendor |
| GET | `/api/vendors/{vid}` | Get Vendor |
| PUT | `/api/vendors/{vid}` | Update Vendor |
| POST | `/api/vendors/{vid}/archive` | Archive Vendor |
| POST | `/api/vendors/{vid}/restore` | Restore Vendor |
| GET | `/api/work-orders` | List Work Orders |
| GET | `/api/work-orders/{wid}` | Get Work Order |
| POST | `/api/work-orders/{wid}/assign` | Assign Vendor |
| POST | `/api/work-orders/{wid}/status` | Change Status |
| POST | `/api/work-orders/{wid}/verify` | Verify |

## Demo requests and leads (added 2026-12-05)
| Method | Path | Notes |
|---|---|---|
| GET | `/api/public/demo-request/form` | Public. Returns a short-lived signed token the form must send back. |
| POST | `/api/public/demo-request` | Public. Fields: name, email, company, message (required); job_title, property_count (optional); token; website (honeypot, must stay empty). Returns only `{received:true,message}`. 400 `form_expired` / `too_fast`, 422 validation, 429 `rate_limited` / `email_limit`, 503 `busy`. |
| GET | `/api/leads/access` | Signed in. `{allowed}` |
| GET | `/api/leads` | Lead admin only. Query: q, status (new, contacted, qualified, closed), page, per_page. Returns items, total, status counts. |
| GET | `/api/leads/{id}` | Lead admin only. Full detail with message and notes. |
| PATCH | `/api/leads/{id}` | Lead admin only. status and/or internal_notes. |

**Who is the lead administrator?** Leads belong to the operator of the install, not to a customer organization, so no `org_id`. A user qualifies only if they are Owner or Administrator in their current organization AND are either listed in `PROPVERA_LEAD_ADMIN_EMAILS` (comma-separated), or, when that list is empty, are the Owner of the first organization created on this install. Everyone else gets 403 (401 when signed out).

**Spam and privacy:** honeypot field, signed form token that must be at least 3 seconds old (and under 2 hours), per-IP limit (in memory, the IP is never stored), 3 per email per day and 200 total per day (counted in the database), exact repeats ignored, more than 2 links rejected. No IP address, user agent or tracking data is stored. Only the fields typed into the form are saved. The same-origin policy and the existing CSP apply; there is no third-party captcha. Nothing is emailed to anyone (no notification): check Demo requests in the app.

## P2: verification, SLA, recurring, analytics, property health (added 2026-12-05)
All routes need a signed-in member. A member restricted to properties only receives records of those properties (404 for others). See PROPERTY_ACCESS.md.
| Method | Path | Notes |
|---|---|---|
| GET | `/api/verification/queue` | Work orders waiting for verification, with tabs/filters. |
| GET | `/api/work-orders/{id}/verification` | Evidence checks, complaint comparison, history, policy. |
| POST | `/api/work-orders/{id}/completion-report` | Structured completion report. |
| POST | `/api/work-orders/{id}/verify` | decision: approve, reject, request_info; optional override_reason. 409 `evidence_required` when a required check fails. |
| POST | `/api/work-orders/{id}/provide-info` | Answer an information request. |
| POST | `/api/work-orders/{id}/reopen` | Verified work orders only; reason required. |
| GET/PUT | `/api/sla/policy` | Read / change (org-wide members only). |
| POST | `/api/sla/scan` | Run the SLA scan now. |
| GET | `/api/sla/attention` | Prioritized open alerts, delayed vendors, compliance. |
| GET | `/api/sla/alerts` | Alert history (filters). |
| POST | `/api/sla/alerts/{id}/acknowledge` | Acknowledge an alert. |
| GET | `/api/recurring` | Detected patterns with supporting records. |
| GET | `/api/requests/{id}/recurring` | Patterns that include one request. |
| POST | `/api/recurring/review` | Mark reviewed / action planned / dismissed. |
| GET | `/api/analytics` | Filters: period, property_id, category, priority, vendor_id. |
| GET | `/api/analytics/export` | CSV, needs export permission. |
| GET | `/api/property-health` | Per-property factor summary. |
| GET | `/api/properties/{id}/health` | One property in detail. |
| PUT | `/api/org/members/{user_id}/properties` | Set a member's property access (empty list = unrestricted). |

## P3 (added 2026-12-05)
| Method | Path | Notes |
|---|---|---|
| GET | `/api/requests/{id}/memory` | Similar resolved requests with notes, vendors, costs. Property-scoped. |
| GET | `/api/requests/{id}/cost-reference` | Recorded cost range for the category (3+ records). Needs work-order permission. |
| GET | `/api/risks` | Potential risks. Optional `property_id`. |
| GET | `/api/knowledge/documents` | Documents the caller may see. |
| POST | `/api/knowledge/documents` | Multipart: file, title, property_id (omit for whole organization). 422 with a reason if rejected. |
| DELETE | `/api/knowledge/documents/{id}` | Soft-delete and remove passages. |
| POST | `/api/knowledge/search` | `{question}` returns quoted passages with citations. |

## Final release (resident portal, PDF, embeddings, intake)
| Method | Path | Notes |
|---|---|---|
| POST | `/api/knowledge/reindex` | Embed passages that have no vector. Org-wide members only. 409 `not_configured` without a provider. |
| POST | `/api/knowledge/documents` | Now accepts `.pdf` and a `resident_visible` form flag. Results carry `page`, `found_by`, `mode`. |
| GET | `/api/intake/status` | Which of photo and voice are available and why not. |
| POST | `/api/intake/photo`, `/api/intake/voice` | Multipart `file` and `unit_id`. Return a draft only; nothing is created. |
| POST | `/api/tenants/{id}/resident-invite` | One-time link (7 days). |
| GET | `/api/tenants/{id}/resident-access` | Portal status. |
| POST | `/api/tenants/{id}/resident-access/revoke` | Remove portal access and sessions. |
| GET | `/api/resident-reports` | Staff inbox (property-scoped). |
| POST | `/api/resident-reports/{id}/accept` and `/decline` | Accept creates a request; decline needs a message. |
| | `/api/resident/*` | Resident realm: `invitations/{raw}`, `invitations/{raw}/accept`, `login`, `logout`, `me`, `reports`, `reports/{id}`, `assistant`. Own cookie and key. |
