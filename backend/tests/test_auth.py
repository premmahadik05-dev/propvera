import jwt
import pytest
from datetime import datetime, timedelta, timezone

from app import config
from app.security import create_token
from conftest import PW, Api, add_member, signup, world


def test_signup_sets_httponly_cookie_and_web_client_gets_no_token(client):
    r = client.post("/api/auth/signup", json={"org_name": "A", "name": "Al", "email": "al@a.example.com", "password": PW},
                    headers={"x-propvera-client": "web"})
    assert r.status_code == 201
    assert "access_token" not in r.json()  # the browser never sees the token
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and config.COOKIE_NAME in cookie


def test_cookie_session_requires_csrf_header_for_writes(client):
    client.post("/api/auth/signup", json={"org_name": "A", "name": "Al", "email": "al@a.example.com", "password": PW},
                headers={"x-propvera-client": "web"})
    assert client.get("/api/auth/me").status_code == 200  # reads work with the cookie alone
    p = {"name": "P", "address_line1": "1 St", "city": "Austin", "region": "TX", "postal_code": "78701"}
    assert client.post("/api/properties", json=p).status_code == 403  # cross-site style write: no header
    assert client.post("/api/properties", json=p, headers={"x-propvera-client": "web"}).status_code == 201


def test_logout_clears_cookie(client):
    client.post("/api/auth/signup", json={"org_name": "A", "name": "Al", "email": "al@a.example.com", "password": PW},
                headers={"x-propvera-client": "web"})
    assert client.post("/api/auth/logout", headers={"x-propvera-client": "web"}).status_code == 204
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401


def test_protected_routes_need_login(client):
    for url in ("/api/properties", "/api/requests", "/api/dashboard", "/api/work-orders", "/api/org/activity",
                "/api/notifications", "/api/approvals", "/api/reports/requests"):
        assert client.get(url).status_code == 401, url


@pytest.mark.parametrize("pw,fragment", [("short1", "10"), ("password1234", "common"), ("Password123!", "common"),
                                         ("1234567890123", "mix"), ("abcdefghijkl", "mix")])
def test_password_policy(client, pw, fragment):
    r = client.post("/api/auth/signup", json={"org_name": "A", "name": "Al", "email": "al@a.example.com", "password": pw})
    assert r.status_code == 422 and fragment in r.json()["detail"].lower()


def test_password_cannot_contain_email_and_duplicate_email(client):
    r = client.post("/api/auth/signup", json={"org_name": "A", "name": "Al", "email": "maplewood@a.example.com",
                                              "password": "maplewood@a.example.com"})
    assert r.status_code == 422
    signup(client, email="dup@a.example.com")
    r = client.post("/api/auth/signup", json={"org_name": "B", "name": "Bo", "email": "DUP@a.example.com", "password": PW})
    assert r.status_code == 409


def test_login_generic_error_and_lockout(client):
    signup(client, email="al@a.example.com")
    bad = client.post("/api/auth/login", json={"email": "al@a.example.com", "password": "wrong-password-1"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@a.example.com", "password": "wrong-password-1"})
    assert bad.status_code == unknown.status_code == 401 and bad.json() == unknown.json()  # no account enumeration
    for _ in range(config.AUTH_RATE_LIMIT_PER_15MIN):
        client.post("/api/auth/login", json={"email": "al@a.example.com", "password": "wrong-password-1"})
    r = client.post("/api/auth/login", json={"email": "al@a.example.com", "password": PW})
    assert r.status_code == 429  # locked even for the right password until the window passes


def test_password_change_revokes_other_sessions(client):
    o = signup(client)
    old = o.token
    r = o.post("/api/auth/password", {"current_password": PW, "new_password": "NewHorse-Battery9"})
    assert r.status_code in (200, 204), r.text
    assert Api(client, old).get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"email": o.email, "password": "NewHorse-Battery9"}).status_code == 200


def test_wrong_current_password_rejected(client):
    o = signup(client)
    assert o.post("/api/auth/password", {"current_password": "nope-nope-nope1", "new_password": "NewHorse-Battery9"}).status_code in (400, 401, 403, 422)


def test_sign_out_everywhere(client):
    o = signup(client)
    second = client.post("/api/auth/login", json={"email": o.email, "password": PW}).json()["access_token"]
    assert o.post("/api/auth/sign-out-everywhere").status_code == 204
    assert Api(client, second).get("/api/auth/me").status_code == 401
    assert o.get("/api/auth/me").status_code == 401


def test_expired_and_forged_tokens_rejected(client):
    o = signup(client)
    me = o.get("/api/auth/me").json()
    expired = jwt.encode({"sub": str(me["user"]["id"]), "org": o.org_id, "tv": 0,
                          "exp": datetime.now(timezone.utc) - timedelta(minutes=1)}, config.JWT_SECRET, algorithm="HS256")
    r = Api(client, expired).get("/api/auth/me")
    assert r.status_code == 401 and "expired" in r.json()["detail"].lower()
    forged = jwt.encode({"sub": str(me["user"]["id"]), "org": o.org_id, "tv": 0,
                         "exp": datetime.now(timezone.utc) + timedelta(hours=1)}, "not-the-secret", algorithm="HS256")
    assert Api(client, forged).get("/api/auth/me").status_code == 401
    assert Api(client, "garbage").get("/api/auth/me").status_code == 401


def test_suspended_member_loses_access_immediately(client):
    o = signup(client)
    staff = add_member(o, "staff")
    uid = staff.get("/api/auth/me").json()["user"]["id"]
    assert o.patch(f"/api/org/members/{uid}", {"status": "suspended"}).status_code == 200
    assert staff.get("/api/auth/me").status_code == 401


def test_invitation_flow_single_use_and_revocation(client):
    o = signup(client)
    inv = o.ok("post", "/api/invitations", {"email": "new@a.example.com", "role": "property_manager"})
    raw = inv["invite_path"].rsplit("/", 1)[1]
    info = client.get(f"/api/invitations/by-token/{raw}").json()
    assert info["email"] == "new@a.example.com" and info["existing_account"] is False
    ok = client.post(f"/api/invitations/by-token/{raw}/accept", json={"name": "New", "password": PW})
    assert ok.status_code == 200 and ok.json()["role"] == "property_manager"
    assert client.post(f"/api/invitations/by-token/{raw}/accept", json={"name": "New", "password": PW}).status_code == 404
    inv2 = o.ok("post", "/api/invitations", {"email": "later@a.example.com", "role": "staff"})
    assert o.delete(f"/api/invitations/{inv2['id']}").status_code == 204
    assert client.get("/api/invitations/by-token/" + inv2["invite_path"].rsplit("/", 1)[1]).status_code == 404
    assert o.post("/api/invitations", {"email": "new@a.example.com", "role": "staff"}).status_code == 409  # already a member


def test_invite_for_existing_user_needs_their_password_and_org_switch(client):
    a = signup(client, "Org A", "a@a.example.com")
    b = signup(client, "Org B", "b@b.example.com")
    inv = b.ok("post", "/api/invitations", {"email": "a@a.example.com", "role": "staff"})
    raw = inv["invite_path"].rsplit("/", 1)[1]
    assert client.post(f"/api/invitations/by-token/{raw}/accept", json={"password": "wrong-password-1"}).status_code == 401
    r = client.post(f"/api/invitations/by-token/{raw}/accept", json={"password": PW})
    assert r.status_code == 200 and len(r.json()["memberships"]) == 2
    client.cookies.clear()
    tok = r.json()["access_token"]
    t = Api(client, tok)
    assert t.get("/api/auth/me").json()["role"] == "staff"
    sw = t.post("/api/auth/switch-org", {"org_id": a.org_id})
    assert sw.status_code == 200 and sw.json()["role"] == "owner"
    assert t.post("/api/auth/switch-org", {"org_id": 9999}).status_code in (403, 404)


def test_me_lists_capabilities_by_role(client):
    o = signup(client)
    assert "users.manage" in o.get("/api/auth/me").json()["capabilities"]
    staff = add_member(o, "staff")
    caps = staff.get("/api/auth/me").json()["capabilities"]
    assert "users.manage" not in caps and "records.view" in caps
