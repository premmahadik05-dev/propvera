# Cloud deployment readiness

**Status: ready to be deployed for a private pilot after the checklist below; NOT production-ready.** Nothing has been deployed and nothing will be without your explicit approval.

## What is already cloud-friendly
- Same code on SQLite and PostgreSQL (suite run on both); Alembic migrations; config only from environment variables; no secrets in code or frontend; production guards that refuse to start unsafely; health (`/api/health`) and readiness (`/api/ready`) endpoints; request-id logging to stdout; static React build served by the app (or put it on a CDN).
- Storage interface for uploads (local disk implemented). On a host with an ephemeral disk you must add an object-storage backend first (`storage.py`, four methods).

## Minimum production settings
```
PROPVERA_ENV=production
JWT_SECRET=<long random, e.g. 64+ chars>
DATABASE_URL=postgresql://user:pass@host:5432/db       # pip install -r backend/requirements-postgres.txt
CORS_ORIGINS=https://your-domain
ANTHROPIC_API_KEY=...   (optional)       SMTP_*  (optional)
```
Run: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` from `backend/`, behind HTTPS (cookies are `Secure`, HSTS is sent). The process runs migrations at startup.

## Suggested path within the budget (verify prices yourself before buying anything)
Managed Postgres with backups (Supabase/Neon/Railway free-to-low tiers), one small container host for the API (Railway/Render/Fly), the AI key with a hard monthly cap. Decide the host and domain yourself; none is configured here.

## Before real customers (checklist)
- [ ] Gate A done (10 interviews / 5 same problem / 1 verbal pilot)
- [ ] External security review of auth, isolation and uploads; dependency audit (`pip-audit`, `npm audit`)
- [ ] Backups + a tested restore; error monitoring; uptime check on `/api/ready`
- [ ] Object storage for uploads; shared (Redis/gateway) rate limiting if more than one instance
- [ ] Password reset by email and 2FA for admins; privacy policy and terms reviewed by a lawyer
- [ ] Load test with realistic data volumes; accessibility audit
