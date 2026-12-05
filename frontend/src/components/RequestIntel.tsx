import { Link } from "react-router-dom";
import { get, type R } from "../api";
import { ErrorState, Icon, Skeleton, useLoad } from "./ui";

const TONE: Record<string, string> = { emergency: "red", high: "amber", normal: "grey" };

/** Deterministic triage and duplicate detection. No AI involved, so it works with AI switched off. */
export function RequestIntel({ requestId }: { requestId: number }) {
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/requests/${requestId}/intelligence`), [requestId]);
  if (error) return <div className="card"><ErrorState error={error} retry={reload} /></div>;
  if (loading && !data) return <div className="card"><Skeleton rows={3} /></div>;
  if (!data) return null;
  const t = data.triage, dups: R[] = data.duplicates;
  return (<div className="card" data-testid="request-intel"><div className="card-head"><h2>Triage assistant</h2><span className="badge grey plain" title="Keyword rules, no AI">Rule-based, no AI</span></div>
    <div className="card-body stack">
      {t.signals.length ? <ul className="intel-signals">{t.signals.map((s: R) => <li key={s.id}><span className={`badge ${TONE[s.priority] || "grey"}`}>{s.priority}</span> <strong>{s.label}</strong>
        <div className="small muted">{s.explanation}</div></li>)}</ul> : <p className="muted" style={{ margin: 0 }}>No rule matched, so there is no rule-based priority. Read the request and decide.</p>}
      <dl className="kv" style={{ gridTemplateColumns: "130px 1fr" }}>
        <dt>Suggested priority</dt><dd>{t.suggested_priority ? <strong>{t.suggested_priority}</strong> : "None suggested"}{t.safety_concern && <span className="badge red" style={{ marginLeft: ".5rem" }}>Possible safety concern</span>}</dd>
        <dt>Next action</dt><dd>{t.next_action}</dd>
        {(t.areas.length > 0 || t.components.length > 0) && <><dt>Mentioned in text</dt><dd>{[...t.areas, ...t.components].join(", ")}</dd></>}
      </dl>
      {t.missing_information.length > 0 && <div><div className="label">Missing information to ask for</div><ul className="intel-list">{t.missing_information.map((m: string) => <li key={m}>{m}</li>)}</ul></div>}
      {dups.length > 0 && <div className="alert warn" role="status"><Icon name="alert" /><div><strong>Possible duplicate{dups.length > 1 ? "s" : ""}</strong>
        <ul className="intel-list">{dups.map((d) => <li key={d.id}><Link to={d.link}>#{d.id} {d.title}</Link> <span className="small muted">{d.reason}</span></li>)}</ul></div></div>}
      <p className="small muted" style={{ margin: 0 }}>{t.note} {data.duplicate_note}</p></div></div>);
}
