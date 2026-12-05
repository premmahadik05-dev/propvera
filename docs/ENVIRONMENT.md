# Environment variables

Set in `.env` next to `START_PROPVERA.bat` (copy `.env.example`). Never commit `.env`; it is excluded from the ZIP.
`PROPVERA_ENV`, `PROPVERA_DATA_DIR`, `PROPVERA_UPLOAD_DIR`, `DATABASE_URL` (SQLite by default; PostgreSQL URL for production), `JWT_SECRET` (set a long random value in production),
`COOKIE_SECURE`, `CORS_ORIGINS`, `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL`, `PROPVERA_AI_MODEL`, `PROPVERA_AI_TIMEOUT_SECONDS`, `PROPVERA_AI_PROVIDER`, `PROPVERA_PUBLIC_AI_DEMO`,
`PROPVERA_LEAD_ADMIN_EMAILS`, `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`, `PROPVERA_DEMO_MODE`, `PROPVERA_FRONTEND_DIST`, `LOG_LEVEL`.
Descriptions and defaults are in `.env.example` and `DEPLOYMENT.md`. Migrations: `cd backend && python -m alembic upgrade head` (the launcher does this); see `DATABASE.md`.
