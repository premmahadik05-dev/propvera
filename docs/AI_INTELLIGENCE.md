# Propvera intelligence: what exists, what was tested, what was not

Vocabulary used everywhere (Control Center, README, reports):
* **Implemented**: the code exists.
* **Integration tests passed**: automated tests pass. AI features are tested against a **local fake** of the provider, which proves the plumbing, not model quality.
* **Live AI not yet tested**: no real provider call has succeeded.
* **Live AI tested successfully**: only after someone presses **Run live check** in the AI Control Center and a real provider call succeeds. Even then, answer quality is not benchmarked.

## Feature status (2026-12-05)
| Feature | Needs AI? | Implemented | Integration tests | Live AI | Notes |
|---|---|---|---|---|---|
| Rule-based triage (priority, safety flags, areas, missing information, next action, explanations) | No | Yes | Yes (`tests/test_intelligence.py`, `e2e/intelligence.e2e.cjs`) | n/a | Keyword rules; "no rule matched" is a normal result. Never sets a priority by itself. |
| Duplicate request detection | No | Yes | Yes | n/a | Word-overlap score over 30 days of open requests. Not AI. |
| Vendor matching | No | Yes | Yes | n/a | Trade, service-area text, workload, job history and cost from your own records. Ratings are not stored, so not used. Never assigns. |
| Property Manager Copilot | Optional | Yes | Yes | AI routing not live-tested | 11 fixed question types over organization-scoped data. Answers are built from rows, never generated. Optional AI only picks the question type and sees no records. |
| AI classification | Yes | Yes | Yes (fake provider) | Not yet tested | Existing feature. Suggestion only; a person approves. |
| AI message drafts | Yes | Yes | Yes (fake provider) | Not yet tested | Existing. A person edits and sends. |
| AI history summaries | Yes | Yes | Yes (fake provider) | Not yet tested | Falls back to a plain count when AI is off. |
| AI Control Center | n/a | Yes | Yes | n/a | Status is computed from configuration, switches and recorded live checks. |
| Photo and audio understanding | | **Not built** | | | Photos can be attached as files only. |
| Predictive maintenance, operational learning | | **Not built** | | | Roadmap. |
| Resident self-service intake | | **Not built** | | | Staff log requests. |
| Vendor ratings and feedback | | **Not built** | | | So matching cannot use them. |

## Safety rules enforced in code
* Every query is scoped to the caller's organization; other organizations' rows return 404 or never appear.
* **Property-level access restrictions exist since P2** (see PROPERTY_ACCESS.md). The Copilot reads organization-wide records, so it is refused for members who are restricted to specific properties.
* Tenant names, phones and emails are never in Copilot or vendor-match output, and are not sent to any AI.
* AI can only suggest. It cannot assign a vendor, approve spend, send a message, change a status or close a request. Closing still needs verified work.
* Emergencies are suggested by rules for human escalation. Nothing is auto-classified as an emergency without a person.
* Request text and questions are treated as untrusted data in every prompt.
* Organizations can switch AI classification, drafting, history summaries and Copilot AI routing off. The server enforces the switches. The app works fully with AI off.
* API keys are read only from the server's environment or `.env`. They are never returned by any endpoint, logged, put in the browser, or packaged in the ZIP.

## Turn AI on (Windows)
1. Create a key in the Anthropic Console and set a spending limit there.
2. Open the Propvera folder in File Explorer. If `.env` does not exist, run `START_PROPVERA.bat` once (it creates `.env` from `.env.example`), then run `STOP_PROPVERA.bat`.
3. Open `.env` with Notepad (right-click, Open with, Notepad; if you cannot see it, enable View > Show > Hidden items, and file name extensions).
4. Find the line `ANTHROPIC_API_KEY=` and paste your key right after the equals sign, with no spaces or quotes: `ANTHROPIC_API_KEY=sk-ant-...`. Save the file. Do not share or commit `.env`.
5. Run `STOP_PROPVERA.bat`, then `START_PROPVERA.bat`.
6. Open **AI Control Center**. It should say "Anthropic API configured" and "Live AI not yet tested". Press **Run live check** (owner or administrator). Only if that succeeds does it change to "Live AI tested successfully".
7. If the check fails, the Control Center shows the reason (for example `auth_failed` means the key was rejected).
Optional: `PROPVERA_AI_MODEL` changes the model. `PROPVERA_PUBLIC_AI_DEMO=true` turns on the website's sample box (it spends your API budget; leave it off unless you want it).

## Limitations, stated plainly
* The Windows `.bat` launchers have never been run on Windows by the builders.
* No live AI call has been made, so model quality, latency and cost per call are unknown.
* The Copilot answers only its 11 question types. It does not do open-ended analysis.
* Rule triage is keyword based. Misspellings and unusual wording can be missed.
* Vendor matching treats a service area as plain text containment (city, region, postal code or property name).
* Completion time is measured from work order created to completed, which includes waiting time.
