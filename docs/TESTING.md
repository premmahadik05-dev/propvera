# Testing

Results for the final release (4 December 2026), in the build sandbox (Linux, Python 3.13, Node 22, Chromium). Nothing here ran on Windows.

The backend has not changed since v2.6. The backend suite was re-run in a fresh virtual environment installed with `backend/constraints.txt`, on SQLite only; the PostgreSQL 16 result (104 passed, before the 14 launcher and startup tests were added) is from v2.1 and was **not** re-run. Every frontend suite was re-run on the final logo.

Motion check (Chromium, desktop, phone and reduced-motion emulation): see `docs/MOTION.md`. It cannot judge how the animation feels.

Image check (Chromium): all 18 images (13 plus the five showcase screenshots) on the landing page at 1440 px and 390 px, and the sign-in image, loaded with 0 failures and 0 HTTP errors.

| Suite | Result |
|---|---|
| Backend pytest on SQLite | 118 passed, 0 failed (104 existing + 8 launcher helper + 6 startup/dependency tests) |
| Backend pytest on PostgreSQL 16 | 104 passed, 0 failed |
| Frontend TypeScript check | clean |
| Frontend Vitest (components, API client, pages, redesign, motion) | 51 passed, 0 failed (brand tests updated for the Tower Portal emblem; 6 new motion and showcase tests) |
| Chromium e2e: slice without AI (signup to closed request, CSV, sign-out) | 20/20 steps |
| Chromium e2e: seeded roles, AI stub review, approvals, isolation, mobile overflow on 15 pages, landing page, password show/hide | 18/18 steps |
| Route sweep: 21 routes x 5 roles x 3 widths (1440, 820, 390 px): overflow, crash screen, missing heading, console errors | 315 checks, 0 problems |
| Website QA: landing and sign-in at 1440, 1280, 768, 390, 360 px: overflow, broken images, sections that never appear, console errors; keyboard focus, mobile menu with Escape, reduced motion | 10 page checks, 0 issues |
| `npm audit` | 0 vulnerabilities |

Backend covers: auth/cookies/CSRF/expiry/revocation/lockout, role matrix, org isolation across every resource, full workflow, approvals and separation of duties, AI against a local fake Anthropic server (success, refusal, bad key, rate limit, 5xx, unknown model, truncation, bad JSON, timeout, privacy), attachments, communications with a local fake SMTP server, reports/CSV injection, migration drift, production guards, rate limits, seed.

Not covered: Windows scripts, live Anthropic, real SMTP, Python 3.14, non-Chromium browsers, load, accessibility tooling.

Run: see README "For developers". Postgres: set `TEST_DATABASE_URL`.

## Website redesign notes (v2.2)
- Sign-in copy changed ("Welcome Back", "Email Address", "Sign In", "Create an organization"); unit and e2e tests were updated to match. Failed sign-in (error alert) and successful sign-in are both covered: Vitest login error test, and the e2e slice and roles suites sign in for real.
- Landing tests check the requested headline, CTAs, six capabilities, five workflow steps, no "Privacy"/"Terms" links, no invented email addresses.

## Redesign notes (v2.1)
- Before the redesign, the same suites gave: backend 104/104 (one test needs `requirements-postgres.txt` installed because it imports psycopg), Vitest 34/34, slice 20/20, roles 15/16. The one roles failure was an ambiguous test selector ("Requests" matched three links); the selector was made exact.
- New e2e steps: signed-out visitors get the landing page at `/`, sign-in and "Back to website" links work, protected pages still redirect to sign-in, no horizontal overflow on a phone, password show/hide.
- Backend code, API contracts, database schema and migrations were not changed by the redesign.

## Startup fix (v2.5)
- `scripts/launcher_check.py` is tested against fake servers that return a healthy Propvera, a 500 on `/`, a 500 on `/api/health`, a 503 from `/api/ready`, another program on the port (404), nothing listening, and a server log containing a startup failure. It was also run against the real app: healthy, with `frontend/dist` missing, and with nothing listening.
- The `.bat` files themselves were **not run on Windows**.

## Brand identity (v2.6)
- Brand tests check that every SVG asset exists, contains no text or external references, that transparent assets have no background rectangle, and that icons, manifest and favicon files are present.
- Visual checks in Chromium: emblem at 16, 32, 64 and 160 px on Midnight, Ivory and white; transparent assets on a checkerboard.

## Dependency fix (v2.6)
- Reproduced the Windows failure on Linux in a brand-new Python 3.13 virtual environment built from the old `requirements.txt`: it resolved `opentelemetry-api` 1.46.0 and `GET /api/health` returned HTTP 500 with `TypeError: get_logger() takes 1 positional argument but 3 positional arguments (and 1 keyword-only argument) were given`.
- After the fix, fresh virtual environments built from `requirements.txt` + `constraints.txt` on Python 3.11, 3.12 and 3.13 install `opentelemetry-api` 1.45.3, start under Uvicorn, and answer `/api/health` with HTTP 200 and `service: propvera` (also `/api/ready`, `/` and an unauthenticated `/api/auth/me` returning 401). The full backend suite passed on 3.13 (118) and 3.11 (112, before the 6 new tests were added) in fresh environments, and 118 in the working environment; the browser suites passed (20/20, 18/18). The PostgreSQL run was not repeated.
- With the broken `opentelemetry-api` 1.46.0 installed, the app now also answers 200 (FastAPI log telemetry is switched off), and the startup self-check reports the exact error instead of a bare 500.
- Python 3.10 cannot install the pinned packages (checked with uv); the launcher now requires 3.11.
- The `.bat` files were **not run on Windows**.

## Investor-ready landing (2026-12-05)
Backend 135 tests (17 new for the public AI demo). Frontend 63 Vitest tests (sections, FAQ, screenshots, AI demo unavailable / live / duplicate-submit). Browser QA with `scripts/qa2.cjs` at 1920, 1440, 1024, 768 and 390 wide plus reduced motion: overflow, broken images, CTAs, nav and mobile menu, tabs, lightbox, workflow. See the final report for results and what could not be checked.

## Demo requests (2026-12-05)
Backend `tests/test_leads.py` (31 tests): success, optional fields, 12 invalid-input cases, control characters, honeypot, forged/expired/foreign tokens, too-fast, repeats, per-email, per-IP and daily caps, database failure, admin 401/403 (other organization, every non-owner role, configured list), list/search/filter/paging, status and notes, no public data. Frontend `demoform.test.tsx`, `imagepaths.test.ts`. Browser `e2e/leads.e2e.cjs` (16 steps, desktop and mobile, real database): `node e2e/leads.e2e.cjs`.

## P2 tests
Backend: `test_property_access.py`, `test_route_inventory.py`, `test_verification.py`, `test_sla.py`, `test_recurring.py`, `test_analytics.py`, `test_health.py`.
Frontend: `verification`, `attention`, `recurring`, `insight` test files. Browser: `node e2e/p2.e2e.cjs` (port 8015). Exact counts are in the latest release report.

## P3 and P4 tests
Backend: `test_history.py` (7), `test_knowledge.py` (10). Frontend: `history.test.tsx`, `knowledge.test.tsx`.
Browser: `node e2e/p3.e2e.cjs` (port 8018) and `node e2e/p4.e2e.cjs` (port 8019): every signed-in page at 360, 768 and 1280 px, checking horizontal overflow, one h1, named controls and console errors.
The p4 sweep is not a full accessibility audit: no screen reader, keyboard-only or contrast tooling was run, and only Chromium was used.

## Final release tests
Backend: `test_resident.py` (15), `test_knowledge_pdf_semantic.py` (12), `test_intake.py` (12). Frontend: `resident.test.tsx` (4). Browser: `node e2e/p5.e2e.cjs` (resident portal on a mobile viewport, PDF upload, intake availability).
Provider-backed tests use local fake servers or a test double and are labelled so. Live checks: `scripts/live_ai_check.py` (needs your key). See `VERIFICATION_STATUS.md` for everything not tested.

**Fresh-install note:** in a brand-new virtual environment, install `backend/requirements-postgres.txt` as well as `requirements-dev.txt`; otherwise `test_seed_refuses_production` fails because it imports `psycopg` (in the final fresh-venv run: 320 passed and that 1 failed until psycopg was installed, then `test_platform.py` passed 17/17).
