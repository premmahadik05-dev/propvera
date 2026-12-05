"""Photo and voice intake: validation, confirm-before-create, graceful failures. Provider calls go to LOCAL fake servers (plumbing only, not live)."""
import io
import json
import struct
import threading
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import select

from app import config
from app.db import SessionLocal
from app.models import ActivityLog, Attachment, MaintenanceRequest
from conftest import add_member, signup, world
from test_ai import FakeAnthropic

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
DRAFT = {"title": "Water stain on ceiling", "description": "A brown stain on the bathroom ceiling.", "observed": ["Brown stain on the ceiling"],
         "inferred": ["Possible leak from the unit above"], "category": "plumbing", "suggested_priority": "high", "safety_concern": False,
         "uncertainties": ["Photo does not show if it is wet"], "missing_information": ["When did it start?"]}


class VisionFake(FakeAnthropic):
    @staticmethod
    def payload(body, mode):
        VisionFake.last = body
        return dict(DRAFT, category="bogus") if mode == "badcat" else DRAFT


class SpeechFake(BaseHTTPRequestHandler):
    mode = "ok"
    seen: list = []

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("content-length", 0)); body = self.rfile.read(n)
        SpeechFake.seen.append((self.path, self.headers.get("authorization"), len(body)))
        code, out = 200, {"text": "There is a strong smell of gas in the kitchen. It started this morning."}
        if SpeechFake.mode == "auth": code, out = 401, {"error": "bad key"}
        if SpeechFake.mode == "silence": out = {"text": "  "}
        if SpeechFake.mode == "garbage": out = {"nope": 1}
        data = json.dumps(out).encode()
        self.send_response(code); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


def wav() -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(struct.pack("<h", 0) * 800)
    return b.getvalue()


@pytest.fixture
def vision(monkeypatch):
    s = HTTPServer(("127.0.0.1", 0), VisionFake); threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "AI_PROVIDER", "anthropic"); monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setattr(config, "ANTHROPIC_BASE_URL", f"http://127.0.0.1:{s.server_port}"); monkeypatch.setattr(config, "AI_MAX_RETRIES", 0)
    FakeAnthropic.mode, FakeAnthropic.bodies = "ok", []
    yield VisionFake
    s.shutdown()


@pytest.fixture
def speech(monkeypatch):
    s = HTTPServer(("127.0.0.1", 0), SpeechFake); threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "SPEECH_PROVIDER", "openai_compatible"); monkeypatch.setattr(config, "SPEECH_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(config, "SPEECH_BASE_URL", f"http://127.0.0.1:{s.server_port}")
    SpeechFake.mode, SpeechFake.seen = "ok", []
    yield SpeechFake
    s.shutdown()


def photo(api, ids, data=PNG, name="leak.png", ctype="image/png"):
    return api.post("/api/intake/photo", files={"file": (name, data, ctype)}, data={"unit_id": str(ids["unit"])})


def voice(api, ids, data=None, name="msg.wav"):
    return api.post("/api/intake/voice", files={"file": (name, data if data is not None else wav(), "audio/wav")}, data={"unit_id": str(ids["unit"])})


def setup(client):
    o = signup(client); return o, world(o)


# ---------------------------------------------------------------- photo
def test_photo_without_a_key_fails_gracefully_and_says_so(client, monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "anthropic"); monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    o, ids = setup(client)
    r = photo(o, ids)
    assert r.status_code == 503 and r.json()["code"] == "not_configured"
    st = o.get("/api/intake/status").json()
    assert st["photo"]["available"] is False and st["photo"]["live_tested"] is False and st["voice"]["available"] is False


def test_photo_returns_a_draft_with_observed_and_inferred_separate_and_creates_nothing(client, vision):
    o, ids = setup(client)
    r = photo(o, ids)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["confirm_required"] is True and j["live_tested"] is False and j["draft"]["observed"] == ["Brown stain on the ceiling"] and j["draft"]["inferred"] == ["Possible leak from the unit above"]
    sent = vision.last["messages"][0]["content"]
    assert sent[0]["type"] == "image" and sent[0]["source"]["media_type"] == "image/png"
    assert "Casey" not in json.dumps(vision.last)        # no tenant name goes to the provider
    with SessionLocal() as db:
        assert db.scalars(select(MaintenanceRequest)).all() == [] and db.scalars(select(Attachment)).all() == []
        assert "intake.photo_drafted" in [a.action for a in db.scalars(select(ActivityLog)).all()]


def test_photo_validation(client, vision):
    o, ids = setup(client)
    assert photo(o, ids, b"not an image at all", "x.png").status_code == 422
    assert photo(o, ids, PNG, "x.exe").status_code == 422
    assert photo(o, ids, b"GIF89a" + b"\x00" * 10, "x.png").status_code == 422     # content does not match extension
    assert photo(o, ids, b"%PDF-1.4 " + b"x" * 50, "x.pdf").status_code == 422     # PDFs are not photos
    assert photo(o, ids, PNG + b"\x00" * (6 * 1024 * 1024)).status_code == 422
    assert photo(o, ids, b"").status_code == 422
    assert vision.bodies == []                                                      # nothing invalid reached the provider


def test_photo_provider_failures_are_reported_not_hidden(client, vision):
    o, ids = setup(client)
    for mode, code in (("auth", "auth_failed"), ("rate", "rate_limited"), ("server", "api_error"), ("badjson", "invalid_output"), ("badcat", "invalid_output")):
        FakeAnthropic.mode = mode
        r = photo(o, ids)
        assert r.status_code == 502 and r.json()["code"] == code, (mode, r.text)


def test_photo_unit_scope_and_roles(client, vision):
    o, ids = setup(client)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    u2 = o.ok("post", "/api/units", {"property_id": p2["id"], "unit_number": "9"})
    pm = add_member(o, "property_manager", property_ids=[ids["property"]])
    assert pm.post("/api/intake/photo", files={"file": ("a.png", PNG, "image/png")}, data={"unit_id": str(u2["id"])}).status_code == 404
    assert photo(pm, ids).status_code == 200
    assert photo(add_member(o, "staff"), ids).status_code == 403
    other = signup(client, "Org B", "owner@orgb.example.com", "Bea")
    assert photo(other, ids).status_code == 404


def test_test_stub_provider_cannot_pretend_to_read_images(client, monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "stub")
    o, ids = setup(client)
    assert photo(o, ids).status_code == 503


# ---------------------------------------------------------------- voice
def test_voice_not_configured_is_reported(client):
    o, ids = setup(client)
    r = voice(o, ids)
    assert r.status_code == 503 and r.json()["code"] == "not_configured"


def test_voice_transcribes_and_drafts_with_confirmation_required(client, speech, vision):
    o, ids = setup(client)
    r = voice(o, ids)
    assert r.status_code == 200, r.text
    j = r.json()
    assert "smell of gas" in j["transcript"] and j["confirm_required"] is True and j["draft"]["title"] == "Water stain on ceiling" and j["live_tested"] is False
    assert speech.seen[0][0] == "/audio/transcriptions" and speech.seen[0][1] == "Bearer test-not-a-real-key"
    with SessionLocal() as db:
        assert db.scalars(select(MaintenanceRequest)).all() == []


def test_voice_without_anthropic_key_still_returns_transcript_and_rule_draft(client, speech, monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "anthropic"); monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    o, ids = setup(client)
    j = voice(o, ids).json()
    assert "smell of gas" in j["transcript"] and j["provider"] == "rules" and j["draft"]["suggested_priority"] == "emergency" and "not_configured" in j["notice"]


def test_voice_validation_and_provider_failures(client, speech, vision):
    o, ids = setup(client)
    assert voice(o, ids, b"hello this is not audio").status_code == 422
    assert voice(o, ids, b"RIFF\x00\x00\x00\x00AVI " + b"x" * 40).status_code == 422
    assert voice(o, ids, wav() + b"\x00" * (11 * 1024 * 1024)).status_code == 422
    assert voice(o, ids, b"").status_code == 422
    assert speech.seen == []
    for mode, code in (("auth", "auth_failed"), ("silence", "no_speech"), ("garbage", "invalid_output")):
        speech.mode = mode
        r = voice(o, ids)
        assert r.status_code == 502 and r.json()["code"] == code, (mode, r.text)


def test_voice_unit_scope(client, speech, vision):
    o, ids = setup(client)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    u2 = o.ok("post", "/api/units", {"property_id": p2["id"], "unit_number": "9"})
    pm = add_member(o, "property_manager", property_ids=[ids["property"]])
    assert pm.post("/api/intake/voice", files={"file": ("a.wav", wav(), "audio/wav")}, data={"unit_id": str(u2["id"])}).status_code == 404
    assert speech.seen == []


def test_live_check_script_calls_match_the_real_function_signatures(monkeypatch):
    """The script Prem runs with a real key must not die on a TypeError. With the test stub every call either works or says it is unavailable."""
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("live_ai_check", pathlib.Path(__file__).resolve().parents[2] / "scripts" / "live_ai_check.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    from app import ai
    monkeypatch.setattr(config, "AI_PROVIDER", "stub")
    for name, fn in m.CHECKS:
        try:
            fn()
        except ai.AIError as e:
            assert e.code in ("not_available", "not_configured"), (name, e.code)
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "AI_PROVIDER", "anthropic")
    assert m.main() == 2
