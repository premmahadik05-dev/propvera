import { label, fmtDateTime, type R } from "../api";
import { Alert, Icon } from "./ui";

const DISCLAIMER = "AI suggestions are not a professional inspection, engineering or safety diagnosis. A person must review them before acting.";

export default function AIPanel({ req, aiConfigured, aiMessage, canRun, busy, onRun, onUse }: { req: R; aiConfigured: boolean; aiMessage?: string; canRun: boolean; busy: boolean; onRun: () => void; onUse?: (r: R) => void }) {
  const ai = req.ai_result as R | null;
  const stub = req.ai_provider === "stub";
  return (<section className="ai-panel" aria-label="AI suggestion">
    <div className="ai-head"><h2 className="row" style={{ gap: ".5rem" }}><Icon name="sparkle" />AI suggestion <span className="ai-label">Suggestion only</span>{stub && <span className="badge amber">TEST STUB, not real AI</span>}</h2>
      {canRun && <button className="btn sm navy" onClick={onRun} disabled={busy || !aiConfigured}>{busy ? "Analysing..." : ai ? "Run again" : "Classify with AI"}</button>}</div>
    <div className="ai-body stack">
      <div className="human-gate"><Icon name="shield" size={15} />Human approval is required. Nothing on this request changes until a person reviews and approves it.</div>
      {!aiConfigured && <Alert kind="warn"><div><strong>AI is not configured.</strong> {(aiMessage || "Add ANTHROPIC_API_KEY to the .env file and restart.").replace(/^AI is not configured\.\s*/, "")} You can still review and classify this request by hand below.</div></Alert>}
      {req.ai_status === "failed" && <Alert kind="error"><div><strong>The last AI run failed.</strong> {req.ai_error}</div></Alert>}
      {req.ai_status === "not_run" && aiConfigured && !ai && <p className="muted">AI has not looked at this request yet. It will only <em>suggest</em> a category and priority. Nothing changes until you approve.</p>}
      {ai && (<>
        {(ai.safety_concern || ai.flagged) && <Alert kind="error"><div><strong>Flagged for careful review.</strong> {ai.safety_notes || ai.flag_explanation}</div></Alert>}
        <p><strong>Summary:</strong> {ai.summary}</p>
        <div className="row"><span className="badge navy">Category: {label(ai.category)} ({ai.category_confidence} confidence)</span><span className={`badge ${ai.suggested_priority === "emergency" ? "red" : "amber"}`}>Suggested priority: {label(ai.suggested_priority)}</span><span className="badge">Trade: {label(ai.recommended_trade)}</span><span className="badge">Overall confidence: {ai.confidence}</span></div>
        <p className="small muted">{ai.priority_reasoning}</p>
        {ai.facts?.length > 0 && <div><div className="label">Details found</div><div>{ai.facts.map((f: R, i: number) => <span key={i} className="chip" title={f.basis === "confirmed" ? "Stated in the request" : "Inferred by the AI, please verify"}>{label(f.field)}: {f.value} · {f.basis}</span>)}</div></div>}
        {ai.missing_information?.length > 0 && <div><div className="label">Missing information</div><ul style={{ margin: ".2rem 0", paddingLeft: "1.1rem" }}>{ai.missing_information.map((m: string, i: number) => <li key={i}>{m}</li>)}</ul></div>}
        {ai.follow_up_questions?.length > 0 && <div><div className="label">Questions to ask the tenant</div><ul style={{ margin: ".2rem 0", paddingLeft: "1.1rem" }}>{ai.follow_up_questions.map((m: string, i: number) => <li key={i}>{m}</li>)}</ul></div>}
        {ai.uncertain_classifications?.length > 0 && <div><div className="label">Uncertain</div>{ai.uncertain_classifications.map((u: R, i: number) => <p key={i} className="small">{label(u.field)}: could be {u.candidates.join(" or ")}. {u.reason}</p>)}</div>}
        <div className="small faint">{req.ai_provider === "stub" ? "Test stub" : `Model ${req.ai_model}`} · {fmtDateTime(req.ai_ran_at)}</div>
        {onUse && <div><button className="btn sm" onClick={() => onUse(ai)}>Use these suggestions in the review form</button></div>}
        {req.ai_overridden != null && <div className="small">{req.ai_overridden ? "A person changed the AI suggestion during review." : "A person accepted the AI suggestion."}</div>}
      </>)}
      <div className="small faint">{DISCLAIMER}</div>
    </div></section>);
}
