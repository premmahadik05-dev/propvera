"""Property-level access control: a member restricted to some properties must not see or change the others.

Proven here: the endpoint list below, for restricted AND unrestricted members, within one organization and across
organizations. Anything not exercised here is not claimed (see docs/PROPERTY_ACCESS.md).
"""
import pytest

from conftest import PW, add_member, signup
from test_roles_isolation import PNG


def site(o, name, unit="1A", vendor=None):
    p = o.ok("post", "/api/properties", {"name": name, "address_line1": "1 Main St", "city": "Austin", "region": "tx",
                                         "postal_code": "78701"})
    u = o.ok("post", "/api/units", {"property_id": p["id"], "unit_number": unit})
    t = o.ok("post", "/api/tenants", {"full_name": f"Tenant of {name}", "email": f"{unit}@example.com",
                                      "phone": "555-0101", "unit_id": u["id"]})
    r = o.ok("post", "/api/requests", {"unit_id": u["id"], "tenant_id": t["id"], "title": f"Leak at {name}",
                                       "description": "Water dripping under the kitchen sink.", "source": "phone",
                                       "entry_permission": True})
    o.ok("post", f"/api/requests/{r['id']}/review", {"category": "plumbing", "priority": "normal"})
    w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
    o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": vendor, "estimated_cost_cents": 99999})  # needs approval
    ap = [a for a in o.get("/api/approvals").json()["items"] if a["work_order_id"] == w["id"]][0]
    att = o.c.post("/api/attachments", data={"entity_type": "request", "entity_id": r["id"], "kind": "photo"},
                   files={"file": ("x.png", PNG, "image/png")}, headers=o.h).json()["id"]
    c = o.ok("post", "/api/communications/draft", {"request_id": r["id"], "recipient_type": "tenant"})["id"]
    return {"property": p["id"], "unit": u["id"], "tenant": t["id"], "request": r["id"], "wo": w["id"], "approval": ap["id"],
            "att": att, "comm": c, "name": name}


@pytest.fixture
def two(client):
    o = signup(client)
    v = o.ok("post", "/api/vendors", {"name": "Aqua Pros", "email": "aqua@example.com", "phone": "555-0150", "trades": ["plumber"]})["id"]
    a, b = site(o, "Oak Plaza", "1A", v), site(o, "Elm Court", "2B", v)
    return o, a, b, v


def restricted(o, a, role="property_manager"):
    return add_member(o, role, property_ids=[a["property"]])


def test_unrestricted_member_sees_both(two):
    o, a, b, v = two
    m = add_member(o, "property_manager")
    assert {p["id"] for p in m.get("/api/properties").json()["items"]} == {a["property"], b["property"]}
    assert m.get(f"/api/requests/{b['request']}").status_code == 200


def test_lists_only_show_allowed_property(two):
    o, a, b, v = two
    m = restricted(o, a)
    ids = lambda path: {i["id"] for i in m.get(path).json()["items"]}  # noqa: E731
    assert ids("/api/properties") == {a["property"]}
    assert ids("/api/units") == {a["unit"]}
    assert ids("/api/tenants") == {a["tenant"]}
    assert ids("/api/requests") == {a["request"]}
    assert ids("/api/work-orders") == {a["wo"]}
    assert ids("/api/approvals") == {a["approval"]}
    assert ids("/api/communications") == {a["comm"]}
    # explicit filter for a forbidden property yields nothing rather than leaking
    assert ids(f"/api/requests?property_id={b['property']}") == set()
    assert ids(f"/api/work-orders?property_id={b['property']}") == set()
    assert ids(f"/api/units?property_id={b['property']}") == set()


def test_forbidden_records_return_404_on_read(two):
    o, a, b, v = two
    m = restricted(o, a)
    for path in (f"/api/properties/{b['property']}", f"/api/units/{b['unit']}", f"/api/tenants/{b['tenant']}",
                 f"/api/requests/{b['request']}", f"/api/work-orders/{b['wo']}",
                 f"/api/attachments/{b['att']}/download", f"/api/attachments?entity_type=request&entity_id={b['request']}",
                 f"/api/requests/{b['request']}/intelligence", f"/api/requests/{b['request']}/vendor-matches"):
        assert m.get(path).status_code == 404, path
    # and the allowed ones still work
    for path in (f"/api/properties/{a['property']}", f"/api/units/{a['unit']}", f"/api/tenants/{a['tenant']}",
                 f"/api/requests/{a['request']}", f"/api/work-orders/{a['wo']}", f"/api/attachments/{a['att']}/download"):
        assert m.get(path).status_code == 200, path


def test_forbidden_records_return_404_on_write(two):
    o, a, b, v = two
    m = restricted(o, a)
    calls = [("put", f"/api/properties/{b['property']}", {"name": "x", "address_line1": "1", "city": "c", "region": "tx", "postal_code": "78701"}),
             ("post", f"/api/properties/{b['property']}/archive", None),
             ("post", f"/api/units/{b['unit']}/archive", None),
             ("post", f"/api/tenants/{b['tenant']}/archive", None),
             ("post", f"/api/requests/{b['request']}/notes", {"body": "hello there"}),
             ("post", f"/api/requests/{b['request']}/priority", {"priority": "high", "reason": "because of reasons"}),
             ("post", f"/api/requests/{b['request']}/cancel", {"reason": "no longer needed"}),
             ("post", f"/api/requests/{b['request']}/work-orders", {"instructions": "Fix"}),
             ("post", f"/api/work-orders/{b['wo']}/status", {"status": "cancelled", "note": "stop"}),
             ("post", f"/api/work-orders/{b['wo']}/assign", {"vendor_id": v, "estimated_cost_cents": 100}),
             ("post", f"/api/approvals/{b['approval']}/decide", {"decision": "approve", "note": ""}),
             ("post", f"/api/communications/{b['comm']}/approve", None),
             ("delete", f"/api/attachments/{b['att']}", None),
             ("post", "/api/communications/draft", {"request_id": b["request"], "recipient_type": "tenant"}),
             ("post", "/api/requests", {"unit_id": b["unit"], "title": "sneaky", "description": "create in other property", "source": "phone"}),
             ("post", "/api/tenants", {"full_name": "Sneaky", "email": "s@example.com", "phone": "555-0102", "unit_id": b["unit"]}),
             ("post", "/api/units", {"property_id": b["property"], "unit_number": "99"})]
    for method, path, body in calls:
        r = getattr(m, method)(path, json=body) if method in ("post", "put", "patch") else getattr(m, method)(path)
        assert r.status_code in (404, 403), (method, path, r.status_code, r.text)
        assert r.status_code != 200, (method, path)
    # nothing changed
    assert o.get(f"/api/requests/{b['request']}").json()["status"] == "waiting_for_approval"
    assert o.get(f"/api/properties/{b['property']}").json()["archived_at"] is None
    assert o.get(f"/api/work-orders/{b['wo']}").json()["status"] == "pending_approval"


def test_aggregates_are_scoped(two):
    o, a, b, v = two
    m = restricted(o, a)
    d = m.get("/api/dashboard").json()
    assert d["totals"]["open_requests"] == 1 and d["occupancy"]["total"] == 1
    assert o.get("/api/dashboard").json()["totals"]["open_requests"] == 2
    assert "Elm Court" not in m.get("/api/dashboard").text
    csv = m.get("/api/reports/requests?format=csv").text
    assert "Oak Plaza" in csv and "Elm Court" not in csv
    assert "Elm Court" not in m.get("/api/reports/work_orders?format=csv").text
    assert "Elm Court" not in m.get("/api/reports/properties?format=csv").text
    # vendor detail only lists work orders of allowed properties (assign cheaply so no approval is needed)
    cheap = {}
    for k, s_ in (("a", a), ("b", b)):
        r2 = o.ok("post", "/api/requests", {"unit_id": s_["unit"], "title": f"Second {k}", "description": "Another plumbing job here.", "source": "phone"})
        o.ok("post", f"/api/requests/{r2['id']}/review", {"category": "plumbing", "priority": "normal"})
        w2 = o.ok("post", f"/api/requests/{r2['id']}/work-orders", {"instructions": "Fix"})
        o.ok("post", f"/api/work-orders/{w2['id']}/assign", {"vendor_id": v, "estimated_cost_cents": 100})
        cheap[k] = w2["id"]
    vd = m.get(f"/api/vendors/{v}").json()
    assert vd["stats"]["total_work_orders"] == 1 and [w["id"] for w in vd["work_orders"]] == [cheap["a"]]
    assert "Elm Court" not in str(vd)


def test_org_wide_surfaces_are_blocked_for_restricted(two):
    o, a, b, v = two
    m = restricted(o, a, "admin")
    for method, path, body in (("get", "/api/org/activity", None), ("get", "/api/org/export", None),
                               ("post", "/api/copilot/ask", {"question": "how many open requests"}),
                               ("post", "/api/properties", {"name": "New", "address_line1": "1", "city": "c", "region": "tx", "postal_code": "78701"}),
                               ("post", "/api/invitations", {"email": "x@y.example.com", "role": "staff"})):
        r = getattr(m, method)(path, json=body) if body is not None else getattr(m, method)(path)
        assert r.status_code == 403, (path, r.status_code)
    assert m.get("/api/dashboard").json()["recent_activity"] == []


def test_notifications_skip_restricted_members(two):
    o, a, b, v = two
    m = restricted(o, a)  # property_manager (workorder.manage)
    # emergency at the OTHER property must not notify the restricted member
    o.ok("post", f"/api/requests/{b['request']}/priority", {"priority": "emergency", "reason": "gas smell reported"})
    titles = [n["title"] for n in m.get("/api/notifications").json()["items"]]
    assert not any("Leak at Elm Court" in t for t in titles)
    o.ok("post", f"/api/requests/{a['request']}/priority", {"priority": "emergency", "reason": "gas smell reported"})
    titles = [n["title"] for n in m.get("/api/notifications").json()["items"]]
    assert any("Leak at Oak Plaza" in t for t in titles)


def test_managing_access_is_audited_and_reversible(two):
    o, a, b, v = two
    m = restricted(o, a)
    uid = [x for x in o.get("/api/org/members").json() if x["email"] == m.email][0]["user_id"]
    assert o.get("/api/org/members").json()[1]["property_ids"] == [a["property"]]
    r = o.ok("put", f"/api/org/members/{uid}/properties", {"property_ids": [b["property"]]})
    assert r["property_ids"] == [b["property"]]
    assert m.get(f"/api/requests/{a['request']}").status_code == 404
    assert m.get(f"/api/requests/{b['request']}").status_code == 200
    o.ok("put", f"/api/org/members/{uid}/properties", {"property_ids": []})
    assert m.get(f"/api/requests/{a['request']}").status_code == 200
    acts = [x["action"] for x in o.get("/api/org/activity").json()["items"]]
    assert acts.count("member.property_access") == 2
    # unknown / foreign property ids are rejected
    assert o.put(f"/api/org/members/{uid}/properties", {"property_ids": [999999]}).status_code == 422
    # a restricted member cannot change anyone's access, nor their own
    assert m.put(f"/api/org/members/{uid}/properties", {"property_ids": []}).status_code in (403,)


def test_cross_organization_isolation_with_property_ids(two, client):
    o, a, b, v = two
    other = signup(client, "Org B", "owner@orgb.example.com", "Bea Owner")
    for path in (f"/api/properties/{a['property']}", f"/api/units/{a['unit']}", f"/api/tenants/{a['tenant']}",
                 f"/api/requests/{a['request']}", f"/api/work-orders/{a['wo']}",
                 f"/api/attachments/{a['att']}/download", f"/api/vendors/{v}"):
        assert other.get(path).status_code == 404, path
    assert other.get("/api/properties").json()["items"] == []
    # cannot grant access to another organization's property
    inv = other.post("/api/invitations", {"email": "q@z.example.com", "role": "staff", "property_ids": [a["property"]]})
    assert inv.status_code == 422


def test_invited_member_arrives_restricted(two):
    o, a, b, v = two
    m = add_member(o, "staff", property_ids=[b["property"]])
    assert [p["id"] for p in m.get("/api/properties").json()["items"]] == [b["property"]]


def test_restricted_member_cannot_manage_team(two):
    o, a, b, v = two
    m = restricted(o, a, "admin")
    other = add_member(o, "staff")
    uid = [x for x in o.get("/api/org/members").json() if x["email"] == other.email][0]["user_id"]
    assert m.patch(f"/api/org/members/{uid}", {"role": "admin"}).status_code == 403
    assert m.get("/api/auth/me").json()["capabilities"].count("copilot.use") == 0
    assert m.get("/api/auth/me").json()["property_ids"] == [a["property"]]


def test_restricted_admin_cannot_change_org_wide_settings(two):
    o, a, b, v = two
    m = restricted(o, a, "admin")
    assert m.put("/api/org/settings", {"approval_threshold_cents": 1}).status_code == 403
    assert m.put("/api/sla/policy", {"warn_percent": 50}).status_code == 403
    assert m.put("/api/ai/control-center/switches", {"switches": {"drafts": False}}).status_code == 403
    assert m.post("/api/ai/live-check").status_code == 403
    assert o.get("/api/org/settings").json()["approval_threshold_cents"] != 1
    scan = m.post("/api/sla/scan").json()
    assert set(scan) == {"at"}  # no organization-wide counts for a restricted member


def test_restricted_admin_sees_member_names_only(two):
    o, a, b, v = two
    m = restricted(o, a, "admin")
    rows = m.get("/api/org/members").json()
    assert rows and all(set(r) == {"user_id", "name", "role", "role_label"} for r in rows)
    assert "email" in o.get("/api/org/members").json()[0]
