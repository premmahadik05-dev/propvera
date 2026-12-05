# AI and intelligence modules: status

The AI Control Center page (`/ai-center`) computes these statuses from the real configuration. Vocabulary:
**Implemented** (code exists), **Configured** (what it needs is present), **Integration tested** (passes against a local fake provider; says nothing about model quality),
**Live AI tested** (only after a real provider call succeeded from "Run live check"), **Operational** (usable now: no AI needed, or a live check succeeded),
**Not configured** (needs an API key), **Not available** / **Not built**.

| Module | Needs a provider? | Status in this build |
|---|---|---|
| Rule triage, duplicates, vendor matching, Copilot (keyword routing) | No | Implemented, tested, operational |
| Evidence verification, SLA alerts, recurring, analytics, property health | No | Implemented, tested, operational |
| Maintenance memory, cost history, potential risks | No | Implemented, tested, operational |
| Knowledge documents and keyword search | No | Implemented, tested, operational (keyword only) |
| AI classification, drafting, history summaries, Copilot AI routing | Anthropic API key | Implemented, integration tested with a fake provider. **Not configured** here and **live AI not tested** |
| Resident portal and assistant | No | Implemented, tested, operational (no AI; quotes shared documents only) |
| PDF knowledge upload | No | Implemented, tested, operational (text PDFs only; no OCR) |
| Photo intake (vision) | Anthropic API key | Implemented, integration tested with a fake provider. **Not configured** here, **live not tested** |
| Voice intake | Speech provider key (Anthropic has no audio input) | Implemented, integration tested with a fake provider. **Not configured**, **live not tested** |
| Meaning-based search | Embedding provider key | Implemented, integration tested with a test double that is NOT semantic. **Not configured**, **live not tested** |
| Vendor ratings, OCR, predictive maintenance | n/a | **Not built** |

Provider setup (Anthropic): put `ANTHROPIC_API_KEY=...` in `.env`, restart, open the AI Control Center and press "Run live check". Details in `AI_GUIDE.md`.
Switches per module are in the AI Control Center (organization-wide members only).
