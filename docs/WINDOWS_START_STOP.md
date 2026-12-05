# Windows start and stop

**Start:** double-click `START_PROPVERA.bat` (or run `.\START_PROPVERA.bat` in PowerShell from the project folder). It works from the extracted folder with no `cd`.
It checks Python 3.11+ and Node.js, copies `.env.example` to `.env` only if `.env` does not exist, creates `.venv`, installs backend dependencies (re-installs only when `backend\requirements.txt` changes), builds the web app only if `frontend\dist` is missing, loads fictional demo data on the first run (logins in `data\demo_credentials.txt`), starts the server minimized as "Propvera Server" on `127.0.0.1:8000`, waits up to 90 s for Propvera to be healthy (`/api/health`, `/api/ready` and the web page `/`, all checked on `127.0.0.1`), then opens Google Chrome (default browser if Chrome is not found) at **http://127.0.0.1:8000**. If it fails it prints the reason and the last lines of `logs\server.log`.

**Stop:** double-click `STOP_PROPVERA.bat`. It stops only the process listening on port 8000 whose command line is Propvera's uvicorn; anything else on that port is left alone. Your data stays in `data\`.

**Never put real keys in these files.** Keys belong in `.env`.

**Honest status:** the first real Windows run (v2) showed the server starting but the launcher reporting a timeout and the browser showing "Internal Server Error". The cause could not be reproduced on Linux and Windows still cannot be tested here, so v2.5 makes the launcher diagnose instead of guess. See "If it does not start" below. Run it once and report what it prints.

## Restart commands (PowerShell, in the project folder)
```
.\STOP_PROPVERA.bat
.\START_PROPVERA.bat
```
Your database (`data\`) is never deleted or reset by either script.

## Repair the Python environment (after upgrading to v2.6 or if packages are broken)
v2.6 pins the exact package versions. START_PROPVERA.bat reinstalls them by itself when `backend\requirements.txt` or `backend\constraints.txt` changes, so normally just run `.\STOP_PROPVERA.bat` then `.\START_PROPVERA.bat`. To rebuild the environment from scratch (your `data\` folder is not touched):
```
.\STOP_PROPVERA.bat
rmdir /s /q .venv
.\START_PROPVERA.bat
```
or by hand: `python -m venv .venv`, then `.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -c backend\constraints.txt`. Python **3.11 or newer** is required (the pinned FastAPI, Starlette, Uvicorn and SQLAlchemy do not install on 3.10).

## If it does not start
The launcher now waits up to 90 s and checks three things on `127.0.0.1:8000`: `/api/health` (must answer `service: propvera`), `/api/ready` (database) and `/` (the web page). If any fails it prints what the port actually answered (status code and text), which programs are listening on the port, and the last 25 lines of `logs\server.log` (the previous run's log is kept as `logs\server.previous.log`). It also refuses to start a second server when something else already holds the port. Send that text plus `logs\server.log`.
Manual checks you can run yourself:
```
netstat -ano | findstr :8000
curl.exe -i http://127.0.0.1:8000/api/health
curl.exe -i http://127.0.0.1:8000/
```
`netstat` shows every program listening on port 8000 (on Windows two programs can listen on the same port, which can send your browser to the wrong one). The `curl` lines show the exact status and body.

## Upgrading from v2.0 to v2.1 (keeps your data)
v2.1 changes only the web interface; the database format is the same.
1. Double-click `STOP_PROPVERA.bat` in the **old** folder.
2. Unzip v2.1 into a **new** folder.
3. Copy the old folder's `data` folder (and `.env`, if you made one) into the new folder.
4. Double-click `START_PROPVERA.bat` in the new folder. Your properties, requests and logins are still there.

The v2.1 zip already contains the built web app (`frontend\dist`), so Node.js only rebuilds it if that folder is missing.
