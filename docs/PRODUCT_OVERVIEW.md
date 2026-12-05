# Propvera: product overview

Propvera helps residential property managers coordinate maintenance: requests come in, a person reviews and prioritizes them, work is assigned
to a vendor, completion is backed by evidence and verified by a person, and the history shows what keeps happening.

**Principles:** a person decides; rules are preferred to AI where rules are enough; every suggestion shows why; nothing is invented; the
app is fully usable without an AI key.

| Area | What it does | AI used? |
|---|---|---|
| Requests, work orders, approvals, communications, attachments | Core workflow with roles, spend approval, audit log | No (optional AI classification and drafting) |
| Rule triage, duplicates, vendor matching, Copilot | Explainable suggestions from your own records | No (AI optionally routes Copilot questions) |
| Evidence-based completion and verification | Report, evidence checks, human decision, reopen | No |
| SLA and delay alerts | Configurable service levels, attention list | No |
| Recurring issues, analytics, property health | Patterns, filtered figures, named factors | No |
| Maintenance memory, cost history, potential risks | Past similar cases, recorded costs, fixed rules | No |
| Knowledge base | Upload documents, cited keyword search | No |
| Property-level access | Restrict members to chosen properties | No |

Also built, not verified against live providers: resident portal and assistant (no AI), PDF knowledge upload, photo and voice intake, meaning-based search through a configurable embedding provider. Not built: OCR, vendor ratings, predictive maintenance.
Live AI has never been tested because no key was available. See `AI_MODULES.md` for the status of every module and `KNOWN_LIMITATIONS.md`.
