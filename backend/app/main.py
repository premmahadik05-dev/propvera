"""Propvera API + built React app in one process (modular monolith)."""
from __future__ import annotations

import logging
import sys
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import config, ratelimit
from .ai import ai_status
from .db import LegacyDatabaseError, init_db, ping
from .routers import analytics, attachments, auth, communications, dashboard, directory, health, history, intake, intelligence, knowledge, leads, notifications, org, public, recurring, resident, reports, requests, sla, verification, workorders

logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("propvera")
VERSION = "2.0.0"


async def _self_check(application: FastAPI) -> None:
    """Send one real GET /api/health through the whole ASGI stack before accepting traffic.
    A broken dependency combination (for example FastAPI with an incompatible opentelemetry-api) otherwise only shows up as a
    bare HTTP 500 on every request. Failing here gives a clear message instead, and START_PROPVERA.bat reports it."""
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http", "path": "/api/health",
             "raw_path": b"/api/health", "query_string": b"", "root_path": "", "headers": [(b"host", b"127.0.0.1")],
             "client": ("127.0.0.1", 0), "server": ("127.0.0.1", 0)}
    try:
        await application(scope, receive, send)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Startup self-check failed: GET /api/health raised {type(e).__name__}: {e}. This is usually an incompatible "
                           "package combination. Reinstall with: .venv\\Scripts\\python -m pip install -r backend\\requirements.txt "
                           "-c backend\\constraints.txt (see docs/TROUBLESHOOTING.md).") from e
    status = next((m.get("status") for m in sent if m["type"] == "http.response.start"), None)
    if status != 200:
        raise RuntimeError(f"Startup self-check failed: GET /api/health answered HTTP {status}, expected 200.")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        init_db()
    except LegacyDatabaseError as e:
        log.error("%s", e)
        print(f"\nSTARTUP STOPPED: {e}\n", file=sys.stderr)
        raise
    if config.DEMO_MODE:
        log.warning("DEMO MODE is on: fictional demo data may be present. Never use this mode with real tenant data.")
    try:
        await _self_check(_app)
    except RuntimeError as e:
        log.error("%s", e)
        print(f"\nSTARTUP STOPPED: {e}\n", file=sys.stderr)
        raise
    dist_ok = (config.FRONTEND_DIST / "index.html").exists()
    log.info("Propvera %s ready: web app %s (%s), data folder %s", VERSION, "found" if dist_ok else "NOT FOUND", config.FRONTEND_DIST, config.DATA_DIR)
    if not dist_ok:
        log.error("frontend/dist/index.html is missing: the API works but the web page will not. Run: cd frontend && npm install && npm run build")
    yield


# telemetry logs off: Propvera does not export OpenTelemetry data, and FastAPI's log-telemetry path is the one that broke with
# opentelemetry-api 1.46 (see requirements.txt). Tracing and metrics stay at their defaults (no provider configured = no-op).
app = FastAPI(title="Propvera", version=VERSION, lifespan=lifespan, telemetry={"logs": False},
              docs_url=None if config.IS_PRODUCTION else "/api/docs",
              redoc_url=None, openapi_url=None if config.IS_PRODUCTION else "/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Content-Type", "Authorization", "X-Propvera-Client"])


import re as _re


def _safe_path(path: str) -> str:
    """One-time invitation tokens travel in the URL path; never write them to logs."""
    return _re.sub(r"(/invitations/(?:by-token/)?)[^/]+", r"\1[token]", path)


@app.middleware("http")
async def guard(request: Request, call_next):
    rid = uuid.uuid4().hex[:12]
    request.state.request_id = rid
    if request.url.path.startswith("/api/") and not ratelimit.hit(
            f"global|{ratelimit.client_ip(request)}", config.RATE_LIMIT_PER_MINUTE, 60):
        return JSONResponse({"detail": "Too many requests. Please slow down and try again shortly."}, status_code=429,
                            headers={"Retry-After": "60", "X-Request-ID": rid})
    start = time.perf_counter()
    try:
        resp = await call_next(request)
    except Exception:  # noqa: BLE001 - last-resort handler; details go to the log, never to the client
        log.exception("unhandled error rid=%s %s %s", rid, request.method, _safe_path(request.url.path))
        resp = JSONResponse({"detail": "Something went wrong on the server. Please try again.", "request_id": rid},
                            status_code=500)
    try:
        resp.headers["X-Request-ID"] = rid
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.url.path.startswith("/api/docs"):
            resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; "
                                                       "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        if config.IS_PRODUCTION or config.COOKIE_SECURE:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api/"):
            resp.headers["Cache-Control"] = resp.headers.get("Cache-Control", "no-store")
            if request.url.path != "/api/health":
                log.info("%s %s %s %s %.0fms rid=%s", request.method, _safe_path(request.url.path), resp.status_code,
                         ratelimit.client_ip(request), (time.perf_counter() - start) * 1000, rid)
    except Exception:  # noqa: BLE001 - never let header or logging problems turn into a bare "Internal Server Error"
        log.exception("error while finishing response rid=%s %s %s", rid, request.method, _safe_path(request.url.path))
        resp = JSONResponse({"detail": "Something went wrong on the server. Please try again.", "request_id": rid}, status_code=500)
    return resp


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError):
    errors = []
    for e in exc.errors():
        field = ".".join(str(x) for x in e.get("loc", [])[1:]) or "request"
        msg = str(e.get("msg", "is invalid")).replace("Value error, ", "")
        errors.append({"field": field, "message": msg})
    first = errors[0] if errors else {"field": "request", "message": "is invalid"}
    return JSONResponse(status_code=422, content={"detail": f"{first['field']}: {first['message']}", "errors": errors})


@app.exception_handler(StarletteHTTPException)
async def http_handler(_request: Request, exc: StarletteHTTPException):
    if isinstance(exc.detail, dict):  # structured errors, e.g. AI failures {code, message}
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail["message"], **exc.detail},
                            headers=getattr(exc, "headers", None))
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail},
                        headers=getattr(exc, "headers", None))


for r in (auth.router, directory.router, requests.router, workorders.router, attachments.router,
          communications.router, notifications.router, dashboard.router, reports.router, org.router, public.router, leads.pub, leads.admin, intelligence.router, verification.router, sla.router, recurring.router, analytics.router, health.router, history.router, knowledge.router, resident.router, resident.staff, intake.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    """Liveness: the process is up."""
    return {"ok": True, "service": "propvera", "version": VERSION}


@app.get("/api/ready")
def ready():
    """Readiness: the database answers. Does not reveal configuration values."""
    if not ping():
        raise HTTPException(503, "Database is not reachable")
    return {"ok": True, "database": True, "ai_configured": ai_status()["configured"]}


# ----- serve the built React app (frontend/dist) -----
_dist = config.FRONTEND_DIST


@app.get("/{full_path:path}", include_in_schema=False)
def spa(full_path: str):
    if full_path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    if not (_dist / "index.html").exists():
        return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"},
                            status_code=503)
    candidate = (_dist / full_path).resolve()
    if full_path and candidate.is_file() and _dist.resolve() in candidate.parents:
        headers = {"Cache-Control": "public, max-age=31536000, immutable"} if full_path.startswith("assets/") else {}
        return FileResponse(candidate, headers=headers)
    return FileResponse(_dist / "index.html", headers={"Cache-Control": "no-cache"})
