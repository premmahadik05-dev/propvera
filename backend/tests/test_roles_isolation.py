import pytest

from conftest import add_member, approved_request, new_request, open_wo, signup, world

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_role_matrix(client):
    o = signup(client)
    ids = world(o)
    r = new_request(o, ids)
    team = {role: add_member(o, role) for role in ("admin", "property_manager", "maintenance_coordinator", "staff")}
    prop = {"name": "P2", "address_line1": "2 St", "city": "Austin", "region": "TX", "postal_code": "78701"}
    expect = [  # ((method, url, body), roles allowed)
        (("post", "/api/properties", prop), {"admin", "property_manager"}),
        (("post", "/api/vendors", {"name": "V2", "trades": ["plumber"]}), {"admin", "property_manager", "maintenance_coordinator"}),
        (("post", f"/api/requests/{r['id']}/notes", {"body": "n"}), {"admin", "property_manager", "maintenance_coordinator"}),
        (("get", "/api/org/activity", None), {"admin"}),
        (("get", "/api/org/export", None), {"admin"}),
        (("get", "/api/invitations", None), {"admin"}),
        (("put", "/api/org/settings", {"currency": "USD"}), {"admin"}),
        (("get", "/api/reports/requests?format=csv", None), {"admin", "property_manager", "maintenance_coordinator"}),
        (("get", "/api/communications", None), {"admin", "property_manager", "maintenance_coordinator"}),
    ]
    for (method, url, body), allowed in expect:
        for role, api in team.items():
            resp = getattr(api, method)(url, json=body) if method in ("post", "put") else getattr(api, method)(url)
            if role in allowed:
                assert resp.status_code in (200, 201), f"{role} {method} {url} -> {resp.status_code} {resp.text}"
            else:
                assert resp.status_code == 403, f"{role} {method} {url} -> {resp.status_code}"
    # staff is read-only
    staff = team["staff"]
    assert staff.get("/api/requests").status_code == 200
    assert staff.post(f"/api/requests/{r['id']}/review", {"category": "plumbing", "priority": "low"}).status_code == 403
    assert staff.post("/api/requests", {"unit_id": ids["unit"], "title": "Leak", "description": "Water under the sink"}).status_code == 403


def test_tenant_contact_details_hidden_from_staff(client):
    o = signup(client)
    ids = world(o)
    staff = add_member(o, "staff")
    new_request(o, ids)
    t = staff.get(f"/api/tenants/{ids['tenant']}").json()
    assert "casey@example.com" not in str(t) and "555-0100" not in str(t)
    full = o.get(f"/api/tenants/{ids['tenant']}").json()
    assert full["email"] == "casey@example.com"
    rid = staff.get("/api/requests").json()["items"][0]["id"]
    assert "casey@example.com" not in str(staff.get(f"/api/requests/{rid}").json())


def test_owner_protection_and_self_change(client):
    o = signup(client)
    admin = add_member(o, "admin")
    me = o.get("/api/auth/me").json()["user"]["id"]
    aid = admin.get("/api/auth/me").json()["user"]["id"]
    assert o.patch(f"/api/org/members/{me}", {"role": "staff"}).status_code == 409  # cannot change self
    assert admin.patch(f"/api/org/members/{me}", {"status": "suspended"}).status_code == 403  # admin cannot touch owner
    assert admin.patch(f"/api/org/members/{aid}", {"role": "owner"}).status_code == 409
    assert o.patch(f"/api/org/members/{aid}", {"role": "owner"}).status_code == 200
    assert admin.patch(f"/api/org/members/{me}", {"role": "staff"}).status_code == 200  # now a second owner exists
    # the last remaining owner cannot be demoted
    o2 = signup(client, "Solo", "solo@solo.example.com")
    helper = add_member(o2, "admin")
    sid = o2.get("/api/auth/me").json()["user"]["id"]
    assert helper.patch(f"/api/org/members/{sid}", {"role": "staff"}).status_code == 403


def test_member_list_for_non_admins_has_no_contact_details(client):
    o = signup(client)
    staff = add_member(o, "staff")
    rows = staff.get("/api/org/members").json()
    assert rows and "email" not in rows[0]
    assert "email" in o.get("/api/org/members").json()[0]


def test_org_isolation_every_resource(client):
    a = signup(client, "Org A", "a@a.example.com")
    b = signup(client, "Org B", "b@b.example.com")
    ids = world(a)
    r, wo = open_wo(a, ids)
    a.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 99999})
    appr = a.get("/api/approvals").json()["items"][0]["id"]
    up = a.c.post("/api/attachments", data={"entity_type": "request", "entity_id": r["id"], "kind": "photo"},
                  files={"file": ("x.png", PNG, "image/png")}, headers=a.h)
    assert up.status_code == 201, up.text
    att = up.json()["id"]
    comm = a.ok("post", "/api/communications/draft", {"request_id": r["id"], "recipient_type": "tenant"})["id"]
    reads = [f"/api/properties/{ids['property']}", f"/api/units/{ids['unit']}", f"/api/tenants/{ids['tenant']}",
             f"/api/vendors/{ids['vendor']}", f"/api/requests/{r['id']}", f"/api/work-orders/{wo['id']}",
             f"/api/attachments/{att}/download", f"/api/attachments?entity_type=request&entity_id={r['id']}"]
    for url in reads:
        resp = b.get(url)
        assert resp.status_code in (404, 405), f"{url} leaked: {resp.status_code}"
    writes = [("post", f"/api/properties/{ids['property']}/history-summary", {}),
              ("put", f"/api/properties/{ids['property']}", {"name": "x", "address_line1": "x", "city": "x", "region": "TX", "postal_code": "78701"}),
              ("post", f"/api/requests/{r['id']}/review", {"category": "plumbing", "priority": "low"}),
              ("post", f"/api/requests/{r['id']}/notes", {"body": "x"}),
              ("post", f"/api/requests/{r['id']}/cancel", {"reason": "reason"}),
              ("post", f"/api/work-orders/{wo['id']}/status", {"status": "cancelled", "note": "x"}),
              ("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 1}),
              ("post", f"/api/approvals/{appr}/decide", {"decision": "reject", "note": "no no"}),
              ("delete", f"/api/attachments/{att}", None),
              ("post", f"/api/communications/{comm}/approve", None),
              ("put", f"/api/communications/{comm}", {"subject": "x"})]
    for method, url, body in writes:
        resp = getattr(b, method)(url, json=body) if body is not None or method in ("post", "put") else getattr(b, method)(url)
        assert resp.status_code == 404, f"{method} {url} -> {resp.status_code}"
    for url in ("/api/properties", "/api/units", "/api/tenants", "/api/vendors", "/api/requests", "/api/work-orders",
                "/api/approvals", "/api/communications"):
        assert b.get(url).json()["total"] == 0, url
    assert b.get("/api/org/activity").json()["total"] == 1  # only B's own signup event
    # cross-org references in request bodies are rejected as well
    pb = b.ok("post", "/api/properties", {"name": "B", "address_line1": "1", "city": "X", "region": "TX", "postal_code": "78701"})
    ub = b.ok("post", "/api/units", {"property_id": pb["id"], "unit_number": "1"})
    assert b.post("/api/requests", {"unit_id": ids["unit"], "title": "Leak", "description": "Water under the sink"}).status_code == 404
    assert b.post("/api/requests", {"unit_id": ub["id"], "tenant_id": ids["tenant"], "title": "Leak", "description": "Water under the sink"}).status_code == 404
    assert b.post("/api/units", {"property_id": ids["property"], "unit_number": "9"}).status_code == 404
    assert a.get(f"/api/requests/{r['id']}").status_code == 200  # A's data is untouched


def test_user_cannot_use_token_for_org_they_left(client):
    a = signup(client, "Org A", "a@a.example.com")
    staff = add_member(a, "staff")
    uid = staff.get("/api/auth/me").json()["user"]["id"]
    a.ok("patch", f"/api/org/members/{uid}", {"status": "suspended"})
    assert staff.get("/api/properties").status_code == 401
