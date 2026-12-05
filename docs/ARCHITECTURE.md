# Architecture

Propvera is a **modular monolith**: one FastAPI process serves both the JSON API (`/api/...`) and the built React app, so a local install is one process and one URL (`http://localhost:8000`).

```
Browser (React + TypeScript, plain CSS)
   |  fetch, httpOnly cookie, X-Propvera-Client header
   v
FastAPI app (backend/app)
   main.py        middleware: request id, security headers, CSP, global rate limit, error handlers, SPA serving
   routers/       auth, directory (properties/units/tenants/vendors), requests, workorders (+approvals),
                  attachments, communications, notifications, dashboard, reports, org (settings/members/audit/export)
   services/      workflow (status rules), notify (in-app notifications), email (optional SMTP)
   deps.py        authentication, capability checks (require("..")), org-scoped lookup (get_owned), audit log
   ai.py          Anthropic calls with JSON-schema output, error mapping, labelled test stub
   storage.py     file storage abstraction (LocalStorage) + upload validation by file content
   models.py      19 tables; db.py engine + Alembic runner
   |
   v
SQLite file (local)  or  PostgreSQL (cloud, same code)
```

## Key design rules
- **Human in the loop.** AI output is stored as a *suggestion*. Category, priority, approval of spend, verification of work, sending messages and closing requests are always human actions, each recorded in the audit log.
- **Organization isolation.** Every business table carries `org_id`. Lookups by id go through `get_owned()`, which returns 404 (not 403) for another organization's rows so ids are not disclosed.
- **Roles are capabilities.** `permissions.py` maps five roles to named capabilities; routes declare `require("capability")`. The UI reads the same list from `/api/auth/me` to hide controls, but the server is what enforces them.
- **Request status mirrors work-order status** (`services/workflow.py`), so the dashboard, reports and lists always agree.
- **No hard deletes.** Records are archived/cancelled, never removed (drafts of messages are the only deletable thing).
- **Migrations.** Alembic runs at startup (`db.run_migrations`). A test compares the models with the migrated schema and fails on drift.

## Technology choices (and what was deliberately not used)
Python 3.13 / FastAPI / SQLAlchemy 2 / Pydantic 2 / Alembic; React 18 / react-router 7 / Vite / TypeScript; Vitest + Testing Library; Playwright (Chromium) for browser tests.
Plain CSS design system (no Tailwind) and plain `fetch` with a small wrapper (no React Query): fewer dependencies for a solo founder to maintain. Revisit when data-fetching complexity grows.
