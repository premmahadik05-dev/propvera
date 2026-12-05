import os
import subprocess
import sys
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app import config, ratelimit
from app.db import Base, LegacyDatabaseError, engine, run_migrations
from conftest import PW, signup, world

BACKEND = Path(__file__).resolve().parent.parent


def run_py(code: str, **env):
    e = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "JWT_SECRET", "CORS_ORIGINS", "PROPVERA_AI_PROVIDER")}
    e.update(env)
    e["PROPVERA_DATA_DIR"] = env.get("PROPVERA_DATA_DIR", os.environ["PROPVERA_DATA_DIR"] + "_sub")
    return subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(BACKEND)!r}); {code}"],
                          capture_output=True, text=True, env=e, cwd=str(BACKEND))


# ---------------------------------------------------------------- migrations
def test_models_and_migrations_have_no_drift():
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == [], diff


def test_migration_creates_expected_tables_and_is_idempotent():
    names = set(inspect(engine).get_table_names())
    for t in ("organizations", "users", "memberships", "invitations", "properties", "units", "tenants", "vendors",
              "vendor_trades", "maintenance_requests", "request_events", "work_orders", "work_order_events",
              "approvals", "attachments", "communications", "notifications", "activity_logs", "alembic_version"):
        assert t in names, t
    run_migrations()  # second run is a no-op


def test_legacy_v1_database_gets_a_clear_message(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path}/legacy.db")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE organizations (id INTEGER PRIMARY KEY, name TEXT)"))
    with pytest.raises(LegacyDatabaseError) as e:
        run_migrations(eng)
    assert "delete the file" in str(e.value).lower()


def test_constraints_are_enforced_by_the_database():
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        with engine.begin() as c:
            c.execute(text("INSERT INTO organizations (name, created_at) VALUES ('x', CURRENT_TIMESTAMP)"))
            c.execute(text("INSERT INTO properties (org_id, name, status, address_line1, city, country, created_at, region, postal_code, notes, property_type) "
                           "VALUES ((SELECT max(id) FROM organizations), 'p', 'bogus', 'a', 'c', 'US', CURRENT_TIMESTAMP, '', '', '', 'other')"))


# ---------------------------------------------------------------- production guards
def test_production_requires_secrets_and_origins():
    r = run_py("import app.config", PROPVERA_ENV="production")
    assert r.returncode != 0 and ("JWT_SECRET" in r.stderr or "CORS_ORIGINS" in r.stderr or "DATABASE_URL" in r.stderr)
    r = run_py("import app.config", PROPVERA_ENV="production", JWT_SECRET="x" * 40, CORS_ORIGINS="*",
               DATABASE_URL="postgresql://u@h/db")
    assert r.returncode != 0 and "CORS_ORIGINS" in r.stderr
    r = run_py("import app.config", PROPVERA_ENV="production", JWT_SECRET="x" * 40, CORS_ORIGINS="https://app.example.com")
    assert r.returncode != 0 and "DATABASE_URL" in r.stderr
    r = run_py("import app.config", PROPVERA_ENV="production", JWT_SECRET="x" * 40, CORS_ORIGINS="https://app.example.com",
               DATABASE_URL="postgresql://u@h/db", PROPVERA_AI_PROVIDER="stub")
    assert r.returncode != 0 and "stub" in r.stderr.lower()
    r = run_py("import app.config as c; print(c.COOKIE_SECURE, c.DEMO_MODE)", PROPVERA_ENV="production", JWT_SECRET="x" * 40,
               CORS_ORIGINS="https://app.example.com", DATABASE_URL="postgresql://u@h/db", PROPVERA_DEMO_MODE="true")
    assert r.returncode == 0 and r.stdout.strip() == "True False"  # secure cookies on, demo mode forced off


def test_seed_refuses_production():
    r = run_py("import app.seed as s; s.seed()", PROPVERA_ENV="production", JWT_SECRET="x" * 40,
               CORS_ORIGINS="https://app.example.com", DATABASE_URL="postgresql://u:p@127.0.0.1:1/db")
    assert r.returncode != 0 and "production" in (r.stderr + r.stdout).lower()


def test_dev_jwt_secret_is_generated_not_hardcoded():
    assert len(config.JWT_SECRET) >= 40
    src = (BACKEND / "app" / "config.py").read_text()
    assert "change-me" not in src.lower() and "secret123" not in src.lower()


# ---------------------------------------------------------------- headers, errors, limits
def test_security_headers_and_no_store(client):
    r = client.get("/api/health")
    h = r.headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in h["content-security-policy"] and h["x-request-id"]
    assert h["cache-control"] == "no-store"


def test_cors_allows_only_configured_origins(client):
    ok = client.options("/api/health", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options("/api/health", headers={"Origin": "https://evil.example.org", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_unhandled_error_is_hidden_from_client(client, monkeypatch):
    from app.routers import auth
    o = signup(client)

    def boom(*a, **k):
        raise RuntimeError("secret internal detail /etc/passwd")
    monkeypatch.setattr(auth, "_me", boom)
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app, raise_server_exceptions=False).get("/api/auth/me", headers=o.h)
    assert r.status_code == 500 and "secret internal" not in r.text and r.json()["request_id"]


def test_global_rate_limit(client, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MINUTE", 5)
    codes = [client.get("/api/ready").status_code for _ in range(7)]
    assert codes[:5] == [200] * 5 and codes[5] == 429
    assert client.get("/api/health").status_code == 429


def test_signup_and_invite_endpoints_are_rate_limited(client, monkeypatch):
    monkeypatch.setattr(config, "AUTH_RATE_LIMIT_PER_15MIN", 3)
    codes = [client.post("/api/auth/signup", json={"org_name": "A", "name": "Al", "email": f"u{i}@a.example.com", "password": PW}).status_code
             for i in range(5)]
    assert codes[:3] == [201, 201, 201] and codes[3:] == [429, 429]
    ratelimit.reset()
    assert [client.get("/api/invitations/by-token/nope").status_code for _ in range(5)][3:] == [429, 429]


def test_validation_errors_are_readable(client):
    o = signup(client)
    r = o.post("/api/requests", {"unit_id": "abc", "title": "", "description": ""})
    assert r.status_code == 422 and ":" in r.json()["detail"] and r.json()["errors"]
    assert o.post("/api/requests", {"unit_id": 1, "title": "x" * 300, "description": "d"}).status_code == 422
    assert o.get("/api/requests/abc").status_code == 422
    assert o.get("/api/requests/999999").status_code == 404


def test_sql_injection_strings_are_inert(client):
    o = signup(client)
    ids = world(o)
    evil = "'; DROP TABLE users; --"
    assert o.get("/api/requests", params={"q": evil}).status_code == 200
    assert o.get("/api/properties", params={"q": evil}).status_code == 200
    o.ok("post", "/api/requests", {"unit_id": ids["unit"], "title": evil, "description": "<script>alert(1)</script>", "source": "phone"})
    assert o.get("/api/requests", params={"q": "DROP TABLE"}).json()["total"] == 1
    assert o.get("/api/auth/me").status_code == 200


def test_api_docs_hidden_in_production_flag():
    r = run_py("from app.main import app; print(app.docs_url, app.openapi_url)", PROPVERA_ENV="production", JWT_SECRET="x" * 40,
               CORS_ORIGINS="https://app.example.com", DATABASE_URL=f"sqlite:///{os.environ['PROPVERA_DATA_DIR']}_sub/p.db")
    # sqlite is allowed by the URL check (any non-empty DATABASE_URL); docs must be off
    assert r.returncode == 0 and r.stdout.strip() == "None None", r.stderr


# ---------------------------------------------------------------- seed
def test_seed_creates_demo_without_hardcoded_password_and_is_idempotent(tmp_path):
    from app import seed
    creds = seed.seed()
    assert creds and len(creds["password"]) >= 12 and creds["password"] != "PropveraDemo2026!"
    assert seed.seed() is None  # refuses to touch existing data
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": creds["emails"]["property_manager"], "password": creds["password"]})
    assert r.status_code == 200 and r.json()["role"] == "property_manager"
    tok = {"Authorization": "Bearer " + r.json()["access_token"]}
    d = c.get("/api/dashboard", headers=tok).json()
    assert d["totals"]["pending_approvals"] == 1 and d["totals"]["open_requests"] >= 6 and d["totals"]["overdue"] >= 1
    assert c.get("/api/requests?status=new", headers=tok).json()["total"] == 2
    other = c.post("/api/auth/login", json={"email": creds["other_org_email"], "password": creds["password"]}).json()
    assert c.get("/api/requests", headers={"Authorization": "Bearer " + other["access_token"]}).json()["total"] == 0


def test_seed_reset_is_refused_for_non_sqlite(monkeypatch):
    from app import seed
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql+psycopg://u@h/db")
    with pytest.raises(SystemExit) as e:
        seed.seed(reset=True)
    assert "sqlite" in str(e.value).lower()
