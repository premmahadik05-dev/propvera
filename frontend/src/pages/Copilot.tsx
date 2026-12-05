import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { get, post, type R } from "../api";
import { Alert, Empty, PageHead, Skeleton, useLoad } from "../components/ui";

type Ans = R & { question: string };

export default function Copilot() {
  const sug = useLoad(() => get<R>("/api/copilot/suggestions"), []);
  const [q, setQ] = useState(""); const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [out, setOut] = useState<Ans | null>(null);
  const lock = useRef(false);
  const ask = async (question: string) => {
    if (lock.current || question.trim().length < 3) return; lock.current = true; setBusy(true); setErr("");
    try { setOut({ ...(await post<R>("/api/copilot/ask", { question })), question }); } catch (e) { setErr(e instanceof Error ? e.message : "Something went wrong"); } finally { lock.current = false; setBusy(false); }
  };
  return (<>
    <PageHead title="Copilot" sub="Ask about your own operations. Answers come from your real records, never from a guess." />
    <div className="card"><form className="card-body stack" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
      <label className="label" htmlFor="cp-q">Your question</label>
      <div className="row" style={{ flexWrap: "nowrap" }}><input id="cp-q" className="grow" value={q} maxLength={500} onChange={(e) => setQ(e.target.value)} placeholder="For example: Which work orders are overdue?" />
        <button className="btn primary" disabled={busy || q.trim().length < 3}>{busy ? "Looking…" : "Ask"}</button></div>
      <div className="row" aria-label="Suggested questions">{(sug.data?.suggestions || []).map((s: string) => <button type="button" key={s} className="chip-btn" onClick={() => { setQ(s); ask(s); }} disabled={busy}>{s}</button>)}</div>
      <p className="small muted" style={{ margin: 0 }}>The Copilot picks one of a fixed set of question types, then reads your organization's records. It cannot change anything, and it never shows tenant contact details.</p>
    </form></div>
    {err && <div style={{ marginTop: "1rem" }}><Alert kind="error">{err}</Alert></div>}
    {busy && !out && <div className="card" style={{ marginTop: "1rem" }}><Skeleton rows={3} /></div>}
    {out && <div className="card" style={{ marginTop: "1rem" }} aria-live="polite"><div className="card-head"><h2>{out.intent_label || "No match"}</h2><span className="small muted">Matched by {out.routed_by}</span></div><div className="card-body stack">
      <p style={{ margin: 0, fontSize: "1.05rem" }}><strong>{out.answer}</strong></p>
      {out.rows.length > 0 && <div className="table-wrap"><table><thead><tr>{out.columns.map((c: string) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{out.rows.map((r: R, i: number) => <tr key={i}>{out.columns.map((c: string, j: number) => <td key={c}>{j === 0 && r.link ? <Link to={r.link}>{String(r[c])}</Link> : String(r[c])}</td>)}</tr>)}</tbody></table></div>}
      {!out.rows.length && out.intent && <Empty title="Nothing to list" icon="inbox" />}
      {out.data_used.length > 0 && <div><div className="label">Data used</div><ul className="intel-list">{out.data_used.map((d: string) => <li key={d}>{d}</li>)}</ul></div>}
      <div><div className="label">Limits</div><ul className="intel-list">{out.limitations.map((d: string) => <li key={d}>{d}</li>)}</ul></div>
      {out.suggestions && <div className="row">{out.suggestions.map((s: string) => <button type="button" key={s} className="chip-btn" onClick={() => { setQ(s); ask(s); }}>{s}</button>)}</div>}
    </div></div>}
  </>);
}
