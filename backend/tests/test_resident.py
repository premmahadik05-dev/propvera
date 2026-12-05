"""Resident identity, account-to-unit mapping, isolation between residents, staff realm separation, and the confirm-before-act report flow."""
from sqlalchemy import select

from app import config
from app.db import SessionLocal
from app.models import ActivityLog, MaintenanceRequest, ResidentAccount, ResidentReport
from conftest import PW, Api, add_member, signup, world
from test_knowledge import up


def resident(client, staff, ids, email, unit_number, name="Rita Resident", property_id=None):
    """Create a tenant in a new unit, invite, accept. Returns (Api-like client for the resident, tenant id, unit id)."""
    u = staff.ok("post", "/api/units", {"property_id": property_id or ids["property"], "unit_number": unit_number})
    t = staff.ok("post", "/api/tenants", {"full_name": name, "email": email, "phone": "555-0111", "unit_id": u["id"]})
    inv = staff.post(f"/api/tenants/{t['id']}/resident-invite")
    assert inv.status_code == 201, inv.text
    raw = inv.json()["invite_path"].rsplit("/", 1)[1]
    c = client.__class__(client.app)  # separate cookie jar per resident
    r = c.post(f"/api/resident/invitations/{raw}/accept", json={"password": PW}, headers={"X-Propvera-Client": "web"})
    assert r.status_code == 201, r.text
    return c, t["id"], u["id"], raw


def H(c):
    return {"X-Propvera-Client": "web"}


def test_invite_accept_login_and_me_shows_only_own_unit(client):
    o = signup(client); ids = world(o)
    c, tid, uid, raw = resident(client, o, ids, "rita@example.com", "7A")
    me = c.get("/api/resident/me").json()
    assert me["unit"] == "7A" and me["property"] == "Oak Plaza" and me["name"] == "Rita Resident"
    assert "phone" not in me and "tenant_id" not in me
    assert c.post("/api/resident/login", json={"email": "rita@example.com", "password": PW}).status_code == 200
    assert c.post("/api/resident/login", json={"email": "rita@example.com", "password": "wrong-password"}).status_code == 401
    # the invitation works once
    assert c.get(f"/api/resident/invitations/{raw}").status_code == 404


def test_invite_requires_email_active_tenant_and_scope(client):
    o = signup(client); ids = world(o)
    u = o.ok("post", "/api/units", {"property_id": ids["property"], "unit_number": "8A"})
    t = o.ok("post", "/api/tenants", {"full_name": "No Email", "unit_id": u["id"]})
    assert o.post(f"/api/tenants/{t['id']}/resident-invite").status_code == 422
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    u2 = o.ok("post", "/api/units", {"property_id": p2["id"], "unit_number": "1"})
    t2 = o.ok("post", "/api/tenants", {"full_name": "Elm Tenant", "email": "elm@example.com", "unit_id": u2["id"]})
    pm = add_member(o, "property_manager", property_ids=[ids["property"]])
    assert pm.post(f"/api/tenants/{t2['id']}/resident-invite").status_code == 404
    staff = add_member(o, "staff")
    assert staff.post(f"/api/tenants/{t2['id']}/resident-invite").status_code == 403
    other = signup(client, "Org B", "owner@orgb.example.com", "Bea")
    assert other.post(f"/api/tenants/{t2['id']}/resident-invite").status_code == 404


def test_staff_and_resident_tokens_are_not_interchangeable(client):
    o = signup(client); ids = world(o)
    c, *_ = resident(client, o, ids, "rita@example.com", "7A")
    rtoken = c.cookies.get(config.RESIDENT_COOKIE_NAME)
    assert rtoken
    # resident token as a staff Bearer token or cookie
    assert client.__class__(client.app).get("/api/requests", headers={"Authorization": f"Bearer {rtoken}"}).status_code == 401
    d = client.__class__(client.app); d.cookies.set(config.COOKIE_NAME, rtoken)
    assert d.get("/api/auth/me").status_code == 401
    # staff token as a resident Bearer token or cookie
    assert client.__class__(client.app).get("/api/resident/me", headers={"Authorization": f"Bearer {o.token}"}).status_code == 401
    e = client.__class__(client.app); e.cookies.set(config.RESIDENT_COOKIE_NAME, o.token)
    assert e.get("/api/resident/me").status_code == 401
    # a resident cannot reach any staff data with their session
    for url in ("/api/requests", "/api/tenants", "/api/vendors", "/api/properties", "/api/knowledge/documents", "/api/dashboard", "/api/org/members", "/api/resident-reports"):
        assert c.get(url).status_code == 401, url


def test_residents_cannot_see_each_others_reports_or_other_units(client):
    o = signup(client); ids = world(o)
    a, *_ = resident(client, o, ids, "a@example.com", "1A", "Ann A")
    b, *_ = resident(client, o, ids, "b@example.com", "1B", "Bob B")
    ra = a.post("/api/resident/reports", json={"title": "Kitchen sink leaking", "description": "The sink in my kitchen leaks every morning."}, headers=H(a)).json()
    assert b.get("/api/resident/reports").json()["items"] == []
    assert b.get(f"/api/resident/reports/{ra['id']}").status_code == 404
    rb = b.post("/api/resident/reports", json={"title": "Door sticks badly", "description": "The front door of my unit sticks badly."}, headers=H(b)).json()
    assert [x["id"] for x in a.get("/api/resident/reports").json()["items"]] == [ra["id"]]
    assert a.get(f"/api/resident/reports/{rb['id']}").status_code == 404
    # the unit is taken from the tenant record, whatever the client sends
    x = a.post("/api/resident/reports", json={"title": "Smoke alarm chirps", "description": "Chirps every minute at night.", "unit_id": 999, "tenant_id": 999}, headers=H(a)).json()
    with SessionLocal() as db:
        rep = db.get(ResidentReport, x["id"])
        assert rep.unit_id != 999 and rep.tenant_id != 999


def test_resident_session_is_cross_organization_safe(client):
    o = signup(client); ids = world(o)
    a, *_ = resident(client, o, ids, "a@example.com", "1A")
    o2 = signup(client, "Org B", "owner@orgb.example.com", "Bea"); ids2 = world(o2)
    b, *_ = resident(client, o2, ids2, "b@example.com", "1A", "Bea Res")
    a.post("/api/resident/reports", json={"title": "Leaking tap", "description": "The bathroom tap leaks constantly."}, headers=H(a))
    assert b.get("/api/resident/reports").json()["items"] == []
    assert o2.get("/api/resident-reports").json()["items"] == []
    assert len(o.get("/api/resident-reports").json()["items"]) == 1


def test_report_is_only_a_message_until_staff_accept_it(client):
    o = signup(client); ids = world(o)
    c, tid, uid, _ = resident(client, o, ids, "rita@example.com", "7A")
    r = c.post("/api/resident/reports", json={"title": "Kitchen sink leaking", "description": "The sink leaks every morning.", "entry_permission": True}, headers=H(c)).json()
    assert r["status"] == "Waiting for review by your property manager"
    with SessionLocal() as db:
        assert db.scalars(select(MaintenanceRequest)).all() == []          # nothing created without a person
    item = o.get("/api/resident-reports").json()["items"][0]
    assert item["status"] == "submitted" and item["unit"] == "7A"
    acc = o.post(f"/api/resident-reports/{r['id']}/accept", {"reply": "We will schedule a plumber."}).json()
    assert acc["status"] == "accepted" and acc["request_id"]
    assert o.post(f"/api/resident-reports/{r['id']}/accept", {}).status_code == 409
    req = o.get(f"/api/requests/{acc['request_id']}").json()
    assert req["status"] == "new" and req["source"] == "portal" and req["unit_id"] == uid
    seen = c.get(f"/api/resident/reports/{r['id']}").json()
    assert seen["status"] == "Received" and seen["reply"] == "We will schedule a plumber."
    # the resident never sees internal fields
    assert set(seen) == {"id", "title", "description", "entry_permission", "status", "submitted_at", "reply"}
    o.ok("post", f"/api/requests/{acc['request_id']}/review", {"category": "plumbing", "priority": "normal"})
    assert c.get(f"/api/resident/reports/{r['id']}").json()["status"] == "Being reviewed"


def test_decline_requires_a_reason_and_is_visible(client):
    o = signup(client); ids = world(o)
    c, *_ = resident(client, o, ids, "rita@example.com", "7A")
    r = c.post("/api/resident/reports", json={"title": "Neighbour noise", "description": "Loud music every night next door."}, headers=H(c)).json()
    assert o.post(f"/api/resident-reports/{r['id']}/decline", {"reply": ""}).status_code == 422
    assert o.post(f"/api/resident-reports/{r['id']}/decline", {"reply": "This is a lease matter, please contact the office."}).status_code == 200
    s = c.get(f"/api/resident/reports/{r['id']}").json()
    assert s["status"] == "Declined" and "lease matter" in s["reply"]


def test_staff_property_scope_applies_to_resident_reports(client):
    o = signup(client); ids = world(o)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    c, *_ = resident(client, o, ids, "a@example.com", "1A")
    d, *_ = resident(client, o, ids, "e@example.com", "1", "Eli Elm", property_id=p2["id"])
    ra = c.post("/api/resident/reports", json={"title": "Oak problem here", "description": "Something is wrong in the oak unit."}, headers=H(c)).json()
    re_ = d.post("/api/resident/reports", json={"title": "Elm problem here", "description": "Something is wrong in the elm unit."}, headers=H(d)).json()
    pm = add_member(o, "property_manager", property_ids=[ids["property"]])
    assert [x["title"] for x in pm.get("/api/resident-reports").json()["items"]] == ["Oak problem here"]
    assert pm.post(f"/api/resident-reports/{re_['id']}/accept", {}).status_code == 404
    assert pm.post(f"/api/resident-reports/{ra['id']}/accept", {}).status_code == 200


def test_revoking_access_ends_sessions_and_blocks_login(client):
    o = signup(client); ids = world(o)
    c, tid, *_ = resident(client, o, ids, "rita@example.com", "7A")
    assert o.get(f"/api/tenants/{tid}/resident-access").json()["active"] is True
    assert o.post(f"/api/tenants/{tid}/resident-access/revoke").status_code == 200
    assert c.get("/api/resident/me").status_code == 401
    assert c.post("/api/resident/login", json={"email": "rita@example.com", "password": PW}).status_code == 401


def test_moved_out_or_archived_tenant_loses_portal_access(client):
    o = signup(client); ids = world(o)
    c, tid, *_ = resident(client, o, ids, "rita@example.com", "7A")
    assert o.post(f"/api/tenants/{tid}/archive").status_code == 200
    assert c.get("/api/resident/me").status_code == 403


def test_assistant_quotes_only_resident_visible_documents_for_own_property(client):
    o = signup(client); ids = world(o)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    def doc(name, text, **form): return o.post("/api/knowledge/documents", files={"file": (name, text, "text/plain")}, data=form)
    doc("trash.txt", b"Trash and recycling bins are collected every Tuesday morning; put them out the night before.", resident_visible="true")
    doc("elm.txt", b"Elm Court trash is collected on Fridays at the side gate of the building complex.", resident_visible="true", property_id=str(p2["id"]))
    doc("internal.txt", b"Internal: trash vendor contract renewal price is confidential and must not be shared with residents.")
    doc("oak.txt", b"Oak Plaza trash room code changes monthly and the manager posts it in the lobby noticeboard.", resident_visible="true", property_id=str(ids["property"]))
    c, *_ = resident(client, o, ids, "rita@example.com", "7A")
    out = c.post("/api/resident/assistant", json={"question": "when is trash collected"}, headers=H(c)).json()
    txt = " ".join(a["text"] for a in out["answers"])
    assert "Tuesday" in txt and "Fridays" not in txt and "confidential" not in txt
    assert out["suggested_report"] is None
    # nothing found -> a draft the resident must submit themselves
    none = c.post("/api/resident/assistant", json={"question": "the dishwasher is broken"}, headers=H(c)).json()
    assert none["answers"] == [] and none["suggested_report"]["description"] == "the dishwasher is broken"
    assert c.get("/api/resident/reports").json()["items"] == []            # the assistant itself never submits anything
    # status questions return only the resident's own reports
    c.post("/api/resident/reports", json={"title": "Dishwasher broken", "description": "The dishwasher does not drain at all."}, headers=H(c))
    st = c.post("/api/resident/assistant", json={"question": "what is the status of my request"}, headers=H(c)).json()
    assert [x["title"] for x in st["your_reports"]] == ["Dishwasher broken"]


def test_emergency_wording_gets_a_safety_notice_not_a_promise(client):
    o = signup(client); ids = world(o)
    c, *_ = resident(client, o, ids, "rita@example.com", "7A")
    out = c.post("/api/resident/assistant", json={"question": "I smell gas in the kitchen"}, headers=H(c)).json()
    assert "emergency number" in out["notice"]
    r = c.post("/api/resident/reports", json={"title": "Smell of gas", "description": "There is a strong smell of gas in my kitchen."}, headers=H(c)).json()
    assert "emergency number" in r["safety_notice"]


def test_resident_actions_are_audited_without_question_text(client):
    o = signup(client); ids = world(o)
    c, *_ = resident(client, o, ids, "rita@example.com", "7A")
    c.post("/api/resident/assistant", json={"question": "secretword789 please"}, headers=H(c))
    c.post("/api/resident/reports", json={"title": "Leaking tap", "description": "The bathroom tap leaks constantly."}, headers=H(c))
    with SessionLocal() as db:
        acts = db.scalars(select(ActivityLog)).all()
    assert {"resident.account_created", "resident.assistant_asked", "resident.report_submitted"} <= {a.action for a in acts}
    assert all("secretword789" not in a.summary for a in acts)


def test_csrf_header_required_for_resident_cookie_writes(client):
    o = signup(client); ids = world(o)
    c, *_ = resident(client, o, ids, "rita@example.com", "7A")
    assert c.post("/api/resident/reports", json={"title": "Leaking tap", "description": "The bathroom tap leaks constantly."}).status_code == 403


def test_invite_tokens_are_not_written_to_the_access_log(client, caplog):
    import logging
    o = signup(client); ids = world(o)
    with caplog.at_level(logging.INFO, logger="propvera"):
        c, tid, uid, raw = resident(client, o, ids, "rita@example.com", "7A")
        client.get(f"/api/invitations/by-token/{raw}")
    mine = [r for r in caplog.records if r.name == "propvera"]  # (the test client's own logger prints URLs; the server does not)
    assert mine and all(raw not in r.getMessage() for r in mine)
    assert any("/invitations/[token]" in r.getMessage() for r in mine)
