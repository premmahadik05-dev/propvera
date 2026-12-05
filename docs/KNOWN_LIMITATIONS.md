# Known issues and limitations

Status vocabulary: **Tested** = an automated test ran and passed in the build sandbox. **Implemented, not fully tested** = code exists but was not exercised end to end. **Not implemented**. **Blocked by external configuration**.

## Blocked by external configuration
- **Live AI** needs your `ANTHROPIC_API_KEY`. Not run against the real Anthropic service (only against a local fake server).
- **Sending email** needs SMTP settings. Tested only against a local fake SMTP server.

## Implemented, not fully tested
- **START_PROPVERA.bat / STOP_PROPVERA.bat** were written carefully but **have never been run on Windows** (the build machine is Linux). They are standard batch/PowerShell; treat the first Windows run as the real test and send us the console text and `logs\` if anything fails.
- Python: the backend needs 3.11 or newer. Tests ran on Python 3.13 and, for v2.6, a fresh install was also tested on 3.11 and 3.12 (suite on 3.11). Node tests ran on Node 22. Python 3.10 cannot install the pinned packages.
- Chrome opening: coded for the standard install paths; falls back to the default browser.
- Browser tests ran on Chromium (Linux) only: not Firefox/Safari/Edge, not a real phone.

## Not implemented
- Password reset by email, two-factor authentication, single sign-on.
- Emailing invitations or notifications (invites are copied manually; notifications are in-app only).
- Scheduler: overdue alerts are generated when someone opens Propvera or the bell (no background job), and nothing is sent when nobody is online.
- Cloud object storage for uploads (a storage interface exists; only local disk is implemented). Virus scanning of uploads.
- Dark mode, internationalisation (US English, US states/ZIP and USD formatting only), accessibility audit with assistive technology (semantic HTML, labels, focus styles and keyboard-closable dialogs are in place, but it has not been audited).
- Tenant-facing portal, SMS, vendor portal, calendar sync, integrations with existing property-management software. (The product plan is to sit alongside them; nothing here connects to them.)
- React Query / Tailwind (deliberately not adopted).

## Security notes
- Rate limiting is **in memory** per process: fine for one local process, not shared across several cloud instances (use a gateway or Redis-backed limiter there).
- Security headers and a strict CSP are set by the app; HTTPS is terminated by your host.
- `npm audit` reports 0 known vulnerabilities for the shipped dependency set at build time; re-run it before each release.
- **This is not production-ready.** It has had no external security review, penetration test, backup/restore drill, load test or monitoring setup. No legal or regulatory compliance (privacy law, tenant-data rules, accessibility law) is claimed.
- Do not enter real tenant information until your own customer-validation and security checks are complete.

## Design (v2.4)
- Dubai imagery is AI-generated and supplied by the owner; it is illustrative and labelled so on the page. Only the hero image is above 1600 px wide and none is 4K; the four 836 px images look softer on high-density screens. See `docs/IMAGES.md` to swap in larger files. Check the generating tool's commercial-use terms before launch.
- Landing-page product images are real app screenshots with fictional demo data. They must be retaken when the app UI changes.
- Website contact details are placeholders until filled in `frontend/src/site.ts`. There is no demo-request form, because it would need somewhere to store leads.
- Tested in Chromium only: the website at 1440, 1280, 768, 390 and 360 px, app screens at 1440, 820 and 390 px. Safari, Firefox and Edge have not been checked.

- No Privacy Policy or Terms pages exist, so the website does not link to any. Add them before any public launch.

- Demo requests: no email notification is sent when a lead arrives (look in Demo requests); there is no CAPTCHA (honeypot, signed time token and rate limits only); the per-IP limiter is in memory (one process) and the IP is behind a proxy unless the proxy passes it through; replies to leads are sent by you outside the app.


## P2 (operational intelligence and property access)
- **Property access is tested, not externally reviewed.** See `PROPERTY_ACCESS.md` for exactly what is proven and what is not (organization-wide aggregates,
  already-delivered notifications, no dedicated test for every route, files not encrypted at rest).
- Restricted members cannot use the Copilot, audit log, export or organization settings.
- P2 features use no AI. Their rules and thresholds are defaults, not validated against outcomes. No scheduler: SLA scans run when the Attention page or bell is opened.
- There are no asset or inspection records, so asset-failure patterns come from request text and inspections are reported as not assessed.
- Vendor ratings do not exist; vendor delay information is counts of recorded delays and late jobs only.
- Not tested in a real phone or in Safari/Firefox. The new pages were checked at 1280 and 390 px in Chromium for horizontal overflow only.

## Final release additions
See `INTAKE_AND_PROVIDERS.md`, `RESIDENT_PORTAL.md` and `VERIFICATION_STATUS.md`. Photo, voice and meaning-based search have never run against a live provider. The resident portal has no password reset, email verification or MFA. Scanned PDFs are refused (no OCR). Firefox, WebKit, real devices and Windows were not tested.

## P3
See `KNOWLEDGE_AND_MEMORY.md`. Not built: resident assistant and portal, photo/voice intake, embeddings and generated answers. Knowledge search is keyword-only, has no PDF support, keeps no original files and is not encrypted at rest.
Maintenance memory and cost history are text and record matches, not AI, and not predictions.
