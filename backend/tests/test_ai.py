import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app import ai, config
from conftest import add_member, new_request, signup, world


class FakeAnthropic(BaseHTTPRequestHandler):
    """Local stand-in for api.anthropic.com: exercises the real SDK request/parse path offline.
    This is NOT the live Anthropic service; live behaviour is untested without a real key."""
    mode = "ok"
    bodies: list = []

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("content-length", 0))
        body = json.loads(self.rfile.read(n))
        FakeAnthropic.bodies.append(body)
        m = FakeAnthropic.mode
        if m == "auth":
            return self._send(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
        if m == "rate":
            return self._send(429, {"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}})
        if m == "server":
            return self._send(500, {"type": "error", "error": {"type": "api_error", "message": "boom"}})
        if m == "notfound":
            return self._send(404, {"type": "error", "error": {"type": "not_found_error", "message": "model"}})
        if m == "slow":
            time.sleep(2.5)
        text = json.dumps(self.payload(body, m))
        stop = "end_turn"
        content = [{"type": "text", "text": text}]
        if m == "refusal":
            stop, content = "refusal", []
        if m == "truncated":
            stop = "max_tokens"
        if m == "badjson":
            content = [{"type": "text", "text": "not json at all"}]
        self._send(200, {"id": "msg_test", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                         "content": content, "stop_reason": stop, "stop_sequence": None,
                         "usage": {"input_tokens": 10, "output_tokens": 10}})

    @staticmethod
    def payload(body, mode):
        system = body.get("system", "")
        if "draft" in str(system).lower() and "subject" in json.dumps(body.get("output_config", {})):
            return {"subject": "Plumber visit", "body": "Hello, a plumber will visit.", "assumptions": [], "needs_confirmation": []}
        if "summary" in json.dumps(body.get("output_config", {})) and "recurring_issues" in json.dumps(body.get("output_config", {})):
            return {"summary": "Two plumbing visits.", "recurring_issues": ["leaks"], "notable_events": []}
        return {"summary": "Gas smell near the stove", "category": "bogus" if mode == "badcat" else "plumbing",
                "category_confidence": "high", "suggested_priority": "emergency",
                "priority_reasoning": "Gas smell is an emergency", "recommended_trade": "plumber",
                "safety_concern": True, "safety_notes": "Possible gas leak", "flagged": True,
                "flag_explanation": "Safety", "facts": [{"field": "location", "value": "kitchen", "basis": "confirmed"}],
                "missing_information": [], "follow_up_questions": [], "uncertain_classifications": [], "confidence": "high"}

    def _send(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


@pytest.fixture
def fake(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), FakeAnthropic)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "AI_PROVIDER", "anthropic")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setattr(config, "ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(config, "AI_MAX_RETRIES", 0)
    FakeAnthropic.mode, FakeAnthropic.bodies = "ok", []
    yield FakeAnthropic
    server.shutdown()


def setup(client):
    o = signup(client)
    ids = world(o)
    req = new_request(o, ids, "Smell of gas", "Strong gas smell near the stove, started this morning.")
    return o, ids, req


def test_not_configured_is_reported_not_faked(client, monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "anthropic")
    o, ids, req = setup(client)
    r = o.post(f"/api/requests/{req['id']}/classify")
    assert r.status_code == 503 and r.json()["code"] == "not_configured"
    assert "not configured" in o.get("/api/meta").json()["ai"]["message"].lower()
    after = o.get(f"/api/requests/{req['id']}").json()
    assert after["ai_status"] == "not_run" and after["ai_result"] is None
    assert o.post("/api/communications/draft", {"request_id": req["id"], "recipient_type": "tenant", "use_ai": True}).status_code == 503
    # manual path still works without AI
    assert o.ok("post", f"/api/requests/{req['id']}/review", {"category": "plumbing", "priority": "emergency"})["status"] == "approved"


def test_real_sdk_path_parses_structured_output(client, fake):
    o, ids, req = setup(client)
    r = o.ok("post", f"/api/requests/{req['id']}/classify")
    assert r["ai_provider"] == "anthropic" and r["ai_result"]["suggested_priority"] == "emergency"
    assert r["ai_result"]["facts"][0]["basis"] == "confirmed" and r["priority"] is None
    sent = fake.bodies[0]
    assert sent["model"] == config.AI_MODEL
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert "thinking" not in sent


def test_tenant_personal_data_is_never_sent_to_the_ai(client, fake):
    o, ids, req = setup(client)
    o.ok("post", f"/api/requests/{req['id']}/classify")
    o.ok("post", "/api/communications/draft", {"request_id": req["id"], "recipient_type": "tenant", "use_ai": True})
    wire = json.dumps(fake.bodies)
    for secret in ("Casey Example", "casey@example.com", "555-0100"):
        assert secret not in wire, secret


@pytest.mark.parametrize("mode,code,status", [("refusal", "refused", 502), ("auth", "auth_failed", 502),
                                              ("rate", "rate_limited", 502), ("server", "api_error", 502),
                                              ("notfound", "model_not_found", 502), ("truncated", "truncated", 502),
                                              ("badjson", "invalid_output", 502), ("badcat", "invalid_output", 502)])
def test_ai_failures_are_surfaced_and_recorded(client, fake, mode, code, status):
    o, ids, req = setup(client)
    fake.mode = mode
    r = o.post(f"/api/requests/{req['id']}/classify")
    assert r.status_code == status and r.json()["code"] == code and r.json()["detail"]
    after = o.get(f"/api/requests/{req['id']}").json()
    assert after["ai_status"] == "failed" and after["ai_error"] and after["ai_result"] is None
    fake.mode = "ok"  # recovery: retry works
    assert o.ok("post", f"/api/requests/{req['id']}/classify")["ai_status"] == "succeeded"


def test_ai_timeout(client, fake, monkeypatch):
    monkeypatch.setattr(config, "AI_TIMEOUT_SECONDS", 0.5)
    o, ids, req = setup(client)
    fake.mode = "slow"
    r = o.post(f"/api/requests/{req['id']}/classify")
    assert r.status_code == 502 and r.json()["code"] == "timeout"


def test_ai_draft_and_history_summary(client, fake):
    o, ids, req = setup(client)
    c = o.ok("post", "/api/communications/draft", {"request_id": req["id"], "recipient_type": "tenant", "use_ai": True})
    assert c["source"] == "ai" and c["status"] == "draft" and c["subject"] == "Plumber visit"
    s = o.ok("post", f"/api/properties/{ids['property']}/history-summary")
    assert s["source"] == "anthropic" and "plumbing" in s["summary"].lower()


def test_history_summary_without_ai_is_a_computed_count(client, monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "anthropic")
    o, ids, req = setup(client)
    s = o.ok("post", f"/api/properties/{ids['property']}/history-summary")
    assert s["source"] == "computed" and "1" in s["summary"]


def test_ai_rate_limit(client, monkeypatch):
    monkeypatch.setattr(config, "AI_RATE_LIMIT_PER_MINUTE", 2)
    o, ids, req = setup(client)
    codes = [o.post(f"/api/requests/{req['id']}/classify").status_code for _ in range(3)]
    assert codes[:2] == [200, 200] and codes[2] == 429


def test_stub_is_labelled(client):
    o, ids, req = setup(client)
    r = o.ok("post", f"/api/requests/{req['id']}/classify")
    assert r["ai_provider"] == "stub" and "stub" in r["ai_model"].lower()
    assert any("TEST STUB" in e["body"] for e in r["timeline"])


def test_ai_status_never_leaks_key(client, fake):
    o, ids, req = setup(client)
    assert "sk-test" not in json.dumps(o.get("/api/meta").json())
    assert "sk-test" not in json.dumps(o.get("/api/org/system-status").json())
    assert "sk-test" not in json.dumps(ai.ai_status())
