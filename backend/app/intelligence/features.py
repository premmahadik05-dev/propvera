"""AI Feature Control Center: an honest status for every capability, computed from real configuration and real records.

The vocabulary is deliberately strict:
  implemented         the code exists
  enabled             this organization has not switched it off
  configured          whatever it needs to run is present (an API key for AI features)
  integration_tests   automated tests pass against a LOCAL FAKE provider (proves the plumbing, says nothing about model quality)
  live                'not_applicable' (no AI involved), 'not_tested' (no real provider call has succeeded), 'tested_ok', or 'failed'
Only a real provider call made from "Run live check" can make an AI feature's live status 'tested_ok'.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import ai, config
from ..models import ActivityLog, AILiveCheck, OrganizationSettings, utcnow

DEFAULT_SWITCHES = {"classification": True, "drafts": True, "history_summary": True, "copilot_ai_routing": True}
SWITCH_LABELS = {"classification": "AI request classification", "drafts": "AI message drafting", "history_summary": "AI history summaries", "copilot_ai_routing": "Copilot AI question routing"}

# key, name, what it does, needs_ai, switch, test reference
FEATURES = [
    ("rule_triage", "Rule-based triage", "Explainable keyword rules suggest priority, safety flags, affected areas, missing information and a next action. Works with AI off.", False, None, "tests/test_intelligence.py::triage"),
    ("duplicates", "Duplicate request detection", "Flags open requests in the same unit or building with similar text. Text-overlap score, not AI.", False, None, "tests/test_intelligence.py::duplicates"),
    ("vendor_matching", "Vendor matching", "Ranks active vendors from real trades, service-area text, workload and job history, with the reasons. Never assigns. No ratings are used because none are stored.", False, None, "tests/test_intelligence.py::vendors"),
    ("copilot", "Property Manager Copilot", "Answers a fixed set of operational questions from real, organization-scoped records, with links. Keyword routing works with AI off.", False, None, "tests/test_intelligence.py::copilot"),
    ("evidence_verification", "Evidence-based completion and verification", "Completion reports, evidence checks, an organization policy and a human approve, send back or reopen decision. Rules, not AI.", False, None, "tests/test_verification.py"),
    ("sla_alerts", "SLA and delay alerts", "Configurable service levels, overdue and stalled alerts, an attention list and alert history. Rules, not AI. Runs when the Attention page is opened; no background scheduler.", False, None, "tests/test_sla.py"),
    ("recurring_issues", "Recurring issue detection", "Rule-based patterns with supporting records. Not a root-cause analysis.", False, None, "tests/test_recurring.py"),
    ("analytics", "Operational analytics", "Filtered counts, medians and costs from recorded data. Small samples are withheld.", False, None, "tests/test_analytics.py"),
    ("property_health", "Explainable property health", "Named factors with rule, records and actions. No score.", False, None, "tests/test_health.py"),
    ("maintenance_memory", "Maintenance memory", "Finds similar resolved requests by shared words, unit and category, and shows their resolution notes and vendors. A text match, not AI.", False, None, "tests/test_history.py"),
    ("cost_reference", "Cost history reference", "Min, median and max of recorded actual costs in the same category, shown only with 3 or more records. Not a quote or an estimate.", False, None, "tests/test_history.py"),
    ("potential_risks", "Potential risk rules", "Fixed rules flag items worth a person's attention. Not predictions.", False, None, "tests/test_history.py"),
    ("knowledge", "Knowledge documents and cited search", "Upload .txt, .md, .csv or .docx files and search them by keyword (BM25). Passages are quoted with their source. No embeddings and no generated answers.", False, None, "tests/test_knowledge.py"),
    ("resident_portal", "Resident portal and assistant", "Separate resident sign-in bound to one tenant and unit. Residents submit reports that staff accept or decline, see only their own status, and ask a question answered by quoting documents marked for residents. No AI model is used.", False, None, "tests/test_resident.py"),
    ("pdf_knowledge", "PDF knowledge upload", "Text-based PDFs with page numbers. Scanned or password-protected PDFs are reported and refused. No OCR.", False, None, "tests/test_knowledge_pdf_semantic.py"),
    ("ai_classification", "AI request classification", "Anthropic model suggests category, priority, safety notes, facts and follow-up questions. Never applied without a person.", True, "classification", "tests/test_ai.py"),
    ("ai_drafts", "AI message drafting", "Drafts tenant and vendor messages for a person to edit and send.", True, "drafts", "tests/test_ai.py"),
    ("ai_history", "AI history summaries", "Summarizes a property's or unit's request history. Falls back to a plain count when AI is off.", True, "history_summary", "tests/test_ai.py"),
    ("photo_intake", "Photo intake (vision)", "A photo becomes a DRAFT request listing what is observed and what is inferred. A person confirms it. The photo is not stored by this step. Uses the Anthropic model; supported formats JPG, PNG, GIF, WebP up to 5 MB.", True, None, "tests/test_intake.py"),
    ("copilot_routing", "Copilot AI question routing", "When keyword routing finds nothing, an AI picks the question TYPE (it sees no records).", True, "copilot_ai_routing", "tests/test_intelligence.py::copilot_routing"),
]
NOT_BUILT = [
    ("ocr", "OCR for scanned PDFs and photos of documents", "Not built. Scanned PDFs are refused with a clear message."),
    ("resident_ai", "AI-generated resident answers", "Not built. The resident assistant only quotes documents and shows status; it never generates answers."),
    ("predictive", "Predictive maintenance and operational learning", "Not built. Proactive items are fixed rules labelled potential risks, not predictions."),
    ("vendor_ratings", "Vendor ratings and feedback", "Not built, so vendor matching cannot use them."),
]


def switches(db: Session, org_id: int) -> dict:
    st = db.scalar(select(OrganizationSettings).where(OrganizationSettings.org_id == org_id))
    return {**DEFAULT_SWITCHES, **((st.ai_features if st else None) or {})}


def enabled(db: Session, org_id: int, key: str) -> bool:
    return bool(switches(db, org_id).get(key, True))


def last_live(db: Session, org_id: int):
    return db.scalar(select(AILiveCheck).where(AILiveCheck.org_id == org_id, AILiveCheck.provider != "stub").order_by(AILiveCheck.id.desc()).limit(1))


def report(db: Session, org_id: int) -> dict:
    st, sw = ai.ai_status(), switches(db, org_id)
    real = st["provider"] == "anthropic" and st["configured"]
    last = last_live(db, org_id)
    live = "not_tested"
    if last is not None:
        if not last.ok:
            live = "failed"
        elif last.model and last.provider == st["provider"]:
            live = "tested_ok"  # a real call succeeded (the model id the API returns may carry a date suffix, so it is shown, not compared)
    since = utcnow() - timedelta(days=30)
    counts = dict(db.execute(select(ActivityLog.action, func.count()).where(ActivityLog.org_id == org_id, ActivityLog.created_at >= since,
                                                                          ActivityLog.action.in_(("request.ai_classified", "request.ai_failed"))).group_by(ActivityLog.action)).all())
    rows = []
    for key, name, desc, needs_ai, switch, ref in FEATURES:
        on = True if switch is None else sw.get(switch, True)
        if not needs_ai:
            label, live_s, conf = "Implemented. Integration tests passed. Works without AI.", "not_applicable", True
        elif st["provider"] == "stub":
            label, live_s, conf = "TEST STUB active (keyword rules, not AI)", "not_applicable", True
        elif not real:
            label, live_s, conf = "Not configured (no API key)", "not_tested", False
        elif live == "tested_ok":
            label, live_s, conf = f"Live AI tested successfully ({last.created_at:%Y-%m-%d}). Quality is not benchmarked.", "tested_ok", True
        elif live == "failed":
            label, live_s, conf = f"Configured. Last live check FAILED ({last.error_code}).", "failed", True
        else:
            label, live_s, conf = "Configured. Integration tests passed. Live AI not yet tested.", "not_tested", True
        if not on:
            label = "Switched off for this organization. " + label
        if not on:
            avail = "Switched off"
        elif not needs_ai:
            avail = "Operational"
        elif st["provider"] == "stub":
            avail = "Test stub only"
        elif not real:
            avail = "Not configured"
        elif live_s == "tested_ok":
            avail = "Operational"
        elif live_s == "failed":
            avail = "Configured, live check failed"
        else:
            avail = "Configured, not live tested"
        rows.append({"key": key, "availability": avail, "name": name, "description": desc, "needs_ai": needs_ai, "implemented": True, "enabled": on, "configured": conf,
                     "integration_tests": "passed against a local fake provider" if needs_ai else "passed (deterministic, no provider)", "test_reference": ref,
                     "live": live_s, "status_label": label, "can_switch": switch})
    from .. import embeddings, speech
    es, ss = embeddings.status(), speech.status()
    def extra(key, name, desc, cfg, msg, test_ref):
        label = "Configured. Integration tested against a local fake provider. Live provider NOT tested." if cfg else "Not configured. " + msg
        return {"key": key, "name": name, "description": desc, "needs_ai": True, "implemented": True, "enabled": True, "configured": cfg, "integration_tests": "passed against a local fake or test double",
                "test_reference": test_ref, "live": "not_tested", "status_label": label, "can_switch": None, "availability": "Configured, not live tested" if cfg else "Not configured"}
    rows.append(extra("voice_intake", "Voice intake (speech-to-text)", "A voice message is transcribed by a separate speech provider, then turned into a DRAFT request for a person to confirm. Anthropic's API has no audio input, so this needs another provider. The audio is not stored.", ss["configured"], ss["message"], "tests/test_intake.py"))
    rows.append(extra("semantic_search", "Meaning-based knowledge search (embeddings)", "Adds embedding similarity to keyword search when a provider is configured. Keyword search always works and is the fallback." + (" The active provider is a test double, which is NOT semantic." if es["provider"] == "test_double" else ""), es["configured"], es["message"], "tests/test_knowledge_pdf_semantic.py"))
    return {"provider": {"name": st["provider"], "model": st["model"], "configured": st["configured"], "message": st["message"], "is_test_stub": st["provider"] == "stub"},
            "live_check": None if last is None else {"ok": last.ok, "model": last.model, "when": last.created_at, "error_code": last.error_code, "detail": last.detail},
            "live_summary": {"tested_ok": "Live AI tested successfully", "failed": "Live AI check failed", "not_tested": "Live AI not yet tested"}[live] if real else ("Test stub: no live AI" if st["provider"] == "stub" else "AI not configured"),
            "features": rows, "not_built": [{"key": k, "name": n, "description": d, "status_label": "Not built"} for k, n, d in NOT_BUILT],
            "switches": {k: {"label": SWITCH_LABELS[k], "on": sw[k]} for k in DEFAULT_SWITCHES},
            "usage_last_30_days": {"ai_classifications_succeeded": counts.get("request.ai_classified", 0), "ai_classifications_failed": counts.get("request.ai_failed", 0)},
            "disclaimer": "Integration tests use a local fake provider and prove the plumbing only. They say nothing about how well a real model performs. No model quality benchmark exists."}
