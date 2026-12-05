import { useState } from "react";
import { post, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Icon } from "./ui";

export default function HistorySummary({ path }: { path: string }) {
  const { can } = useAuth();
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<R | null>(null);
  const [err, setErr] = useState("");
  if (!can("request.review")) return null;
  return (<div className="stack tight">
    <div className="row"><button className="btn sm" disabled={busy} onClick={async () => { setBusy(true); setErr(""); try { setRes(await post<R>(path)); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); } }}><Icon name="sparkle" size={14} />{busy ? "Summarising..." : "Summarise maintenance history"}</button>
      <span className="small muted">Uses AI when configured, otherwise a plain count.</span></div>
    {err && <Alert kind="error">{err}</Alert>}
    {res && <div className="ai-panel"><div className="ai-body stack tight"><div className="small"><span className="badge">{res.source === "computed" ? "Computed from records (not AI)" : res.source === "stub" ? "TEST STUB, not real AI" : "AI summary"}</span></div>
      <p>{res.summary}</p>{res.recurring_issues?.length > 0 && <div><strong className="small">Recurring:</strong> {res.recurring_issues.join("; ")}</div>}
      {res.notable_events?.length > 0 && <div><strong className="small">Notable:</strong> {res.notable_events.join("; ")}</div>}{res.note && <div className="small faint">{res.note}</div>}</div></div>}
  </div>);
}
