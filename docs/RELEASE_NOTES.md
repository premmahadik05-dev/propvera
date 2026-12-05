# Release notes: final release (2026-12-05)

## New in this release
- **PDF knowledge upload** with page numbers, scanned/encrypted/malformed handling (no OCR).
- **Meaning-based search** through a configurable embedding provider, with keyword search as the always-on fallback. Re-index endpoint and button.
- **Resident portal and assistant**: separate resident sign-in bound to one tenant and unit; reports that staff accept or decline; status and shared-document answers. No AI.
- **Photo and voice intake** behind provider interfaces; drafts only, confirmed by a person.
- AI Control Center lists every module with its real availability. `scripts/live_ai_check.py` for your own live test.
- Access-log redaction of invitation tokens; 404 page heading; clearer errors.

## Tests run for this release (counts from the final run)
- Backend, SQLite: **321 passed**, 0 failed, 0 skipped.
- Backend, PostgreSQL 16: **321 passed**, 0 failed, 0 skipped.
- Frontend (vitest): **105 passed**, 0 failed; `tsc --noEmit` clean; production build OK.
- Chromium end-to-end: slice 20/20, roles 18/18, leads 16/16, intelligence 9/9, P2 13/13, P3 7/7, P4 sweep 6/6, resident/PDF/intake 8/8.
- Existing assertions changed (not weakened): the Control Center "not built" list now omits photo/voice and resident features that exist; e2e selectors updated for the new Re-index button and PDF support. No test was deleted or skipped.
- Fresh extraction of the ZIP into a brand-new virtualenv (dependencies installed from `requirements-dev.txt` and `constraints.txt`): 320 passed, 1 failed because `psycopg` was not installed; after `pip install -r backend/requirements-postgres.txt` that file passed 17/17. The server started from the extraction, `/api/health` returned OK, the web app and `/resident/login` were served, and sign-up worked.
- **Not run:** Firefox and WebKit (downloads blocked), real Safari or phones, Windows launchers, any live provider call (Anthropic, speech, embeddings). See `VERIFICATION_STATUS.md`.

## Upgrade notes
Migrations 0009 and 0010 run automatically at start. `pypdf` is a new dependency (the Windows launcher reinstalls dependencies when requirements change). Your `.env` is never overwritten; new optional settings are in `.env.example`.

## Not production-ready
No external security review, no monitoring, no backups or deployment hardening beyond `DEPLOYMENT.md`, and no real-world validation. Use fictional or pilot data only.
