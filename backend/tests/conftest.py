import os
import shutil
import tempfile

# Isolated test environment, configured BEFORE the app is imported.
_tmp = tempfile.mkdtemp(prefix="propvera-test-")
os.environ["PROPVERA_DATA_DIR"] = _tmp
os.environ["PROPVERA_ENV"] = "development"
os.environ["PROPVERA_AI_PROVIDER"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["SMTP_HOST"] = ""
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["AI_RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["UPLOAD_RATE_LIMIT_PER_MINUTE"] = "100000"
if os.getenv("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    os.environ.pop("DATABASE_URL", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import config, ratelimit  # noqa: E402
from app.db import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402

PW = "CorrectHorse123"


@pytest.fixture(scope="session", autouse=True)
def migrated():
    init_db()  # runs the real Alembic migrations
    yield


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    with engine.begin() as c:
        tables = [t.name for t in reversed(Base.metadata.sorted_tables)]
        if engine.dialect.name == "postgresql":
            c.execute(text("TRUNCATE " + ", ".join(tables) + " RESTART IDENTITY CASCADE"))
        else:
            for t in tables:
                c.execute(text(f"DELETE FROM {t}"))
    ratelimit.reset()
    shutil.rmtree(config.UPLOAD_DIR, ignore_errors=True)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, "AI_PROVIDER", "stub")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    yield


@pytest.fixture
def client():
    c = TestClient(app)
    yield c


class Api:
    """A signed-in API caller using a Bearer token (no cookies)."""

    def __init__(self, client, token, email="", org_id=None):
        self.c, self.token, self.email, self.org_id = client, token, email, org_id

    @property
    def h(self):
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, url, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url, json=None, **kw):
        return self.c.post(url, json=json, headers=self.h, **kw)

    def put(self, url, json=None, **kw):
        return self.c.put(url, json=json, headers=self.h, **kw)

    def patch(self, url, json=None, **kw):
        return self.c.patch(url, json=json, headers=self.h, **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self.h, **kw)

    def ok(self, method, url, json=None, code=None, **kw):
        r = getattr(self, method)(url, json=json, **kw) if method in ("post", "put", "patch") else getattr(self, method)(url, **kw)
        assert r.status_code == (code or (201 if method == "post" and r.status_code == 201 else 200)), f"{method} {url}: {r.status_code} {r.text}"
        return r.json() if r.content and r.headers.get("content-type", "").startswith("application/json") else r


def signup(client, org="Org A", email="owner@orga.example.com", name="Olive Owner"):
    r = client.post("/api/auth/signup", json={"org_name": org, "name": name, "email": email, "password": PW})
    assert r.status_code == 201, r.text
    client.cookies.clear()  # a leftover cookie must not mask 401 checks
    return Api(client, r.json()["access_token"], email, r.json()["org"]["id"])


def add_member(owner: Api, role: str, email: str | None = None, property_ids: list | None = None):
    email = email or f"{role}@{owner.org_id}.example.com"
    inv = owner.c.post("/api/invitations", json={"email": email, "role": role, "property_ids": property_ids or []},
                       headers=owner.h)
    assert inv.status_code == 201, inv.text
    raw = inv.json()["invite_path"].rsplit("/", 1)[1]
    r = owner.c.post(f"/api/invitations/by-token/{raw}/accept", json={"name": role.title(), "password": PW})
    assert r.status_code == 200, r.text
    owner.c.cookies.clear()
    return Api(owner.c, r.json()["access_token"], email, owner.org_id)


def world(owner: Api):
    """property -> unit -> tenant -> vendors. Returns ids."""
    p = owner.ok("post", "/api/properties", {"name": "Oak Plaza", "address_line1": "1 Oak St", "city": "Austin",
                                             "region": "tx", "postal_code": "78701"})
    u = owner.ok("post", "/api/units", {"property_id": p["id"], "unit_number": "3B"})
    t = owner.ok("post", "/api/tenants", {"full_name": "Casey Example", "email": "casey@example.com",
                                          "phone": "555-0100", "unit_id": u["id"]})
    v = owner.ok("post", "/api/vendors", {"name": "Aqua Pros", "email": "aqua@example.com", "phone": "555-0150",
                                          "trades": ["plumber"]})
    return {"property": p["id"], "unit": u["id"], "tenant": t["id"], "vendor": v["id"]}


def new_request(api: Api, ids, title="Kitchen sink leaking", desc="Water dripping under the kitchen sink since last night."):
    return api.ok("post", "/api/requests", {"unit_id": ids["unit"], "tenant_id": ids["tenant"], "title": title,
                                            "description": desc, "source": "phone", "entry_permission": True})


def approved_request(api: Api, ids, priority="normal", category="plumbing", title="Kitchen sink leaking"):
    r = new_request(api, ids, title)
    return api.ok("post", f"/api/requests/{r['id']}/review", {"category": category, "priority": priority})


def open_wo(api: Api, ids, title="Kitchen sink leaking"):
    r = approved_request(api, ids, title=title)
    return r, api.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix the leak"})
