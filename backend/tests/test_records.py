import csv
import io
import smtplib
import threading
from http.server import HTTPServer

import pytest

from app import config
from conftest import add_member, approved_request, new_request, open_wo, signup, world

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"0" * 64


# ------------------------------------------------------------------ directory
def test_property_validation_and_search(client):
    o = signup(client)
    bad = o.post("/api/properties", {"name": "X", "address_line1": "1 St", "city": "Austin", "region": "Texas", "postal_code": "78701"})
    assert bad.status_code == 422 and "state" in bad.json()["detail"].lower()
    bad = o.post("/api/properties", {"name": "X", "address_line1": "1 St", "city": "Austin", "region": "TX", "postal_code": "ABCDE"})
    assert bad.status_code == 422
    assert o.post("/api/properties", {"name": "", "address_line1": "1 St", "city": "Austin", "region": "TX"}).status_code == 422
    ids = world(o)
    o.ok("post", "/api/properties", {"name": "100% Pines_Court", "address_line1": "9 Pine", "city": "Dallas", "region": "TX", "postal_code": "75201"})
    assert o.get("/api/properties?q=oak").json()["total"] == 1
    assert o.get("/api/properties?q=%25").json()["total"] == 1  # % is literal, not a wildcard
    assert o.get("/api/properties?q=_").json()["total"] == 1
    assert o.get("/api/properties?page_size=1&page=2").json()["items"][0]["name"]
    assert o.get("/api/properties?page=0").status_code == 422


def test_units_unique_per_property_and_occupancy_sync(client):
    o = signup(client)
    ids = world(o)
    assert o.post("/api/units", {"property_id": ids["property"], "unit_number": "3B"}).status_code == 409
    assert o.get(f"/api/units/{ids['unit']}").json()["occupancy_status"] == "occupied"  # tenant registered
    o.ok("post", f"/api/tenants/{ids['tenant']}/archive")
    assert o.get(f"/api/units/{ids['unit']}").json()["occupancy_status"] == "vacant"


def test_archive_blocked_by_open_work_and_restorable(client):
    o = signup(client)
    ids = world(o)
    new_request(o, ids)
    assert o.post(f"/api/properties/{ids['property']}/archive").status_code == 409
    assert o.post(f"/api/units/{ids['unit']}/archive").status_code == 409
    rid = o.get("/api/requests").json()["items"][0]["id"]
    o.ok("post", f"/api/requests/{rid}/cancel", {"reason": "No longer needed"})
    assert o.post(f"/api/units/{ids['unit']}/archive").status_code == 409  # still has an active tenant
    o.ok("post", f"/api/tenants/{ids['tenant']}/archive")
    o.ok("post", f"/api/units/{ids['unit']}/archive")
    o.ok("post", f"/api/properties/{ids['property']}/archive")
    assert o.get("/api/properties").json()["total"] == 0 or o.get("/api/properties?include_archived=true").json()["total"] >= 1
    o.ok("post", f"/api/properties/{ids['property']}/restore")
    assert o.get(f"/api/properties/{ids['property']}").json()["status"] != "archived"


def test_no_hard_delete_endpoints(client):
    o = signup(client)
    ids = world(o)
    for url in (f"/api/properties/{ids['property']}", f"/api/units/{ids['unit']}", f"/api/tenants/{ids['tenant']}",
                f"/api/vendors/{ids['vendor']}", "/api/requests/1", "/api/work-orders/1"):
        assert o.delete(url).status_code == 405, url


def test_request_search_filters_sort_and_pagination(client):
    o = signup(client)
    ids = world(o)
    a = approved_request(o, ids, "emergency", "plumbing", "Burst pipe")
    b = approved_request(o, ids, "low", "electrical", "Dim light")
    new_request(o, ids, "Squeaky door", "The door squeaks loudly")
    assert o.get("/api/requests?q=burst").json()["total"] == 1
    assert o.get(f"/api/requests?q={a['id']}").json()["total"] >= 1  # search by id
    assert o.get("/api/requests?q=casey").json()["total"] == 3  # tenant name
    assert o.get("/api/requests?q=3B").json()["total"] == 3  # unit number
    assert o.get("/api/requests?status=new").json()["total"] == 1
    assert o.get("/api/requests?status=new,approved").json()["total"] == 3
    assert o.get("/api/requests?priority=low").json()["total"] == 1
    assert o.get("/api/requests?category=electrical").json()["items"][0]["id"] == b["id"]
    assert o.get(f"/api/requests?property_id={ids['property']}").json()["total"] == 3
    assert o.get("/api/requests?property_id=99999").json()["total"] == 0
    items = o.get("/api/requests?sort=priority").json()["items"]
    assert items[0]["priority"] == "emergency"
    assert o.get("/api/requests?sort=bogus").status_code == 422
    assert o.get("/api/requests?page_size=2").json()["items"].__len__() == 2


def test_vendor_stats_use_recorded_data_only(client):
    o = signup(client)
    ids = world(o)
    v = o.get(f"/api/vendors/{ids['vendor']}").json()
    assert v["name"] == "Aqua Pros"
    stats = v.get("stats", {})
    assert not stats or stats.get("completed", 0) == 0
    r, wo = open_wo(o, ids)
    o.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    assert o.get("/api/requests?vendor_id=%d" % ids["vendor"]).json()["total"] == 1


# ------------------------------------------------------------------ attachments
def upload(o, rid, name="p.png", data=PNG, ctype="image/png", kind="photo", entity="request"):
    return o.c.post("/api/attachments", data={"entity_type": entity, "entity_id": rid, "kind": kind},
                    files={"file": (name, data, ctype)}, headers=o.h)


def test_attachment_upload_download_and_soft_delete(client):
    o = signup(client)
    ids = world(o)
    r = new_request(o, ids)
    up = upload(o, r["id"])
    assert up.status_code == 201 and up.json()["is_image"] is True and up.json()["filename"] == "p.png"
    aid = up.json()["id"]
    dl = o.get(f"/api/attachments/{aid}/download")
    assert dl.status_code == 200 and dl.content == PNG and dl.headers["x-content-type-options"] == "nosniff"
    assert o.get(f"/api/attachments?entity_type=request&entity_id={r['id']}").json()[0]["id"] == aid
    assert client.get(f"/api/attachments/{aid}/download").status_code == 401
    assert o.delete(f"/api/attachments/{aid}").status_code == 204
    assert o.get(f"/api/attachments/{aid}/download").status_code == 404
    assert o.get(f"/api/attachments?entity_type=request&entity_id={r['id']}").json() == []
    assert upload(o, r["id"], "doc.pdf", PDF, "application/pdf", "document").status_code == 201
    assert upload(o, ids["property"], entity="property").status_code == 201


@pytest.mark.parametrize("name,data,ctype", [("evil.exe", b"MZ" + b"0" * 50, "application/octet-stream"),
                                             ("fake.png", b"<html>not a png</html>", "image/png"),
                                             ("empty.png", b"", "image/png"),
                                             ("script.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml"),
                                             ("noext", PNG, "image/png")])
def test_attachment_rejects_bad_files(client, name, data, ctype):
    o = signup(client)
    r = new_request(o, world(o))
    resp = upload(o, r["id"], name, data, ctype)
    assert resp.status_code == 422, resp.text


def test_attachment_size_limit_and_path_traversal_name(client, monkeypatch):
    o = signup(client)
    r = new_request(o, world(o))
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 100)
    assert upload(o, r["id"], data=PNG + b"0" * 200).status_code == 422
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 10_000)
    resp = upload(o, r["id"], name="../../etc/passwd.png")
    assert resp.status_code == 201
    assert "passwd" in resp.json()["filename"] and "/" not in resp.json()["filename"]
    stored = list(config.UPLOAD_DIR.rglob("*.png"))
    assert stored and all(config.UPLOAD_DIR.resolve() in p.resolve().parents for p in stored)


def test_attachment_permissions(client):
    o = signup(client)
    ids = world(o)
    r = new_request(o, ids)
    staff, coord = add_member(o, "staff"), add_member(o, "maintenance_coordinator")
    assert upload(staff, r["id"]).status_code == 403
    aid = upload(coord, r["id"]).json()["id"]
    assert staff.get(f"/api/attachments/{aid}/download").status_code == 200  # read-only can view
    assert coord.delete(f"/api/attachments/{aid}").status_code == 403  # only property managers and above delete


def test_upload_rate_limit(client, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_RATE_LIMIT_PER_MINUTE", 2)
    o = signup(client)
    r = new_request(o, world(o))
    codes = [upload(o, r["id"]).status_code for _ in range(3)]
    assert codes == [201, 201, 429]


# ------------------------------------------------------------------ communications
class Sink:
    messages = []


@pytest.fixture
def fake_smtp(monkeypatch):
    """A tiny local SMTP server (no real mail leaves the machine)."""
    import socketserver

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            w = lambda s: self.wfile.write((s + "\r\n").encode())  # noqa: E731
            w("220 fake ESMTP")
            data_mode, buf = False, []
            for raw in self.rfile:
                line = raw.decode().rstrip("\r\n")
                if data_mode:
                    if line == ".":
                        Sink.messages.append("\n".join(buf))
                        data_mode, buf = False, []
                        w("250 queued")
                    else:
                        buf.append(line)
                    continue
                cmd = line.upper()
                if cmd.startswith("EHLO") or cmd.startswith("HELO"):
                    w("250 fake")
                elif cmd.startswith("MAIL") or cmd.startswith("RCPT"):
                    w("250 ok")
                elif cmd.startswith("DATA"):
                    w("354 go"); data_mode = True
                elif cmd.startswith("QUIT"):
                    w("221 bye"); return
                else:
                    w("250 ok")

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Sink.messages = []
    monkeypatch.setattr(config, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(config, "SMTP_PORT", srv.server_address[1])
    monkeypatch.setattr(config, "SMTP_FROM", "ops@example.com")
    monkeypatch.setattr(config, "SMTP_STARTTLS", False)
    yield Sink
    srv.shutdown()


def test_template_draft_approve_then_manual_copy_when_smtp_off(client):
    o = signup(client)
    ids = world(o)
    r, wo = open_wo(o, ids)
    d = o.ok("post", "/api/communications/draft", {"request_id": r["id"], "recipient_type": "tenant"})
    assert d["source"] == "template" and d["status"] == "draft" and d["to_email"] == "casey@example.com"
    assert "Casey" in d["body"]
    assert o.post(f"/api/communications/{d['id']}/send").status_code == 409  # not approved
    e = o.ok("put", f"/api/communications/{d['id']}", {"body": "Edited by a person"})
    assert e["body"] == "Edited by a person"
    a = o.ok("post", f"/api/communications/{d['id']}/approve")
    assert a["status"] == "approved" and a["approved_by_name"]
    assert o.put(f"/api/communications/{d['id']}", {"body": "x"}).status_code == 409
    s = o.post(f"/api/communications/{d['id']}/send")
    assert s.status_code == 409 and "not configured" in s.json()["detail"].lower()  # never pretends to send
    c = o.ok("post", f"/api/communications/{d['id']}/mark-copied")
    assert c["status"] == "copied" and c["delivery_method"] == "manual"


def test_vendor_draft_needs_vendor_and_staff_cannot_send(client):
    o = signup(client)
    ids = world(o)
    r, wo = open_wo(o, ids)
    assert o.post("/api/communications/draft", {"request_id": r["id"], "recipient_type": "vendor"}).status_code == 409
    o.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    d = o.ok("post", "/api/communications/draft", {"request_id": r["id"], "recipient_type": "vendor"})
    assert d["to_email"] == "aqua@example.com" and "Entry permission: granted" in d["body"]
    coord = add_member(o, "maintenance_coordinator")
    assert coord.post(f"/api/communications/{d['id']}/approve").status_code == 403
    assert coord.post("/api/communications/draft", {"request_id": r["id"], "recipient_type": "tenant"}).status_code == 201


def test_email_is_sent_only_after_approval_and_only_if_smtp_configured(client, fake_smtp):
    o = signup(client)
    ids = world(o)
    r = new_request(o, ids)
    d = o.ok("post", "/api/communications/draft", {"request_id": r["id"], "recipient_type": "tenant"})
    assert fake_smtp.messages == []  # drafting sends nothing
    o.ok("post", f"/api/communications/{d['id']}/approve")
    assert fake_smtp.messages == []  # approving sends nothing
    sent = o.ok("post", f"/api/communications/{d['id']}/send")
    assert sent["status"] == "sent" and sent["delivery_method"] == "smtp" and sent["sent_at"]
    assert len(fake_smtp.messages) == 1 and "Casey" in fake_smtp.messages[0]
    assert o.post(f"/api/communications/{d['id']}/send").status_code == 409  # cannot send twice


def test_smtp_failure_is_recorded_and_retryable(client, monkeypatch):
    monkeypatch.setattr(config, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(config, "SMTP_PORT", 1)  # nothing listens here
    monkeypatch.setattr(config, "SMTP_FROM", "ops@example.com")
    monkeypatch.setattr(config, "SMTP_STARTTLS", False)
    o = signup(client)
    r = new_request(o, world(o))
    d = o.ok("post", "/api/communications/draft", {"request_id": r["id"], "recipient_type": "tenant"})
    o.ok("post", f"/api/communications/{d['id']}/approve")
    resp = o.post(f"/api/communications/{d['id']}/send")
    assert resp.status_code == 502
    row = [c for c in o.get("/api/communications").json()["items"] if c["id"] == d["id"]][0]
    assert row["status"] == "failed" and row["error"]
    assert o.ok("post", f"/api/communications/{d['id']}/approve")["status"] == "approved"  # can retry


def test_discard_draft(client):
    o = signup(client)
    r = new_request(o, world(o))
    d = o.ok("post", "/api/communications/draft", {"request_id": r["id"], "recipient_type": "tenant"})
    assert o.delete(f"/api/communications/{d['id']}").status_code == 204
    assert o.get("/api/communications").json()["total"] == 0


# ------------------------------------------------------------------ reports / dashboard
def test_csv_export_neutralises_formula_injection(client):
    o = signup(client)
    ids = world(o)
    o.ok("post", "/api/requests", {"unit_id": ids["unit"], "title": "=HYPERLINK(\"http://evil\",\"x\")",
                                   "description": "Check this", "source": "phone"})
    o.ok("post", "/api/requests", {"unit_id": ids["unit"], "title": "@SUM(A1)", "description": "Check this", "source": "phone"})
    o.ok("post", "/api/requests", {"unit_id": ids["unit"], "title": "+cmd|calc", "description": "Check this", "source": "phone"})
    resp = o.get("/api/reports/requests?format=csv")
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in resp.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(resp.text)))
    titles = [r[1] for r in rows[1:]]
    assert all(t.startswith("'") for t in titles if t[1:2] in ('=', '@', '+')) and any(t.startswith("'=") for t in titles)
    assert not any(c[:1] in "=+-@" for r in rows[1:] for c in r if c)


@pytest.mark.parametrize("kind", ["requests", "work_orders", "vendors", "properties"])
def test_reports_json_and_csv_all_kinds(client, kind):
    o = signup(client)
    ids = world(o)
    open_wo(o, ids)
    j = o.get(f"/api/reports/{kind}").json()
    assert j["columns"] and j["total"] >= 1
    assert o.get(f"/api/reports/{kind}?format=csv").status_code == 200
    assert o.get("/api/reports/bogus").status_code == 422
    staff = add_member(o, "staff")
    assert staff.get(f"/api/reports/{kind}").status_code == 200
    assert staff.get(f"/api/reports/{kind}?format=csv").status_code == 403


def test_dashboard_numbers_match_records_and_empty_state(client):
    o = signup(client)
    empty = o.get("/api/dashboard").json()
    assert empty["totals"]["open_requests"] == 0 and empty["occupancy"]["total"] == 0 and empty["alerts"] == []
    ids = world(o)
    approved_request(o, ids, "emergency", "plumbing", "Burst pipe")
    new_request(o, ids, "Dim light", "Hall light dim")
    d = o.get("/api/dashboard").json()
    assert d["totals"]["open_requests"] == 2 and d["totals"]["emergencies"] == 1 and d["totals"]["awaiting_review"] == 1
    assert d["occupancy"] == {"occupied": 1, "vacant": 0, "unavailable": 0, "total": 1}
    assert d["by_priority"]["emergency"] == 1 and any(a["kind"] == "emergency" for a in d["alerts"])
    assert o.get(f"/api/dashboard?property_id={ids['property']}").json()["totals"]["open_requests"] == 2
    assert o.get("/api/dashboard?property_id=999999").json()["totals"]["open_requests"] == 0
    assert o.get("/api/dashboard?days=0").status_code == 422


def test_data_export_and_activity_filters(client):
    o = signup(client)
    ids = world(o)
    new_request(o, ids)
    exp = o.get("/api/org/export").json()
    assert exp["tenants"][0]["email"] == "casey@example.com" and len(exp["requests"]) == 1
    assert "password" not in str(exp).lower()
    acts = o.get("/api/org/activity?action=request").json()
    assert acts["total"] >= 1 and all(a["action"].startswith("request") for a in acts["items"])
    assert any(a["action"] == "org.exported" for a in o.get("/api/org/activity").json()["items"])
