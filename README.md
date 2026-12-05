# Propvera final release (v2.7, local demonstration build)

> **P1 intelligence (2026-12-05):** rule-based triage with explanations, duplicate detection, vendor matching from your own records, a Property Manager Copilot over your organization's real data, and an AI Control Center with honest status. These four work **without any AI key**. AI features (classification, drafts, summaries, Copilot question routing) are tested only against a local fake provider; **live AI has not been tested**, and the Control Center says so until you press "Run live check" with a real key. Not built: photo/audio understanding, predictive maintenance, resident portal, vendor ratings. Full table, limits and Windows key instructions: docs/AI_INTELLIGENCE.md.


> **Latest (2026-12-05):** the website now has a real **demo request form** that stores leads in the database, and a **Demo requests** screen in the app for the platform administrator (status New / Contacted / Qualified / Closed, internal notes, search, filter). See docs/API.md for who counts as administrator (`PROPVERA_LEAD_ADMIN_EMAILS`, otherwise the Owner of the first organization). Existing databases upgrade automatically (migration 0002). The optional live AI box stays unavailable until an API key is configured. See docs/IMAGES.md for the image slots that await replacement originals.


AI-assisted maintenance coordination for residential property managers. **This is a demonstration build with fictional seed data. It is not production-ready.** Do not enter real tenant information until your own customer validation and security checks are done.

**What you can do:** manage properties, units, tenants and vendors; log maintenance requests; let AI *suggest* a classification (optional); review and approve as a person; raise work orders; assign vendors (spend at or above a threshold needs a second authorised person); schedule, progress, complete and **verify** the work; close the request; attach photos and PDFs; draft, approve and (optionally) send messages; see a dashboard, reports with CSV export, notifications, an audit log, and manage a team with five roles.

## Run it on Windows (the short version)
1. Install **Python 3.11+** (python.org, tick *Add python.exe to PATH*) and **Node.js LTS** (nodejs.org).
2. Unzip the project anywhere. **Double-click `START_PROPVERA.bat`.** First run takes a few minutes: it creates a virtual environment, installs dependencies, loads fictional demo data, starts the server and opens Google Chrome at **http://localhost:8000**.
3. Sign in with a demo account. Logins and the generated password are in **`data\demo_credentials.txt`** (a new random password is created on every first run; nothing is hardcoded).
4. **Double-click `STOP_PROPVERA.bat`** to stop. Your data stays in `data\`.

If you prefer to type: open PowerShell in the folder and run `.\START_PROPVERA.bat` (stop with `.\STOP_PROPVERA.bat`).
> The two .bat files have **not been run on Windows yet** (built on Linux). If anything fails, copy the console text and the files in `logs\`.

## What is new in the final release (brand identity: "Tower Portal")
- Final logo: a chamfered monolith with a stepped tower cut out of it, with the PROPVERA wordmark, in champagne gold on midnight navy. It replaces the earlier arch-with-P logo everywhere: landing page, sign-in, create-organization, sidebar, loading state, favicon and app icons.
- Full asset set in `frontend/public/brand/` (horizontal, stacked, transparent, dark, light, white, favicon 16/32/48/64, ICO, app and sidebar icons, high-resolution PNGs in `brand/png/`). See `docs/BRAND.md`. **No trademark search was run.**
- Landing page motion: cinematic hero (slow zoom, headline reveal, drifting light), scroll reveals and parallax, refined hover effects, an animated mobile menu, and a product walkthrough that pairs the five workflow stages with real screenshots of the app. It respects reduced-motion settings and added no animation library. See `docs/MOTION.md`.
- The backend, database, authentication and API did not change. The v2.5/v2.6 Windows startup fix (pinned `opentelemetry-api`, `backend/constraints.txt`) is included.

## What was new in v2.4 (Dubai imagery)
- The landing and sign-in pages now use five supplied Dubai images (hero, marina, villa, Palm Jumeirah, skyline), with a new residential section, a featured-locations section, hero copy "Intelligent Operations. Exceptional Property Experiences." and CTAs "Explore Platform" / "Get Started". See `docs/IMAGES.md` for resolution limits and how to swap files.

## What was new in v2.2 (website)
- Rebuilt landing page and sign-in page: midnight, gold and ivory palette, DM Serif Display and Inter (bundled locally), new geometric P logo, real app screenshots, five-step workflow, scroll reveals that respect reduced-motion settings.
- "Get Started with Propvera" opens the existing create-organization form (`/login?mode=signup`). No new account features were added.
- No photos: see `docs/IMAGES.md` for how to add licensed ones.

## What was new in v2.1 (design)
- A public website at **http://localhost:8000/** for signed-out visitors (product, capabilities, how it works, benefits, about). Signed-in users go straight to the dashboard at `/`; the website is always at `/welcome`.
- A redesigned sign-in page and a consistent navy, champagne-gold and ivory design across every screen. See `docs/DESIGN_SYSTEM.md`.
- Contact details on the website are placeholders. Put real ones in `frontend/src/site.ts`, then rebuild (`cd frontend && npm install && npm run build`).
- No features, roles, permissions, API endpoints or database tables changed.

## Turn on AI (optional)
Put your key in `.env` as `ANTHROPIC_API_KEY=...`, run STOP then START. Without a key the app says *AI is not configured* and everything works by hand. See `docs/AI_GUIDE.md`. Live AI has **not** been verified against the real Anthropic service (no key was available); it has been tested against a local fake server.

## Documentation (`docs/`)
Start with `RELEASE_NOTES.md`, `VERIFICATION_STATUS.md`, `PRODUCT_OVERVIEW.md`, `AI_MODULES.md`, `SECURITY.md`, `KNOWN_LIMITATIONS.md`. Also: `PERFORMANCE.md`, `ENVIRONMENT.md`, `PROPERTY_ACCESS.md`, `OPERATIONS_INTELLIGENCE.md`, `KNOWLEDGE_AND_MEMORY.md`.

ARCHITECTURE, FOLDER_STRUCTURE, DATABASE, API (generated), AUTH_AND_ROLES, AI_GUIDE, TESTING, DEPLOYMENT, TROUBLESHOOTING, KNOWN_LIMITATIONS, ROADMAP, DEMO_SCRIPT, and `IMPLEMENTATION_TRACKER.md` in the project root.

## For developers
```
python -m venv .venv
.venv\Scripts\pip install -r backend\requirements-dev.txt        (Linux/macOS: .venv/bin/pip ...)
cd backend && ..\.venv\Scripts\python -m pytest -q                   # API tests (SQLite)
set TEST_DATABASE_URL=postgresql://user@host:5432/db && python -m pytest -q   # same suite on PostgreSQL
cd frontend && npm install && npm run typecheck && npm test && npm run build
node e2e/slice.e2e.cjs ; node e2e/roles.e2e.cjs                      # Chromium end-to-end (needs Playwright)
```
Dev servers: `uvicorn app.main:app --reload` in `backend/` and `npm run dev` in `frontend/` (proxy to :8000).

## Latest additions (P2)
Evidence-based completion with human verification, SLA and delay alerts, recurring-issue detection, operational analytics, explainable property health, and per-property member access. These use rules over your own data, not AI, and work without an API key. See `docs/OPERATIONS_INTELLIGENCE.md` and `docs/PROPERTY_ACCESS.md` (which states what is and is not proven).

## Latest additions (P3)
Maintenance memory (similar past cases), cost history from recorded costs only, potential-risk rules, and a knowledge base with cited keyword search. No live AI is involved and none has been tested. Not built: resident assistant, photo/voice intake, embeddings. See `docs/KNOWLEDGE_AND_MEMORY.md`.

## Latest additions (final release)
PDF knowledge upload, meaning-based search (needs an embedding provider; keyword fallback), a resident portal and assistant (no AI), and photo and voice intake drafts (need provider keys). None of the provider-backed features has been run against a live provider. See `docs/RELEASE_NOTES.md`, `docs/VERIFICATION_STATUS.md`, `docs/INTAKE_AND_PROVIDERS.md` and `docs/RESIDENT_PORTAL.md`. Test your own key with `scripts/live_ai_check.py`.
