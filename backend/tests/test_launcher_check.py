"""Tests for scripts/launcher_check.py, the helper START_PROPVERA.bat uses to decide whether Propvera is really up."""
import importlib.util
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("launcher_check", Path(__file__).resolve().parents[2] / "scripts" / "launcher_check.py")
lc = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(lc)


def serve(routes):
    """routes: path -> (status, content_type, body). Unknown paths 404."""
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            st, ct, body = routes.get(self.path, (404, "text/plain", "Not Found"))
            data = body.encode(); self.send_response(st); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


HEALTHY = {"/api/health": (200, "application/json", json.dumps({"ok": True, "service": "propvera", "version": "x"})),
           "/api/ready": (200, "application/json", json.dumps({"ok": True, "database": True})),
           "/": (200, "text/html; charset=utf-8", '<html><body><div id="root"></div></body></html>')}


@pytest.fixture
def run():
    servers = []
    def _run(routes):
        s = serve(routes); servers.append(s); return s.server_address[1]
    yield _run
    for s in servers: s.shutdown()


def test_healthy_propvera_passes_all_three_checks(run):
    port = run(HEALTHY)
    rc, lines = lc.diagnose(port); assert rc == 0 and len(lines) == 3
    assert lc.main(["x", "port", str(port)]) == 10  # already running and healthy


def test_internal_server_error_on_root_is_reported_not_called_healthy(run):
    port = run({**HEALTHY, "/": (500, "text/plain; charset=utf-8", "Internal Server Error")})
    rc, lines = lc.diagnose(port)
    assert rc == 3 and any("HTTP 500" in l and "Internal Server Error" in l for l in lines) and any("frontend" in l for l in lines)


def test_other_program_on_the_port_is_detected_and_not_treated_as_propvera(run):
    port = run({})  # answers 404 to everything, like some other web app
    rc, lines = lc.diagnose(port); assert rc == 3 and "HTTP 404" in lines[0]
    assert lc.main(["x", "port", str(port)]) == 11


def test_health_500_is_reported(run):
    port = run({**HEALTHY, "/api/health": (500, "text/plain", "Internal Server Error")})
    rc, lines = lc.diagnose(port); assert rc == 3 and "HTTP 500" in lines[0]


def test_database_down_is_reported(run):
    port = run({**HEALTHY, "/api/ready": (503, "application/json", '{"detail":"Database is not reachable"}')})
    rc, lines = lc.diagnose(port); assert rc == 3 and "database is not answering" in lines[-1]


def test_nothing_listening_means_port_free_and_health_code_2():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    assert lc.main(["x", "port", str(port)]) == 0
    assert lc.main(["x", "health", str(port)]) == 2


def test_server_log_failure_is_detected(tmp_path):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    log = tmp_path / "server.log"; log.write_text("INFO start\nSTARTUP STOPPED: database is from an older version\n")
    assert lc.main(["x", "health", str(port), "--log", str(log)]) == 4
    log.write_text("INFO all fine\n"); assert lc.main(["x", "health", str(port), "--log", str(log)]) == 2


def test_real_app_health_identifies_itself(client):
    j = client.get("/api/health").json(); assert j["ok"] is True and j["service"] == "propvera"
