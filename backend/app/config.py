"""Runtime configuration, read from environment variables (and an optional .env file at the project root)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

# .env at the project root is optional; real environment variables win.
load_dotenv(PROJECT_DIR / ".env", override=False)


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


ENV = _env("PROPVERA_ENV", "development").lower()  # development | production
IS_PRODUCTION = ENV == "production"

DATA_DIR = Path(_env("PROPVERA_DATA_DIR", str(PROJECT_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR = Path(_env("PROPVERA_UPLOAD_DIR", str(DATA_DIR / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_BYTES = _int("PROPVERA_MAX_UPLOAD_MB", 10) * 1024 * 1024


def _database_url() -> str:
    url = _env("DATABASE_URL")
    if not url:
        return f"sqlite:///{(DATA_DIR / 'propvera.db').as_posix()}"
    # Supabase / Heroku style URLs -> SQLAlchemy psycopg3 driver
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _jwt_secret() -> str:
    env = _env("JWT_SECRET")
    if env:
        return env
    if IS_PRODUCTION:
        raise RuntimeError("JWT_SECRET must be set when PROPVERA_ENV=production")
    # Local default: generate once and keep it in the data folder (never committed).
    key_file = DATA_DIR / "jwt_secret.key"
    if key_file.exists():
        return key_file.read_text().strip()
    value = secrets.token_urlsafe(48)
    key_file.write_text(value)
    return value


DATABASE_URL = _database_url()
JWT_SECRET = _jwt_secret()
SESSION_HOURS = _int("SESSION_HOURS", 12)
COOKIE_NAME = "propvera_session"
RESIDENT_COOKIE_NAME = "propvera_resident"
COOKIE_SECURE = IS_PRODUCTION or _env("COOKIE_SECURE").lower() == "true"

CORS_ORIGINS = [o.strip() for o in _env("CORS_ORIGINS", "http://localhost:5173,http://localhost:8000").split(",") if o.strip()]
if IS_PRODUCTION and (not _env("CORS_ORIGINS") or "*" in CORS_ORIGINS):
    raise RuntimeError("CORS_ORIGINS must list your real site origin(s) (no '*') when PROPVERA_ENV=production")
if IS_PRODUCTION and not _env("DATABASE_URL"):
    raise RuntimeError("DATABASE_URL (PostgreSQL) must be set when PROPVERA_ENV=production")

# Rate limits (requests per window per client IP). Tests lower these.
RATE_LIMIT_PER_MINUTE = _int("RATE_LIMIT_PER_MINUTE", 600)
AUTH_RATE_LIMIT_PER_15MIN = _int("AUTH_RATE_LIMIT_PER_15MIN", 10)
AI_RATE_LIMIT_PER_MINUTE = _int("AI_RATE_LIMIT_PER_MINUTE", 20)
UPLOAD_RATE_LIMIT_PER_MINUTE = _int("UPLOAD_RATE_LIMIT_PER_MINUTE", 30)

# ---- AI ----
ANTHROPIC_API_KEY = _env("ANTHROPIC_API_KEY")
ANTHROPIC_BASE_URL = _env("ANTHROPIC_BASE_URL") or None
AI_MODEL = _env("PROPVERA_AI_MODEL") or "claude-opus-5-5"
AI_TIMEOUT_SECONDS = float(_env("PROPVERA_AI_TIMEOUT_SECONDS", "90"))
AI_MAX_RETRIES = _int("PROPVERA_AI_MAX_RETRIES", 2)
# "anthropic" (default) or "stub". The stub is for automated tests only and is labelled everywhere.
AI_PROVIDER = _env("PROPVERA_AI_PROVIDER").lower() or "anthropic"
if IS_PRODUCTION and AI_PROVIDER == "stub":
    raise RuntimeError("The AI test stub cannot be used when PROPVERA_ENV=production")

# Public "try the AI" box on the landing page. OFF unless PROPVERA_PUBLIC_AI_DEMO=true, because it lets anonymous visitors spend your API budget.
# Even when on, it is limited per client IP and in total per hour, and it needs a configured API key. Nothing a visitor types is stored.
PUBLIC_AI_DEMO = _env("PROPVERA_PUBLIC_AI_DEMO").lower() in ("1", "true", "yes", "on")
PUBLIC_AI_DEMO_PER_IP_PER_HOUR = _int("PROPVERA_PUBLIC_AI_DEMO_PER_IP_PER_HOUR", 5)
PUBLIC_AI_DEMO_TOTAL_PER_HOUR = _int("PROPVERA_PUBLIC_AI_DEMO_TOTAL_PER_HOUR", 60)

AI_LIVE_CHECK_PER_MINUTE = _int("AI_LIVE_CHECK_PER_MINUTE", 3)

# Demo requests / leads from the landing page. Leads are platform-level data (they belong to whoever runs this Propvera install, not to any
# customer organization). Who may read them: users listed in PROPVERA_LEAD_ADMIN_EMAILS (comma-separated) who also hold the Owner or Administrator
# role; if that list is empty, the Owner of the FIRST organization created on this install (the operator).
LEAD_ADMIN_EMAILS = [e.strip().lower() for e in _env("PROPVERA_LEAD_ADMIN_EMAILS").split(",") if e.strip()]
LEADS_PER_IP_PER_HOUR = _int("PROPVERA_LEADS_PER_IP_PER_HOUR", 5)
LEADS_PER_EMAIL_PER_DAY = _int("PROPVERA_LEADS_PER_EMAIL_PER_DAY", 3)
LEADS_TOTAL_PER_DAY = _int("PROPVERA_LEADS_TOTAL_PER_DAY", 200)
LEAD_MIN_FILL_SECONDS = _int("PROPVERA_LEAD_MIN_FILL_SECONDS", 3)

# ---- Email (optional). Nothing is ever sent unless SMTP_HOST is set AND a person clicks Send. ----
SMTP_HOST = _env("SMTP_HOST")
SMTP_PORT = _int("SMTP_PORT", 587)
SMTP_USERNAME = _env("SMTP_USERNAME")
SMTP_PASSWORD = _env("SMTP_PASSWORD")
SMTP_FROM = _env("SMTP_FROM")
SMTP_STARTTLS = _env("SMTP_STARTTLS", "true").lower() != "false"

DEMO_MODE = _env("PROPVERA_DEMO_MODE", "false").lower() == "true" and not IS_PRODUCTION

FRONTEND_DIST = Path(_env("PROPVERA_FRONTEND_DIST", str(PROJECT_DIR / "frontend" / "dist")))
LOG_LEVEL = _env("LOG_LEVEL", "INFO").upper()

# ---- optional providers (all read from the environment only; none is required)
EMBEDDING_PROVIDER = _env("PROPVERA_EMBEDDING_PROVIDER")            # "", "openai_compatible", or "test_double" (tests only)
EMBEDDING_API_KEY = _env("PROPVERA_EMBEDDING_API_KEY")
EMBEDDING_BASE_URL = _env("PROPVERA_EMBEDDING_BASE_URL") or "https://api.openai.com/v1"
EMBEDDING_MODEL = _env("PROPVERA_EMBEDDING_MODEL") or "text-embedding-3-small"
SPEECH_PROVIDER = _env("PROPVERA_SPEECH_PROVIDER")                   # "", "openai_compatible", or "test_double" (tests only)
SPEECH_API_KEY = _env("PROPVERA_SPEECH_API_KEY")
SPEECH_BASE_URL = _env("PROPVERA_SPEECH_BASE_URL") or "https://api.openai.com/v1"
SPEECH_MODEL = _env("PROPVERA_SPEECH_MODEL") or "whisper-1"
EMBEDDING_MIN_SIMILARITY = float(_env("PROPVERA_EMBEDDING_MIN_SIMILARITY", "0.30"))  # cosine floor for a meaning match; tune per model
