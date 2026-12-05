# Implementation tracker (spec rule 20)

Legend: **T** implemented and tested (automated test ran and passed in the build sandbox) · **I** implemented, not fully tested · **N** not implemented · **B** blocked by external configuration.

| Module | Status | Notes |
|---|---|---|
| A. Auth, sessions, password policy, lockout, invitations, org switching | T | cookie+CSRF header, token revocation, expiry, 5 roles |
| B. Roles and permissions (server-enforced capability matrix) | T | matrix test for 4 non-owner roles; UI hides what the server forbids |
| C. Properties / units / tenants / vendors (CRUD, search, filters, paging, archive) | T | no hard deletes; archive blocked by open work |
| D. Requests (12 statuses, due dates, overdue, notes, timeline, edit rules, cancel, priority rules) | T | |
| E. AI classification, extraction, drafts, history summaries | T (fake server) / B (live) | live Anthropic not run: no key |
| F. Work orders, vendor assignment, spend approval, separation of duties, verification, close | T | |
| G. Attachments (type/size/content validation, soft delete, auth-checked download) | T | local disk only |
| H. Communications (template + AI drafts, approval, optional SMTP, manual copy) | T (fake SMTP) / B (real SMTP) | nothing sent automatically |
| I. Notifications (in-app, de-duplicated, preferences, overdue on demand) | T | no scheduler/email |
| J. Dashboard and reports with CSV export (formula-injection safe) | T | |
| K. Settings, team, audit log, data export | T | |
| L. Premium responsive UI (design system, empty/loading/error states, toasts, breadcrumbs, error boundary, mobile menu) | T | Chromium only; 14 pages checked for mobile overflow |
| M. Windows START/STOP scripts | I | **never run on Windows** |
| Alembic migrations + drift test; SQLite and PostgreSQL | T | |
| Security headers, CSP, CORS, rate limits, production guards, request ids | T | rate limiter is in-memory |
| Frontend component tests (Vitest) and browser tests (Playwright/Chromium) | T | |
| Password reset, 2FA, SSO, email invitations, background jobs, object storage, i18n, dark mode, a11y audit | N | see docs/KNOWN_LIMITATIONS.md |
| Cloud deployment | N | readiness documented; nothing deployed |

## v2.1 premium redesign (2026-12-04)
- Done: design system (navy, champagne gold, ivory; bundled Manrope + Cormorant Garamond), public landing page, split-screen sign-in with password show/hide, new app shell, executive dashboard with charts, maintenance inbox with quick filters and priority markers, request lifecycle and work-order workflow steppers, spend-approval and verification panels, property and vendor card directories (table view kept), report charts, consistent restyle of every other screen.
- Unchanged: backend, API, schema, migrations, auth, CSRF, roles, approvals, audit log, data isolation.
- Not done: dark mode, demo-request form (no lead storage), real contact details (placeholders in `frontend/src/site.ts`), non-Chromium browser testing, Windows run of the .bat files.

## v2.2 website redesign (2026-12-04)
- Done: landing page and sign-in page rebuilt to the Dubai luxury brief (palette, DM Serif Display + Inter, geometric P logo and favicon, nav Platform/Solutions/Features/About, hero, product intro with real screenshots, six capabilities, five-step workflow, why section, final CTA, footer with contact placeholder); `?mode=signup` link to the existing sign-up form; docs/IMAGES.md.
- Unchanged: backend (byte-identical to v2.1), API, schema, auth, CSRF, roles, invitations, routes.
- Not done: licensed photography (could not be downloaded in the build environment; SVG fallback plus photo slots), Privacy/Terms pages, remember-me (not supported by the backend), non-Chromium testing, Windows run of the .bat files.

## v2.3 photography-ready layout (2026-12-04)
- Done: new hero supporting text, residential portfolio section, seven responsive photo slots with SVG fallback (wiring checked in Chromium with throwaway images, then removed), docs/IMAGES.md with exact file names and sizes.
- Not done: the photographs themselves (all photo hosts were blocked in the build environment; must be supplied and licensed by Prem).

## v2.4 Dubai imagery (2026-12-04)
- Done: five supplied images optimized to WebP (make-photos.py), hero from the 1672 px image, residential, capabilities, featured-locations and why-panel imagery, sign-in panel, hero copy and CTAs per owner, image-load check in Chromium.
- Limits: four images are only 836 px wide; none is 4K; AI-generated, commercial-use terms of the tool not verified.

## v2.5 Windows startup diagnostics (2026-12-04)
- Reported: server logged startup complete, launcher said it did not start in 30 s, `/` showed Internal Server Error. Not reproduced on Linux; root cause unconfirmed pending Prem's `logs\server.log` and `netstat` output.
- Done: launcher health check via Python helper on 127.0.0.1 (health, ready, web page), port-conflict detection by what the port answers, 90 s wait with progress and full diagnostics, log rotation, STOP via netstat, `service: propvera` in `/api/health`, startup log of web-app path, response-finishing errors in the middleware now logged and returned as JSON.
- Not done: confirmation on Windows.

## v2.7 Final brand identity (2026-12-04)
- Done: founder dropped the P monogram and approved Option A "Tower Portal"; 18 SVG assets (horizontal, stacked, transparent, dark, light, white, emblems, app and sidebar icons) + 16 high-resolution PNGs + favicon 16/32/48/64, ICO and manifest generated from `frontend/brand/build_brand.py`; applied to landing, sign-in, create-organization, sidebar, loading state, favicon; dashboard screenshot on the landing page retaken; superseded P-logo files removed (`emblem-simple-gold.svg`, `docs/brand/logo-concepts.png`, hairline-ring code).
- Not done: trademark/similarity search; user testing of the logo; Windows run of the .bat files.

## v2.7 Landing page motion (2026-12-04)
- Done: hero, scroll, interaction, showcase and CTA/footer motion (docs/MOTION.md); product walkthrough with five real screenshots (one new: completed work order); fonts preloaded (layout shift 0.15 to 0); 6 new tests.
- Not done: judging the feel of the motion on real devices; Safari and Firefox.

## v2.6 Backend startup fix (2026-12-04)
- Root cause (confirmed by reproduction): unpinned transitive `opentelemetry-api` resolved to 1.46.0, whose `_logs.get_logger` arguments are keyword-only; FastAPI 0.165.1 calls it positionally in every request, so every route returned a plain-text HTTP 500, which the launcher saw as a failed health check.
- Done: `opentelemetry-api==1.45.3` pinned, `backend/constraints.txt` (verified full set), FastAPI `telemetry={"logs": False}`, startup self-check that fails fast with a clear message, launcher installs with constraints, imports the app before starting, requires Python 3.11, names the program holding port 8000, 6 new tests.
- Not done: confirmation on Windows.

## 2026-12-05 demo requests
- [x] leads table + migration 0002, public form endpoint with spam defences, admin API and screens, landing form (tests: backend 166, frontend 76, browser e2e 16/16)
- [ ] Awaiting from owner: text-free originals for the security and card image slots (docs/IMAGES.md)

## 2026-12-05 P1 intelligence
- [x] rule triage, duplicates, vendor matching, Copilot, AI Control Center, per-org AI switches, live-check, migration 0003 (tests: backend 195 on SQLite and PostgreSQL, frontend 84, browser 9/9 plus older suites)
- [ ] Live AI never tested (no key). Run live check after adding ANTHROPIC_API_KEY.
- [ ] P2/P3 not started: photo/audio, predictive, resident portal, vendor ratings (roadmap)

## P2 (2026-12-05)
Implemented and tested (automated): property access (13 dedicated tests plus route inventory), evidence verification, SLA alerts, recurring detection, analytics, property health, with UI pages and a browser e2e. Not verified: external security review, non-Chromium browsers, Windows launch scripts, live AI (unused by P2).

## P3 (2026-12-05)
Built and tested (automated, no live AI): maintenance memory, cost history, potential risks, knowledge upload and cited keyword search, Control Center rows. Not built: resident assistant, multimodal intake, embeddings.
