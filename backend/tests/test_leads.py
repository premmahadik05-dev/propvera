"""Demo requests (public form) and the lead admin screens."""
import jwt
import pytest
from sqlalchemy import text

from app import config
from app.db import engine
from conftest import add_member, signup

GOOD = {"name": "Dana Rivers", "email": "Dana@Acme-Homes.example.com", "company": "Acme Homes", "job_title": "Operations Director",
        "property_count": 40, "message": "We manage 40 properties and want to see the work-order flow."}


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(config, "LEAD_MIN_FILL_SECONDS", 0)


def tok(client):
    return client.get("/api/public/demo-request/form").json()["token"]


def submit(client, **over):
    body = {**GOOD, "token": tok(client), **over}
    return client.post("/api/public/demo-request", json=body)


def count():
    with engine.connect() as c:
        return c.execute(text("select count(*) from leads")).scalar()


def test_successful_submission_stores_only_requested_fields(client):
    r = submit(client)
    assert r.status_code == 201 and r.json()["received"] is True
    assert "dana" not in r.text.lower() and "id" not in r.json()  # nothing about the lead comes back
    with engine.connect() as c:
        row = c.execute(text("select * from leads")).mappings().one()
    assert row["email"] == "dana@acme-homes.example.com" and row["status"] == "new" and row["property_count"] == 40
    assert not any(k in row for k in ("ip", "ip_address", "user_agent"))


def test_optional_fields_may_be_missing(client):
    b = {k: v for k, v in GOOD.items() if k not in ("job_title", "property_count")}
    assert client.post("/api/public/demo-request", json={**b, "token": tok(client)}).status_code == 201


@pytest.mark.parametrize("over", [
    {"name": ""}, {"name": "A"}, {"email": "not-an-email"}, {"email": ""}, {"company": ""}, {"message": ""}, {"message": "short"},
    {"message": "x" * 2001}, {"property_count": 0}, {"property_count": "many"}, {"name": "x" * 121},
    {"message": "see http://a.example http://b.example http://c.example now please"},
])
def test_invalid_input_is_rejected_and_nothing_stored(client, over):
    assert submit(client, **over).status_code == 422 and count() == 0


def test_missing_required_fields(client):
    assert client.post("/api/public/demo-request", json={"token": tok(client)}).status_code == 422


def test_html_and_control_characters_are_stored_as_plain_text(client):
    submit(client, name="Dana <b>R</b>\x00iv", message="<script>alert(1)</script> please call me back\x07")
    with engine.connect() as c:
        row = c.execute(text("select name, message from leads")).mappings().one()
    assert "\x00" not in row["name"] and "\x07" not in row["message"]  # control chars stripped (HTML is never rendered by the admin UI)


def test_honeypot_looks_like_success_but_stores_nothing(client):
    r = submit(client, website="http://spam.example")
    assert r.status_code == 201 and count() == 0


def test_bad_forged_or_expired_token(client, monkeypatch):
    assert client.post("/api/public/demo-request", json={**GOOD, "token": "x" * 20}).status_code == 400
    forged = jwt.encode({"aud": "propvera-demo-form", "iat": 1}, "wrong-secret", algorithm="HS256")
    assert client.post("/api/public/demo-request", json={**GOOD, "token": forged}).status_code == 400
    old = jwt.encode({"aud": "propvera-demo-form", "iat": 1}, config.JWT_SECRET, algorithm="HS256")
    r = client.post("/api/public/demo-request", json={**GOOD, "token": old})
    assert r.status_code == 400 and r.json()["code"] == "form_expired"
    other = jwt.encode({"aud": "something-else", "iat": 9999999999}, config.JWT_SECRET, algorithm="HS256")
    assert client.post("/api/public/demo-request", json={**GOOD, "token": other}).status_code == 400
    assert count() == 0


def test_submitting_too_fast_is_rejected(client, monkeypatch):
    monkeypatch.setattr(config, "LEAD_MIN_FILL_SECONDS", 60)
    r = submit(client)
    assert r.status_code == 400 and r.json()["code"] == "too_fast" and count() == 0


def test_exact_repeat_does_not_create_a_second_lead(client):
    assert submit(client).status_code == 201 and submit(client).status_code == 201
    assert submit(client, email="DANA@acme-homes.example.com").status_code == 201
    assert count() == 1


def test_per_email_daily_limit(client):
    for i in range(3):
        assert submit(client, message=f"Different message number {i} about our portfolio").status_code == 201
    r = submit(client, message="A fourth different message about the portfolio")
    assert r.status_code == 429 and r.json()["code"] == "email_limit" and count() == 3


def test_per_ip_limit(client, monkeypatch):
    monkeypatch.setattr(config, "LEADS_PER_IP_PER_HOUR", 2)
    for i in range(2):
        assert submit(client, email=f"p{i}@example.com").status_code == 201
    r = submit(client, email="p9@example.com")
    assert r.status_code == 429 and r.json()["code"] == "rate_limited" and r.headers["retry-after"]


def test_daily_total_cap(client, monkeypatch):
    monkeypatch.setattr(config, "LEADS_TOTAL_PER_DAY", 1)
    assert submit(client, email="a@example.com").status_code == 201
    r = submit(client, email="b@example.com")
    assert r.status_code == 503 and r.json()["code"] == "busy"


def test_database_failure_is_a_clean_error_not_a_crash(client, monkeypatch):
    from sqlalchemy.orm import Session
    def boom(self, *a, **k): raise RuntimeError("db down")
    monkeypatch.setattr(Session, "commit", boom)
    c = type(client)(client.app, raise_server_exceptions=False)
    r = c.post("/api/public/demo-request", json={**GOOD, "token": c.get("/api/public/demo-request/form").json()["token"]})
    assert r.status_code == 500 and "db down" not in r.text and "Traceback" not in r.text


# ------------------------------- admin -------------------------------
def seed(client, n=3):
    for i in range(n):
        assert submit(client, email=f"lead{i}@co{i}.example.com", company=f"Company {i}", name=f"Person {i}", message=f"Message {i} about maintenance software").status_code == 201


def operator(client):
    return signup(client, "Operator Co", "op@operator.example.com")  # first organization, its Owner


def test_admin_endpoints_require_sign_in(client):
    seed(client, 1)
    for m, u in [("get", "/api/leads"), ("get", "/api/leads/1"), ("patch", "/api/leads/1"), ("get", "/api/leads/access")]:
        assert getattr(client, m)(u).status_code == 401


def test_customer_organization_owner_cannot_see_leads(client):
    op = operator(client); seed(client, 1)
    other = signup(client, "Customer Co", "boss@customer.example.com")
    assert other.get("/api/leads").status_code == 403
    assert other.get("/api/leads/1").status_code == 403
    assert other.patch("/api/leads/1", {"status": "closed"}).status_code == 403
    assert other.get("/api/leads/access").json() == {"allowed": False}
    assert op.get("/api/leads/access").json() == {"allowed": True}


def test_operator_roles_other_than_owner_are_refused(client):
    op = operator(client); seed(client, 1)
    for role in ("admin", "property_manager", "maintenance_coordinator", "staff"):
        assert add_member(op, role).get("/api/leads").status_code == 403


def test_configured_admin_list_overrides_default(client, monkeypatch):
    op = operator(client); seed(client, 1)
    cust = signup(client, "Customer Co", "boss@customer.example.com")
    monkeypatch.setattr(config, "LEAD_ADMIN_EMAILS", ["boss@customer.example.com"])
    assert cust.get("/api/leads").status_code == 200 and op.get("/api/leads").status_code == 403
    monkeypatch.setattr(config, "LEAD_ADMIN_EMAILS", ["staff@x.example.com"])
    st = add_member(cust, "staff", "staff@x.example.com")
    assert st.get("/api/leads").status_code == 403  # listed, but the role must still be Owner or Administrator


def test_list_detail_search_filter_paginate(client):
    op = operator(client); seed(client, 3)
    j = op.get("/api/leads").json()
    assert j["total"] == 3 and j["counts"] == {"new": 3, "contacted": 0, "qualified": 0, "closed": 0} and "message" not in j["items"][0]
    assert op.get("/api/leads", params={"q": "company 1"}).json()["total"] == 1
    assert op.get("/api/leads", params={"q": "LEAD2@"}).json()["total"] == 1
    assert op.get("/api/leads", params={"q": "nomatch"}).json()["total"] == 0
    assert op.get("/api/leads", params={"per_page": 2, "page": 2}).json()["items"].__len__() == 1
    lid = j["items"][0]["id"]
    d = op.get(f"/api/leads/{lid}").json()
    assert d["message"] and d["internal_notes"] == "" and d["status"] == "new"
    assert op.get("/api/leads/99999").status_code == 404
    assert op.get("/api/leads", params={"status": "bogus"}).status_code == 422


def test_status_and_notes_update(client):
    op = operator(client); seed(client, 2)
    lid = op.get("/api/leads").json()["items"][0]["id"]
    for s in ("contacted", "qualified", "closed", "new"):
        assert op.patch(f"/api/leads/{lid}", {"status": s}).json()["status"] == s
    d = op.patch(f"/api/leads/{lid}", {"status": "contacted", "internal_notes": "Called Tue, wants pricing."}).json()
    assert d["internal_notes"] == "Called Tue, wants pricing."
    assert op.get("/api/leads", params={"status": "contacted"}).json()["total"] == 1
    assert op.patch(f"/api/leads/{lid}", {"status": "won"}).status_code == 422
    assert op.patch(f"/api/leads/{lid}", {}).status_code == 422
    assert op.patch(f"/api/leads/{lid}", {"internal_notes": "x" * 5001}).status_code == 422


def test_no_public_endpoint_returns_lead_data(client):
    seed(client, 1)
    for u in ("/api/public/demo-request", "/api/public/demo-request/form", "/api/public/ai-demo"):
        r = client.get(u)
        assert "lead0@co0" not in r.text
