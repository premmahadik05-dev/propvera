import { useState } from "react";
import { Link } from "react-router-dom";
import { dollars, fmtDate, get, label, qs, type R } from "../api";
import { useAuth } from "../auth";
import { Empty, ErrorState, Field, PageHead, Skeleton, useLoad } from "../components/ui";

/** P3: what happened before in similar resolved requests, and the recorded cost history. Rule-based, from the organization's own records. */
export function RequestMemory({ requestId }: { requestId: number }) {
  const { data } = useLoad(() => get<R>(`/api/requests/${requestId}/memory`), [requestId]);
  if (!data) return null;
  return (<div className="card"><div className="card-head"><h2>Similar past cases</h2></div><div className="card-body stack tight">
    {data.similar.length === 0 ? <p className="small muted" style={{ margin: 0 }}>{data.note}</p> : data.similar.map((s: R) => (
      <div key={s.id} className="small stack tight"><div><Link to={s.link}>#{s.id} {s.title}</Link> <span className="muted">· {s.property}, {s.unit} · {label(s.status)} · {fmtDate(s.created_at)}</span></div>
        <div className="muted">Why shown: {s.why_similar}</div>
        {s.resolution_notes && <div><strong>Resolution notes:</strong> {s.resolution_notes}</div>}
        {s.work_orders.map((w: R) => <div key={w.id} className="muted">Work order #{w.id}{w.vendor ? ` by ${w.vendor}` : ""}{w.verified ? ", verified" : ""}{w.actual_cost_cents != null ? `, cost ${dollars(w.actual_cost_cents)}` : ""}{w.completion_notes ? `: ${w.completion_notes}` : ""}</div>)}</div>))}
    <p className="xs muted" style={{ margin: 0 }}>{data.method}</p></div></div>);
}

export function RequestCost({ requestId }: { requestId: number }) {
  const { can } = useAuth();
  const allowed = can("workorder.manage");
  const { data } = useLoad(() => allowed ? get<R>(`/api/requests/${requestId}/cost-reference`) : Promise.resolve(null as unknown as R), [requestId, allowed]);
  if (!data) return null;
  const Row = ({ t, s }: { t: string; s: R }) => <div className="small">{t}: {s.shown ? <strong>{dollars(s.min_cents)} to {dollars(s.max_cents)} (median {dollars(s.median_cents)}) from {s.count} recorded jobs</strong> : <span className="muted">{s.note}</span>}</div>;
  return (<div className="card"><div className="card-head"><h2>Cost history (recorded jobs)</h2></div><div className="card-body stack tight">
    {!data.available ? <p className="small muted" style={{ margin: 0 }}>{data.reason}</p> : <><Row t={`All properties, ${label(data.category)}`} s={data.all_properties} /><Row t="This property" s={data.this_property} />
      {data.limits.map((l: string) => <p key={l} className="xs muted" style={{ margin: 0 }}>{l}</p>)}</>}
    <p className="xs muted" style={{ margin: 0 }}>This is a reference to past costs you recorded, not a quote or an estimate.</p></div></div>);
}

export default function Risks() {
  const [propertyId, setPropertyId] = useState("");
  const props = useLoad(() => get<R>("/api/properties?page_size=100"), []);
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/risks${qs({ property_id: propertyId })}`), [propertyId]);
  return (<>
    <PageHead title="Potential risks" sub="Fixed rules over recent requests and open alerts. A potential risk is worth a person's attention. It is not a prediction." />
    <div className="filters"><Field label="Property"><select value={propertyId} onChange={(e) => setPropertyId(e.target.value)}><option value="">All properties</option>{props.data?.items?.map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field></div>
    {error ? <ErrorState error={error} retry={reload} /> : loading || !data ? <Skeleton /> : data.risks.length === 0 ? <Empty title="No potential risks found">No rule matched the last {data.window_days} days of records. That does not mean there is no risk. {data.not_covered.join(" ")}</Empty> : (
      <div className="stack">{data.risks.map((r: R) => (<div key={r.key} className="card"><div className="card-body stack tight">
        <div><span className={`badge ${r.level === "high" ? "red" : "amber"}`}>Potential risk · {r.level === "high" ? "act now" : "watch"}</span> <strong>{r.title}</strong></div>
        <div className="small">{r.why}</div><div className="small"><strong>Suggested action:</strong> {r.action}</div>
        <div className="small muted">{r.records.map((x: R) => <span key={x.id}><Link to={x.link}>#{x.id} {x.title}</Link> ({x.property}, {x.unit}) </span>)}</div></div></div>))}
        <p className="xs muted">{data.method} {data.not_covered.join(" ")}</p></div>)}
  </>);
}
