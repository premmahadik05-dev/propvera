<div align="center">
  <img src="brand/propvera-logo.png" alt="Propvera: Intelligent Operations. Exceptional Property Experiences." width="380" />
  <h1>Propvera</h1>
  <p><strong>Intelligent Operations. Exceptional Property Experiences.</strong></p>
  <p>AI-assisted maintenance coordination for residential property managers, designed to work alongside existing property-management software.</p>
  <p>
    <img src="https://img.shields.io/badge/Focus-Maintenance%20Coordination-C6A66A" alt="Maintenance coordination" />
    <img src="https://img.shields.io/badge/Platform-FastAPI%20%2B%20React-3776AB" alt="FastAPI and React" />
    <img src="https://img.shields.io/badge/Status-Demo%20build-101D32" alt="Demo build, not production-ready" />
  </p>
</div>

---

## Overview

Propvera helps property-management teams run the full life of a maintenance request in one place: log it, review it, approve it, raise a work order, assign a vendor, schedule and complete the work, **verify** it with evidence, and close it. Messages to tenants and vendors are drafted, reviewed and approved by a person before anything is sent.

It is built around a practical principle: **AI suggests, a person decides.** Every AI feature is optional, produces a draft or a suggestion, and is confirmed by a human. Many of the intelligence features (triage rules, duplicate detection, SLA alerts, recurring-issue detection, property health) are rule-based and need no AI key at all.

> **This is a demonstration build with fictional seed data. It is not production-ready.** Do not enter real tenant information until you have completed your own customer validation and security checks. See [Important limitations](#important-limitations).

## Product capabilities

| Area | Capabilities |
|---|---|
| Requests and work orders | Request intake, review and approval, work orders, vendor assignment, scheduling, progress, completion, verification and closure |
| Approvals | Spend at or above a configurable threshold needs a second authorised person (separation of duties) |
| Evidence and verification | Photo and PDF attachments; completion evidence policy with a recorded override |
| Operational intelligence | Rule-based triage with explanations, duplicate detection, vendor matching from your own records, SLA and delay alerts, recurring-issue detection, analytics, explainable property health |
| Maintenance memory | Similar past cases, cost history from recorded costs only (no predictions), potential-risk rules |
| Knowledge base | Documents and PDF upload with page numbers; cited keyword search; optional embedding-based search with keyword fallback |
| AI assistance (optional) | Classification, summaries, message drafts and Property Manager Copilot over your organization's own data, through the Anthropic API; AI Control Center shows real per-module availability |
| Photo and voice intake | Drafts only, confirmed by a person before a request is created (needs provider keys) |
| Resident portal | Separate resident sign-in bound to one tenant and unit; reports are accepted or declined by staff; status and shared-document answers (no AI) |
| Communications | Draft, approve and optionally send via SMTP, or copy manually |
| Access control | Five server-enforced roles, per-property member access, invitations, audit log |
| Reporting | Dashboard, reports with CSV export, in-app notifications |
| Website | Public landing page and a demo-request form that stores leads for the platform administrator |

## How a maintenance request flows

```mermaid
flowchart TD
    A[Request logged by staff or reported by a resident] --> B[Triage suggestion with explanation]
    B --> C{Person reviews and approves?}
    C -- No --> D[Decline with a message or revise]
    C -- Yes --> E[Create work order and match vendor from own records]
    E --> F{Spend at or above threshold?}
    F -- Yes --> G[Second authorised person approves]
    G --> H[Schedule and carry out work]
    F -- No --> H
    H --> I[Complete with photos or PDF evidence]
    I --> J{Verified by an authorised person?}
    J -- No --> H
    J -- Yes --> K[Close request and notify]
    K --> L[Feeds maintenance memory, analytics and property health]
```

## Technology

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy, Alembic migrations
- **Frontend:** React 18, TypeScript, react-router 7, Vite, plain CSS (Tailwind and React Query were deliberately not adopted)
- **Data:** SQLite for local use; PostgreSQL 16 supported and tested
- **Security:** httpOnly SameSite=Strict cookie sessions, CSRF header, PBKDF2-SHA256 password hashing, strict CSP and security headers, rate limiting, audit log
- **AI and providers (all optional):** Anthropic API; separate speech and embedding provider interfaces
- **Quality:** PyTest, Vitest, Playwright (Chromium) end-to-end suites

## Selected engineering details

- Five roles (Owner, Administrator, Property Manager, Maintenance Coordinator, Staff read-only) with a capability matrix enforced by the server. See [`docs/AUTH_AND_ROLES.md`](docs/AUTH_AND_ROLES.md).
- Per-property member access: restricted members get a 404 for out-of-scope records. See [`docs/PROPERTY_ACCESS.md`](docs/PROPERTY_ACCESS.md).
- Every API route is classified in a test that fails when a new route is left unclassified. See [`docs/SECURITY.md`](docs/SECURITY.md).
- The resident portal is a separate authentication realm (own signing key, cookie and token type claim).
- Migrations 0001 to 0010 were tested up, down and up again on a seeded SQLite copy; the latest two were also run up/down/up on an empty PostgreSQL database.
- The v2.6 Windows startup fix pins `opentelemetry-api` and ships a full verified constraints file (`backend/constraints.txt`) after the root cause was reproduced in a fresh virtual environment.

## Screenshots

Real captures of the running app with fictional demo data are in [`frontend/public/images/app/`](frontend/public/images/app/):

| | |
|---|---|
| ![Dashboard](frontend/public/images/app/ui-dashboard.webp) | ![Requests](frontend/public/images/app/ui-requests.webp) |
| Executive dashboard | Maintenance requests |
| ![Work order](frontend/public/images/app/ui-workorder.webp) | ![Approvals](frontend/public/images/app/ui-approvals.webp) |
| Work order and verification | Spend approvals |

Also available there: properties, vendors, reports and AI Control Center. Note: the logo at the top of this README is the newer skyline logo in [`brand/propvera-logo.png`](brand/propvera-logo.png). The app itself, its screenshots and the bundled brand files in `frontend/public/brand/` still show the earlier marks (the sidebar in these captures shows an older arch mark), because the app has not been updated to the new logo. Retake the captures after that change (see [`docs/IMAGES.md`](docs/IMAGES.md)).

## Run locally

The quick-start path targets Windows 10/11 and does not require Docker.

### Prerequisites

- Python 3.11 or newer (3.10 cannot install the pinned packages)
- Node.js LTS (only needed to rebuild the frontend; a prebuilt frontend is included)

### Windows quick start

1. Unzip the release to a folder without spaces.
2. Double-click `START_PROPVERA.bat` (or run `.\START_PROPVERA.bat` in PowerShell). The first run takes a few minutes: it creates a virtual environment, installs dependencies, loads fictional demo data, starts the server and opens Chrome.
3. Open `http://localhost:8000`. Demo logins and the generated password are in `data\demo_credentials.txt` (a new random password is created on first run).
4. Double-click `STOP_PROPVERA.bat` to stop. Your data stays in `data\`.

To enable AI, copy `.env.example` to `.env`, set `ANTHROPIC_API_KEY`, then stop and start again. Without a key, the app says AI is not configured and everything works by hand. Details: [`docs/AI_GUIDE.md`](docs/AI_GUIDE.md), [`docs/WINDOWS_START_STOP.md`](docs/WINDOWS_START_STOP.md), [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md).

### Development

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt     # Windows: .venv\Scripts\pip
cd backend && ../.venv/bin/uvicorn app.main:app --reload   # API on :8000
cd frontend && npm install && npm run dev                  # UI with proxy to :8000
```

## Testing and verification

| Layer | Recorded result (final release run) |
|---|---:|
| Backend PyTest, SQLite | 321 passed |
| Backend PyTest, PostgreSQL 16 | 321 passed |
| Frontend Vitest | 105 passed; type check and build clean |
| Chromium end-to-end | slice 20/20, roles 18/18, leads 16/16, intelligence 9/9, P2 13/13, P3 7/7, P4 sweep 6/6, resident/PDF/intake 8/8 |
| Fresh install from the extracted ZIP | 320 passed, 1 failed until `requirements-postgres.txt` was installed; then that file passed 17/17 |
| Not run | Windows launchers, Firefox, WebKit/Safari, real phones, any live AI, speech or embedding provider |

```bash
cd backend && python -m pytest -q                                   # SQLite
TEST_DATABASE_URL=postgresql://user@host:5432/db python -m pytest -q  # PostgreSQL
cd frontend && npm run typecheck && npm test && npm run build
node e2e/slice.e2e.cjs                                              # Chromium (needs Playwright)
```

Detailed evidence: [`docs/VERIFICATION_STATUS.md`](docs/VERIFICATION_STATUS.md), [`docs/RELEASE_NOTES.md`](docs/RELEASE_NOTES.md), [`docs/TESTING.md`](docs/TESTING.md).

## Important limitations

Transparency matters for an AI-assisted product.

- **Live AI has never been tested.** No `ANTHROPIC_API_KEY` was available. Classification, summaries, drafts, Copilot routing and photo understanding ran only against a local fake server. Run `scripts/live_ai_check.py` with your own key before relying on them.
- **Voice intake needs a separate speech provider** (Anthropic's API has no audio input), and **meaning-based search needs an embedding provider**. Neither has run against a live provider; the embedding tests use a test double that is not semantic.
- **The Windows launchers have never been run on Windows.** The build machine is Linux.
- **Only Chromium was tested.** Firefox, Safari and real phones or tablets were not. Narrow-viewport runs are emulation.
- **Multi-property isolation is verified by automated tests only.** There has been no external security review or penetration test, and no monitoring, load test or backup drill.
- **The demo data is fictional.**
- **Photo rights are unverified.** The Dubai website imagery was supplied by the owner and generated with an AI tool; the tool's commercial-use terms have not been checked. The brand has had no trademark search.
- **No email alerts for demo-request leads.** Check the Demo requests screen. There is also no CAPTCHA, and no Privacy or Terms pages.
- Not built: OCR (scanned PDFs are refused), AI-generated answers over documents or for residents, password reset by email, MFA or SSO, vendor ratings, predictive maintenance, a background scheduler (SLA scans run when pages are opened), and integrations with existing property-management software.
- Rate limits are in memory per process; uploaded files and vectors are not encrypted at rest.

Read [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md), [`docs/SECURITY.md`](docs/SECURITY.md) and [`docs/VERIFICATION_STATUS.md`](docs/VERIFICATION_STATUS.md) before interpreting results or putting real data in.

## Repository guide

```text
backend/        FastAPI app, routers, services, intelligence rules, Alembic migrations, tests
frontend/       React + TypeScript app, brand assets (public/brand), prebuilt dist
e2e/            Playwright end-to-end suites (Chromium)
scripts/        Launcher check and live AI check
docs/           Architecture, security, roles, AI, testing, limitations, brand, roadmap
START_PROPVERA.bat / STOP_PROPVERA.bat   Windows launchers
.env.example    Configuration template (placeholders only)
```

## Roadmap

- Run `scripts/live_ai_check.py` and the speech and embedding checks with real credentials.
- Test the Windows launchers on Windows, and run the suites in Firefox and WebKit and on real devices.
- Commission an external security review before any real tenant data is used.
- Validate the product with real property managers, then add email invitations and alerts, password reset and MFA, and integrations with existing property-management software.

See [`docs/ROADMAP.md`](docs/ROADMAP.md) for the full list.

## Attribution

Fonts (Inter, DM Serif Display) are bundled locally under the SIL Open Font License. Website imagery of Dubai was supplied by the owner and is AI-generated; confirm the generating tool's terms before commercial launch. Review third-party licences of all dependencies before redistribution or commercial deployment.

---

<div align="center">
  <strong>Propvera — Intelligent Operations. Exceptional Property Experiences.</strong><br />
  Built to help property teams coordinate maintenance with clarity and accountability.
</div>
