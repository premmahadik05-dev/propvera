"""Every API route must be classified. A new route fails this test until someone decides how property access applies to it.

PUBLIC            no sign-in needed (or sign-in itself)
USER              acts only on the caller's own account or notifications
PROPERTY_SCOPED   returns or changes property-owned records; hidden for properties outside a member's access (tests in
                  test_property_access.py and the per-feature test files)
BLOCKED           organization-wide data or settings; refused (403) for members restricted to properties
ORG_WIDE          organization-wide by design (vendor directory, members, settings); contains no property-owned records
RESIDENT          the separate resident sign-in realm (own key, own cookie); every query is filtered by the resident's own tenant id (tests/test_resident.py)
PLATFORM          platform-level lead management, limited to lead admins
"""
from app.main import app

PUBLIC = {"GET /api/health", "GET /api/ready", "GET /api/public/ai-demo", "POST /api/public/ai-demo",
          "GET /api/public/config", "GET /api/public/demo-request/form", "POST /api/public/demo-request", "POST /api/auth/login",
          "POST /api/auth/signup", "GET /api/invitations/by-token/{raw}", "POST /api/invitations/by-token/{raw}/accept", "POST /api/auth/logout"}
USER = {"GET /api/auth/me", "PATCH /api/auth/profile", "POST /api/auth/password", "PUT /api/auth/notification-prefs", "POST /api/auth/sign-out-everywhere",
        "POST /api/auth/switch-org", "POST /api/orgs", "GET /api/notifications", "POST /api/notifications/read-all", "POST /api/notifications/{nid}/read", "GET /api/meta"}
PROPERTY_SCOPED = {
    "GET /api/properties", "GET /api/properties/{pid}", "PUT /api/properties/{pid}", "POST /api/properties/{pid}/archive", "POST /api/properties/{pid}/restore",
    "POST /api/properties/{pid}/history-summary", "GET /api/properties/{pid}/health", "GET /api/property-health",
    "GET /api/units", "POST /api/units", "GET /api/units/{uid}", "PUT /api/units/{uid}", "POST /api/units/{uid}/archive", "POST /api/units/{uid}/restore", "POST /api/units/{uid}/history-summary",
    "GET /api/tenants", "POST /api/tenants", "GET /api/tenants/{tid}", "PUT /api/tenants/{tid}", "POST /api/tenants/{tid}/archive", "POST /api/tenants/{tid}/restore",
    "GET /api/requests", "POST /api/requests", "GET /api/requests/{rid}", "PUT /api/requests/{rid}", "POST /api/requests/{rid}/cancel", "POST /api/requests/{rid}/classify",
    "POST /api/requests/{rid}/close", "POST /api/requests/{rid}/notes", "POST /api/requests/{rid}/priority", "POST /api/requests/{rid}/review", "POST /api/requests/{rid}/start-review",
    "POST /api/requests/{rid}/work-orders", "GET /api/requests/{rid}/intelligence", "GET /api/requests/{rid}/vendor-matches", "GET /api/requests/{rid}/recurring", "GET /api/requests/{rid}/memory", "GET /api/requests/{rid}/cost-reference", "GET /api/risks", "GET /api/knowledge/documents", "POST /api/knowledge/documents", "DELETE /api/knowledge/documents/{did}", "POST /api/knowledge/search", "POST /api/knowledge/reindex", "GET /api/intake/status", "POST /api/intake/photo", "POST /api/intake/voice", "POST /api/tenants/{tid}/resident-invite", "GET /api/tenants/{tid}/resident-access", "POST /api/tenants/{tid}/resident-access/revoke", "GET /api/resident-reports", "POST /api/resident-reports/{rid}/accept", "POST /api/resident-reports/{rid}/decline",
    "GET /api/work-orders", "GET /api/work-orders/{wid}", "POST /api/work-orders/{wid}/assign", "POST /api/work-orders/{wid}/status", "POST /api/work-orders/{wid}/verify",
    "GET /api/work-orders/{wid}/verification", "POST /api/work-orders/{wid}/completion-report", "POST /api/work-orders/{wid}/provide-info", "POST /api/work-orders/{wid}/reopen",
    "GET /api/verification/queue", "GET /api/approvals", "POST /api/approvals/{aid}/decide",
    "GET /api/communications", "POST /api/communications/draft", "PUT /api/communications/{cid}", "DELETE /api/communications/{cid}", "POST /api/communications/{cid}/approve",
    "POST /api/communications/{cid}/send", "POST /api/communications/{cid}/mark-copied",
    "GET /api/attachments", "POST /api/attachments", "GET /api/attachments/{aid}/download", "DELETE /api/attachments/{aid}",
    "GET /api/dashboard", "GET /api/reports/{kind}", "GET /api/analytics", "GET /api/analytics/export", "GET /api/recurring", "POST /api/recurring/review",
    "GET /api/sla/attention", "GET /api/sla/alerts", "POST /api/sla/alerts/{aid}/acknowledge", "POST /api/sla/scan", "GET /api/vendors/{vid}",
}
BLOCKED = {"GET /api/org/activity", "GET /api/org/export", "POST /api/copilot/ask", "POST /api/properties", "POST /api/invitations", "PATCH /api/org/members/{user_id}",
           "PUT /api/org/members/{user_id}/properties", "PUT /api/org/settings", "PUT /api/sla/policy", "PUT /api/ai/control-center/switches", "POST /api/ai/live-check"}
ORG_WIDE = {"GET /api/vendors", "POST /api/vendors", "PUT /api/vendors/{vid}", "POST /api/vendors/{vid}/archive", "POST /api/vendors/{vid}/restore",
            "GET /api/org/settings", "GET /api/org/members", "GET /api/org/system-status", "GET /api/invitations", "DELETE /api/invitations/{iid}",
            "GET /api/sla/policy", "GET /api/ai/control-center", "GET /api/copilot/suggestions"}
RESIDENT = {"GET /api/resident/invitations/{raw}", "POST /api/resident/invitations/{raw}/accept", "POST /api/resident/login", "POST /api/resident/logout",
            "GET /api/resident/me", "GET /api/resident/reports", "GET /api/resident/reports/{rid}", "POST /api/resident/reports", "POST /api/resident/assistant"}
PLATFORM = {"GET /api/leads", "GET /api/leads/access", "GET /api/leads/{lead_id}", "PATCH /api/leads/{lead_id}"}


def test_every_route_is_classified_exactly_once():
    routes = {f"{m.upper()} {p}" for p, v in app.openapi()["paths"].items() for m in v}
    groups = [PUBLIC, USER, PROPERTY_SCOPED, BLOCKED, ORG_WIDE, PLATFORM, RESIDENT]
    classified = set().union(*groups)
    assert sum(len(g) for g in groups) == len(classified), "a route is in two groups"
    assert routes - classified == set(), f"unclassified routes (decide how property access applies): {sorted(routes - classified)}"
    assert classified - routes == set(), f"classified routes that no longer exist: {sorted(classified - routes)}"
