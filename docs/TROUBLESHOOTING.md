# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| START says Python not found | Install Python 3.11+ from python.org and tick "Add python.exe to PATH". The Microsoft Store stub does not count. |
| START says Node.js not found | Install Node.js LTS from nodejs.org. |
| "Port 8000 is used by another program" | Close it, or run STOP_PROPVERA.bat if it is an old Propvera. |
| "This database was created by Propvera v1" | Stop Propvera, delete `data\propvera.db`, start again (v1 held demo data only). |
| `/api/health` or every page shows "Internal Server Error" and the log has `TypeError: get_logger() takes 1 positional argument` | Incompatible packages: FastAPI 0.165 with `opentelemetry-api` 1.46.0 or newer. Fixed in v2.6 by pinning `opentelemetry-api==1.45.3`. Recreate the environment (steps in `docs/WINDOWS_START_STOP.md`, "Repair the Python environment"). |
| "The backend cannot start with the installed packages" | START tried to import the app and printed the real error (also in `logs\import-check.log`). Reinstall with `.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -c backend\constraints.txt`. |
| "Propvera did not become healthy" | START prints what port 8000 answered, who is listening, and the end of `logs\server.log`. See `docs\WINDOWS_START_STOP.md`, section "If it does not start". |
| pip / npm install failed | Check your internet connection; details in `logs\pip-install.log` / `logs\npm-install.log`. |
| "AI is not configured" | Set `ANTHROPIC_API_KEY` in `.env`, then STOP and START. |
| AI error "rejected the API key" / "rate limit" / "took too long" | The message on the request says which; fix the key, wait a minute, or retry. Classify by hand meanwhile. |
| I forgot the demo password | `data\demo_credentials.txt`. To start over: STOP, delete `data\propvera.db`, START (this deletes your local data). |
| Sign-in locked ("Too many failed sign-in attempts") | Wait 15 minutes or restart Propvera (the counter is in memory). |
| Session ended | Sessions last 12 hours or until a password change; sign in again. |
| Upload rejected | Only JPG, PNG, GIF, WebP, PDF up to 10 MB; the file contents must match the extension. |
| Message cannot be sent | Email is not configured (see README); approve it, copy it, and use "Mark as sent manually". |
| Blank page after an update | Hard refresh (Ctrl+F5). If it persists, delete `frontend\dist` and START (it rebuilds). |
