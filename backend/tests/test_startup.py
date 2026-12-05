"""Startup safety: the dependency combination that broke fresh installs, and the self-check that reports it clearly."""
import asyncio
import importlib.metadata as md
import re
from pathlib import Path

import pytest

from app import main

REQ = Path(__file__).resolve().parents[1] / "requirements.txt"
CON = Path(__file__).resolve().parents[1] / "constraints.txt"


def pins(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text().splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s#]+)", line.strip())
        if m:
            out[m.group(1).lower().replace("_", "-")] = m.group(2)
    return out


def test_installed_packages_match_the_pinned_requirements():
    """An unpinned fresh install once pulled opentelemetry-api 1.46.0, which breaks FastAPI 0.165 (HTTP 500 on every request)."""
    wanted = pins(REQ)
    assert "opentelemetry-api" in wanted, "opentelemetry-api must stay pinned (see the comment in requirements.txt)"
    for name, version in wanted.items():
        assert md.version(name) == version, f"{name} installed {md.version(name)} but requirements.txt pins {version}"


def test_constraints_agree_with_requirements():
    c = pins(CON)
    for name, version in pins(REQ).items():
        assert c.get(name) == version, f"constraints.txt must pin {name}=={version}"


def test_health_through_the_real_asgi_stack_is_200_json(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    assert r.json()["service"] == "propvera"


def test_fastapi_log_telemetry_is_off():
    assert main.app._telemetry["logs"] is False  # type: ignore[attr-defined]


def test_self_check_passes_for_the_real_app():
    asyncio.run(main._self_check(main.app))


def test_self_check_reports_a_broken_stack_clearly():
    async def broken(scope, receive, send):
        raise TypeError("get_logger() takes 1 positional argument but 3 positional arguments were given")
    with pytest.raises(RuntimeError, match="incompatible package combination"):
        asyncio.run(main._self_check(broken))  # type: ignore[arg-type]

    async def not_ok(scope, receive, send):
        await send({"type": "http.response.start", "status": 500, "headers": []}); await send({"type": "http.response.body", "body": b""})
    with pytest.raises(RuntimeError, match="HTTP 500"):
        asyncio.run(main._self_check(not_ok))  # type: ignore[arg-type]
