"""Helper for START_PROPVERA.bat: checks whether Propvera is really up, and says why not if it is not.

Standard library only, so it runs before any dependency is installed. It always talks to 127.0.0.1 (never "localhost",
which can resolve to IPv6 first on Windows) and ignores system proxy settings.

  launcher_check.py port   PORT                 exit 0 port free, 10 Propvera already running and healthy,
                                                11 something else is using the port (prints what it answered)
  launcher_check.py health PORT [--log FILE] [--verbose]
                                                exit 0 healthy, 2 nothing listening, 3 listening but wrong answer,
                                                4 server log shows the server stopped or failed to start
Checks: /api/health must be JSON with service "propvera"; /api/ready must say the database answers; / must be the web app.
"""
from __future__ import annotations

import json
import socket
import sys
import urllib.error
import urllib.request

HOST = "127.0.0.1"
FATAL = ("STARTUP STOPPED", "Traceback (most recent call last)", "error while attempting to bind", "10048", "Address already in use", "Errno 98")


def fetch(port: int, path: str, timeout: float = 4.0):
    """Returns (status, content_type, body_text) or raises OSError for 'nothing answered'."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{HOST}:{port}{path}", timeout=timeout) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read(4000).decode("utf-8", "replace")
    except (urllib.error.URLError, socket.timeout, ConnectionError) as e:
        raise OSError(str(getattr(e, "reason", e))) from e


def listening(port: int) -> bool:
    for fam, addr in ((socket.AF_INET, HOST), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(fam, socket.SOCK_STREAM) as s:
                s.settimeout(1.5)
                if s.connect_ex((addr, port)) == 0:
                    return True
        except OSError:
            pass
    return False


def short(text: str, n: int = 160) -> str:
    return " ".join(text.split())[:n]


def diagnose(port: int) -> tuple[int, list[str]]:
    """0 healthy, 2 nothing answers, 3 answers wrongly. Second item: human-readable lines."""
    lines: list[str] = []
    try:
        st, ct, body = fetch(port, "/api/health")
    except OSError as e:
        return 2, [f"Nothing answered on http://{HOST}:{port}/api/health ({e})."]
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    if st != 200 or not isinstance(data, dict) or data.get("service") != "propvera":
        who = "a Propvera server that is failing" if st >= 500 and "propvera" in body.lower() else "a program"
        return 3, [f"/api/health answered HTTP {st} ({ct or 'no content type'}): \"{short(body)}\"",
                   "That is not a healthy Propvera answer (expected JSON with service=propvera and HTTP 200).",
                   f"The port is held by {who} that is not serving Propvera correctly."]
    lines.append(f"/api/health OK (version {data.get('version')})")
    st, ct, body = fetch(port, "/api/ready")
    if st != 200:
        return 3, lines + [f"/api/ready answered HTTP {st}: \"{short(body)}\" - the database is not answering. See logs\\server.log."]
    lines.append("/api/ready OK (database answers)")
    st, ct, body = fetch(port, "/")
    if st != 200 or "text/html" not in ct or 'id="root"' not in body:
        return 3, lines + [f"/ (the web app) answered HTTP {st} ({ct}): \"{short(body)}\"",
                           "The server is up but the web app page is not being served. Check that frontend\\dist\\index.html exists "
                           "(delete the frontend\\dist folder and run START_PROPVERA.bat to rebuild it) and read logs\\server.log."]
    lines.append("/ OK (web app is served)")
    return 0, lines


def log_failure(path: str | None) -> str | None:
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            tail = f.readlines()[-60:]
    except OSError:
        return None
    for line in tail:
        if any(k in line for k in FATAL):
            return short(line, 200)
    return None


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("port", "health"):
        print(__doc__); return 64
    port = int(argv[2]); verbose = "--verbose" in argv
    log = argv[argv.index("--log") + 1] if "--log" in argv else None
    if argv[1] == "port":
        if not listening(port):
            return 0
        rc, lines = diagnose(port)
        if rc == 0:
            return 10
        for l in lines: print("      " + l)
        return 11
    rc, lines = diagnose(port)
    if rc == 0:
        if verbose:
            for l in lines: print("      " + l)
        return 0
    bad = log_failure(log) if rc == 2 else None
    if verbose:
        for l in lines: print("      " + l)
        if bad: print("      Server log shows a problem: " + bad)
    return 4 if bad else rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
