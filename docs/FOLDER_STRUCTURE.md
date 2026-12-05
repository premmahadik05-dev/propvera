# Folder structure

```
propvera/
  START_PROPVERA.bat, STOP_PROPVERA.bat   Windows start / stop (not yet tested on Windows, see KNOWN_LIMITATIONS.md)
  .env.example                           all settings, documented; copied to .env on first start
  README.md, IMPLEMENTATION_TRACKER.md, docs/
  backend/
    app/            main.py, config.py, db.py, models.py, schemas.py, security.py, permissions.py, deps.py, ai.py,
                    storage.py, ratelimit.py, seed.py, common.py, routers/*, services/*
    alembic/        migrations (0001_baseline_schema.py)
    tests/          pytest suite (auth, roles/isolation, workflow, AI, records, platform)
    requirements.txt, requirements-dev.txt, requirements-postgres.txt
  frontend/
    src/            App.tsx (shell + routes), api.ts, auth.tsx, styles.css, components/, pages/, test/
    dist/           built app served by the backend (rebuilt by START if missing)
  e2e/              Chromium end-to-end tests (slice, roles/approvals/mobile)
  data/             created at run time: propvera.db, uploads/, jwt_secret.key, demo_credentials.txt  (never commit)
  logs/             created at run time by the Windows scripts
```
