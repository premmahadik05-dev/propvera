# Security notes

This is a description of what the code does and what was tested. **No external security review or penetration test has been done.**
Do not treat the demo as production-ready. See `DEPLOYMENT.md` for what a real deployment still needs.

## Reviewed and tested (automated)
- **Authentication:** passwords hashed; cookie session with CSRF header; sign-out everywhere; sign-in rate limit. Tests: `test_auth.py`, `test_roles.py`.
- **Authorization on every route.** `tests/test_route_inventory.py` classifies every API route as public, user-only, property-scoped, organization-wide, blocked for restricted members or platform-level, and fails when a new route is not classified. Roles decide the action; property access (see `PROPERTY_ACCESS.md`) narrows the records.
- **Tenant (organization) isolation:** every query is filtered by organization; other-organization ids return 404. Tests exist for each feature file, including knowledge documents.
- **Uploads:** attachments are checked by content (magic bytes), size-limited and stored under random keys, served only through an authorized endpoint. Knowledge uploads accept only `.txt .md .csv .docx`, 5 MB, UTF-8 text or a valid `.docx` zip (unpacked size capped, no external entities); the original file is not kept.
- **Input validation:** request bodies are validated by Pydantic models with length limits; enumerated fields are constrained in the database.
- **Secrets:** `ANTHROPIC_API_KEY`, SMTP and JWT secrets come only from the environment or `.env`. `.env` is excluded from the ZIP and git. A search of the frontend bundle, the backend source and the packaged ZIP found no key. The AI status endpoint reports whether a key is set, never the key.
- **Logging:** access logs record method, path, status and timing; they do not include request bodies. Knowledge search questions and AI prompts are not written to the audit log. The audit log records who did what and when.
- **Browser protections:** Content-Security-Policy (`default-src 'self'`, no framing), `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` on API responses.
- **Prompt injection:** the only language-model calls are request classification, message drafting, history summaries and Copilot question routing. The model output is stored as a suggestion and is never executed or applied without a person. The Copilot uses AI only to choose a question type; answers are built from database rows. Knowledge search uses no model, so text in a document is not interpreted as instructions. Request text is passed to the model as data inside a fixed prompt, but **no adversarial prompt-injection test suite has been run against a live model.**
- **Retrieval security:** knowledge search reads only the caller's organization and, for restricted members, only their properties' documents plus organization-wide ones (`test_knowledge.py`).

## Known weaknesses and gaps
- Not externally reviewed. Not penetration tested.
- Files and knowledge text are stored unencrypted on the server's disk or database.
- Rate limiting is in memory, per process (resets on restart, not shared between workers).
- Session tokens live in cookies; there is no multi-factor authentication, password reset email flow or single sign-on.
- Notifications delivered before a member's property access was narrowed keep their titles.
- Organization-wide aggregates (vendor directory, AI usage counts) are visible to restricted members.
- Free-text fields can hold anything a person types; Propvera does not scan for personal data.
- Dependencies are pinned (`backend/constraints.txt`) but have not been scanned for vulnerabilities in this build.
- The Windows `.bat` launchers have not been run on Windows.

## Audit of the final release additions (what was reviewed, found and changed)
Reviewed by reading the code and by tests; not by anyone outside this project.
- **Authentication and realms.** Resident tokens use a different signing key and a type claim; staff and resident tokens are rejected by each other's endpoints and cookies (tested both directions). Sign-in is rate limited by email and IP; unknown emails cost the same time as wrong passwords.
- **Authorization and isolation.** Every route is classified in `test_route_inventory.py` (including a RESIDENT group). Resident queries filter by the resident's own tenant id; the unit is copied from the tenant record. Staff-side resident routes follow property access. Tests: resident-to-resident, organization-to-organization, restricted staff member, document visibility (shared / other property / internal).
- **Uploads and retrieval.** PDF, DOCX, text, image and audio uploads are checked by content, size and structure; documents are filtered by organization, property and resident visibility in the SQL query before ranking (keyword and embedding). Answers are quoted text, so a document cannot instruct the app. The embedding provider receives document text when you enable it.
- **Secrets.** All provider keys (`ANTHROPIC_API_KEY`, embedding, speech, SMTP, JWT) come from the environment/`.env` only, are never returned by any endpoint and are absent from the frontend bundle and ZIP (checked by search). `.env.example` has empty placeholders.
- **Logging.** **Finding, fixed:** the access log wrote one-time invitation tokens (`/invitations/<token>`, staff and resident) in the URL path; tokens are now replaced by `[token]` (test added). Questions, transcripts and AI prompts are not logged; resident and knowledge audit entries record that something happened, not what was asked.
- **Error handling.** **Finding, fixed:** a missing PDF library would have returned a generic server error; it now returns a clear message. Provider failures (auth, rate limit, timeout, bad output) are mapped to explicit 502/503 messages and never leak provider responses or keys.
- **Migrations.** 0009 and 0010 run up, down and up on a seeded SQLite copy and on empty PostgreSQL, and the whole suite passes on both.
- **Open risks:** no per-file time limit on PDF parsing (size and page limits only); in-memory rate limits; residents have no password reset, email verification or MFA; vectors and documents are stored unencrypted; no antivirus scan on uploads; no external penetration test; the resident portal has had no review by a person outside this project.
