import { useEffect, useRef, useState } from "react";
import { Icon } from "./ui";

/* DEMO DATA. These three requests and their "suggestions" were written by hand to show the *shape* of an AI classification
   (the same fields the real feature returns: summary, category, priority, trade, safety flag, missing information, follow-up questions).
   They are NOT output from a live AI call, and the component says so on screen. */
const SAMPLES = [
  { id: "gas", title: "Smell of gas near the stove", text: "There's a smell of gas near the stove since this morning. Not sure if the pilot light is out.", unit: "Demo property, unit 102",
    summary: "Resident reports a gas smell near the stove, starting this morning.", category: "plumbing", priority: "emergency", trade: "Plumber", safety: true,
    safetyNote: "A possible gas leak is a safety concern. Treat as urgent until a qualified person says otherwise.",
    missing: ["Whether the smell is strong or faint", "Whether the resident has left the unit"], ask: ["Is the smell strong right now?", "Can you open windows and leave the unit until help arrives?"] },
  { id: "faucet", title: "Kitchen faucet dripping constantly", text: "The kitchen faucet drips all day and night. It started last week.", unit: "Demo property, unit 101",
    summary: "Kitchen faucet has dripped continuously for about a week.", category: "plumbing", priority: "normal", trade: "Plumber", safety: false, safetyNote: "",
    missing: ["Hot side, cold side or both", "Any water under the sink"], ask: ["Does it drip from the spout or from the handle?", "Is there any water under the sink cabinet?"] },
  { id: "heat", title: "No heat in bedroom", text: "The bedroom radiator is cold but the living room is fine.", unit: "Demo property, unit 201",
    summary: "Bedroom radiator is cold while the rest of the unit heats normally.", category: "hvac", priority: "high", trade: "HVAC technician", safety: false, safetyNote: "",
    missing: ["Outside temperature and how long it has been cold", "Whether the radiator valve is open"], ask: ["Is the valve on the radiator fully open?", "Is anyone in the unit vulnerable to cold (infant, elderly)?"] },
] as const;

type Live = { summary: string; category: string; suggested_priority: string; recommended_trade: string; safety_concern: boolean; safety_notes: string; missing_information: string[]; follow_up_questions: string[]; confidence: string };
type Status = { available: boolean; code: string; reason: string; max_chars: number } | "loading" | "error";

/** "Try it with your own issue": works only when this server has the public AI demo switched on AND an API key configured. Otherwise it says why it is unavailable. Nothing typed is stored. */
function TryIt() {
  const [st, setSt] = useState<Status>("loading");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [out, setOut] = useState<{ r: Live; source: string; model: string; note: string } | null>(null);
  const lock = useRef(false);
  useEffect(() => { let on = true; fetch("/api/public/ai-demo").then((r) => r.ok ? r.json() : Promise.reject()).then((j) => on && setSt(j)).catch(() => on && setSt("error")); return () => { on = false; }; }, []);
  const ready = typeof st === "object" && st.available;
  const max = typeof st === "object" ? st.max_chars : 600;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); if (lock.current) return;
    const t = text.trim(); if (t.length < 10) { setErr("Describe the issue in at least 10 characters."); return; }
    lock.current = true; setBusy(true); setErr(""); setOut(null);
    try {
      const r = await fetch("/api/public/ai-demo", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ text: t }) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) { const d = j.detail; setErr(typeof d === "string" ? d : d?.message || (r.status === 422 ? "Please describe the issue in 10 to 600 characters." : "Something went wrong. Please try again.")); }
      else setOut({ r: j.result, source: j.source, model: j.model, note: j.note });
    } catch { setErr("Could not reach the server. Check your connection and try again."); }
    finally { lock.current = false; setBusy(false); }
  };
  return (<div className="ad-try">
    <div className="ad-label">Try it with your own sample issue</div>
    {st === "loading" && <p className="ad-unavail" role="status">Checking whether the live AI demo is available…</p>}
    {st === "error" && <p className="ad-unavail" role="alert">Could not check the live AI demo. It is unavailable right now; the samples above are illustrative.</p>}
    {typeof st === "object" && !st.available && <p className="ad-unavail" role="status"><strong>Live AI demo unavailable.</strong> {st.reason}</p>}
    <form onSubmit={submit} aria-busy={busy}>
      <label htmlFor="ad-text" className="sr-only">Describe a maintenance issue</label>
      <textarea id="ad-text" value={text} onChange={(e) => setText(e.target.value)} maxLength={max} rows={3} disabled={!ready || busy} placeholder="For example: the ceiling in the hallway is dripping after the neighbour's bath." />
      <div className="ad-try-row"><span className="ad-count">{text.length}/{max} · Do not enter personal information. Nothing you type is stored.</span>
        <button type="submit" className="btn gold" disabled={!ready || busy || text.trim().length < 10}>{busy ? "Classifying…" : "Classify with live AI"}</button></div>
    </form>
    {err && <p className="ad-err" role="alert">{err}</p>}
    {out && <div className="ad-live" role="status"><div className="ad-flag"><span className="ad-badge live">{out.source === "stub" ? "Test stub, not real AI" : "Live AI result"}</span>Suggestion only. {out.note}</div>
      <dl className="ad-out"><div><dt>Summary</dt><dd>{out.r.summary}</dd></div><div><dt>Category</dt><dd>{out.r.category.replace("_", " ")}</dd></div>
        <div><dt>Suggested priority</dt><dd><span className={`ad-pri ${out.r.suggested_priority}`}>{out.r.suggested_priority}</span></dd></div><div><dt>Recommended trade</dt><dd>{out.r.recommended_trade.replace("_", " ")}</dd></div>
        {out.r.safety_concern && <div className="warn"><dt>Safety flag</dt><dd>{out.r.safety_notes || "The AI flagged a possible safety concern."}</dd></div>}
        {out.r.missing_information.length > 0 && <div><dt>Missing information</dt><dd><ul>{out.r.missing_information.map((m) => <li key={m}>{m}</li>)}</ul></dd></div>}
        {out.r.follow_up_questions.length > 0 && <div><dt>Questions to ask</dt><dd><ul>{out.r.follow_up_questions.map((m) => <li key={m}>{m}</li>)}</ul></dd></div>}</dl></div>}
  </div>);
}

/** Interactive example with clearly labelled demo data: pick a sample request, see the structure of an AI suggestion, then record the human decision. */
export function AIDemo() {
  const [n, setN] = useState(0);
  const [decision, setDecision] = useState<"" | "approved" | "changed">("");
  const s = SAMPLES[n];
  const pick = (k: number) => { setN(k); setDecision(""); };
  return (<div className="aidemo" aria-label="Interactive example of an AI suggestion, using demo data">
    <div className="ad-flag"><span className="ad-badge">Demo data</span>Illustrative sample written by Propvera to show the structure of an AI suggestion. It is not a live AI result.</div>
    <div className="ad-grid">
      <div className="ad-col">
        <div className="ad-label">1 · A request is logged</div>
        <div className="ad-pick" role="radiogroup" aria-label="Choose a sample request">
          {SAMPLES.map((x, k) => <button key={x.id} role="radio" aria-checked={k === n} className={k === n ? "on" : ""} onClick={() => pick(k)}>{x.title}</button>)}
        </div>
        <blockquote className="ad-req"><strong>{s.title}</strong><p>{s.text}</p><span>{s.unit}</span></blockquote>
        <p className="ad-priv"><Icon name="shield" size={14} />Only the request text and the property and unit label are sent to the AI. Tenant names, phone numbers and emails are not.</p>
      </div>
      <div className="ad-col" key={s.id}>
        <div className="ad-label">2 · AI suggests <em>(suggestion only)</em></div>
        <dl className="ad-out">
          <div><dt>Summary</dt><dd>{s.summary}</dd></div>
          <div><dt>Category</dt><dd>{s.category.replace("_", " ")}</dd></div>
          <div><dt>Suggested priority</dt><dd><span className={`ad-pri ${s.priority}`}>{s.priority}</span></dd></div>
          <div><dt>Recommended trade</dt><dd>{s.trade}</dd></div>
          {s.safety && <div className="warn"><dt>Safety flag</dt><dd>{s.safetyNote}</dd></div>}
          <div><dt>Missing information</dt><dd><ul>{s.missing.map((m) => <li key={m}>{m}</li>)}</ul></dd></div>
          <div><dt>Questions to ask</dt><dd><ul>{s.ask.map((m) => <li key={m}>{m}</li>)}</ul></dd></div>
        </dl>
        <div className="ad-label">3 · A person decides</div>
        <div className="ad-act">
          <button className="btn gold" disabled={!!decision} onClick={() => setDecision("approved")}>Approve as suggested</button>
          <button className="btn outline-dark" disabled={!!decision} onClick={() => setDecision("changed")}>Change category or priority</button>
          {decision && <button className="btn ghost" onClick={() => setDecision("")}>Reset</button>}
        </div>
        <p className="ad-result" role="status" aria-live="polite">
          {decision === "approved" ? "Approved by a person. Only now does the request move on: it can become a work order." : decision === "changed" ? (s.safety ? "A person overrides the suggestion. Because the AI flagged this as a safety concern, Propvera requires a written reason before it can be set lower than emergency." : "A person overrides the suggestion and sets their own category and priority. The change is recorded on the request.") : "Nothing changes on a request until a person approves it."}
        </p>
      </div>
    </div>
    <TryIt />
  </div>);
}
