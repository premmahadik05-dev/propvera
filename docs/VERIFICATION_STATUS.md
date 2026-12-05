# What was and was not verified (final release)

| Area | Status |
|---|---|
| Backend tests on SQLite and PostgreSQL 16 | Run in this build (counts in RELEASE_NOTES.md) |
| Frontend tests, Chromium end-to-end tests | Run in this build |
| Firefox and WebKit end-to-end | **NOT TESTED**: the browser downloads were blocked in the build environment. Run `cd e2e && npx playwright install firefox webkit`, then set the browser in `lib.cjs` (`chromium` to `firefox` or `webkit`) and run `node p4.e2e.cjs`. |
| Real Safari, real phones and tablets | **NOT TESTED.** Narrow-viewport runs in Chromium are emulation, not device testing. |
| Windows launchers (START/STOP_PROPVERA.bat) | **NOT TESTED on Windows** (no Windows machine). Steps: extract the ZIP to a folder without spaces, double-click START_PROPVERA.bat, expect "Propvera is running", sign in with the credentials in `data\demo_credentials.txt`, run STOP_PROPVERA.bat, start again, confirm the data is still there. Then delete `.env` and `data\` to test first-run, and test with `ANTHROPIC_API_KEY` empty (the app must say AI is not configured). Send `logs\` output if anything fails. |
| Live Anthropic calls (classification, summaries, drafts, Copilot, vision) | **NOT TESTED** (no key). Run `scripts\live_ai_check.py`. |
| Speech and embedding providers | **NOT TESTED** (no keys). |
| External security review / penetration test | **NOT DONE.** |
