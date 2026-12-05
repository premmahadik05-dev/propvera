import { useState } from "react";
import { Link } from "react-router-dom";
import { ago, fmtDate, get, label, post, qs, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Empty, ErrorState, Field, FormError, Modal, PageHead, Skeleton, useForm, useLoad, useToast } from "../components/ui";

const TYPES: [string, string][] = [["", "All patterns"], ["repeat_in_unit", "Repeated in one unit"], ["reopened_work", "Reopened work"], ["building_pattern", "Building-level"], ["category_trend", "Category trends"], ["vendor_recurring", "Vendor-related"], ["equipment_mentioned", "Equipment mentioned in text"]];
const STR: Record<string, string> = { strong: "red", moderate: "amber", weak: "plain" };

export function PatternCard({ p, onReview }: { p: R; onReview?: (p: R) => void }) {
  const [open, setOpen] = useState(false);
  return (<div className="card"><div className="card-body stack tight">
    <div className="row between"><div><span className={`badge ${STR[p.strength]}`}>{p.strength}</span> <strong>{p.title}</strong></div><span className="small muted">{p.count} request{p.count === 1 ? "" : "s"}</span></div>
    <div className="small"><strong>Why this was flagged:</strong> {p.why}</div>
    {p.shared_words?.length > 0 && <div className="small muted">Words several requests share: {p.shared_words.join(", ")}</div>}
    {p.review && <div className="small muted">{label(p.review.status)} {ago(p.review.reviewed_at)}{p.review.note ? `: ${p.review.note}` : ""}{p.review.grew_since && <strong> · New activity since this review</strong>}</div>}
    <div className="row"><button className="btn sm ghost" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide" : "Show"} supporting requests</button>{onReview && <button className="btn sm" onClick={() => onReview(p)}>Review</button>}</div>
    {open && <div className="table-wrap"><table className="stack-table"><thead><tr><th>Request</th><th>Where</th><th>Reported</th><th>Status</th><th>Vendor</th></tr></thead><tbody>{p.records.map((r: R) => <tr key={r.id}>
      <td data-label="Request"><Link to={r.link}>#{r.id} {r.title}</Link><div className="xs muted">{label(r.category)}</div></td><td data-label="Where">{r.property_name}, {r.unit_number}</td><td data-label="Reported">{fmtDate(r.created_at)}{r.resolved_at && <div className="xs muted">Resolved {fmtDate(r.resolved_at)}</div>}</td><td data-label="Status">{label(r.status)}</td><td data-label="Vendor">{r.vendor_name || "-"}</td></tr>)}</tbody></table></div>}
    <p className="xs muted" style={{ margin: 0 }}>{p.caveat}</p></div></div>);
}

export default function Recurring() {
  const { can } = useAuth(); const toast = useToast();
  const [type, setType] = useState(""); const [strength, setStrength] = useState(""); const [days, setDays] = useState("180"); const [propertyId, setPropertyId] = useState(""); const [incl, setIncl] = useState(false);
  const [target, setTarget] = useState<R | null>(null);
  const f = useForm({ status: "reviewed", note: "" });
  const props = useLoad(() => get<R>("/api/properties?page_size=100"), []);
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/recurring${qs({ type, strength, days, property_id: propertyId, include_reviewed: incl ? "true" : "" })}`), [type, strength, days, propertyId, incl]);
  return (<>
    <PageHead title="Recurring issues" sub="Patterns in your own requests and work orders, with the records behind each one. A pattern shows that something repeats, not why." />
    <div className="filters">
      <Field label="Pattern"><select value={type} onChange={(e) => setType(e.target.value)}>{TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      <Field label="Strength"><select value={strength} onChange={(e) => setStrength(e.target.value)}><option value="">All</option><option value="strong">Strong</option><option value="moderate">Moderate</option><option value="weak">Weak</option></select></Field>
      <Field label="Look back"><select value={days} onChange={(e) => setDays(e.target.value)}>{["90", "180", "365", "730"].map((d) => <option key={d} value={d}>{d} days</option>)}</select></Field>
      <Field label="Property"><select value={propertyId} onChange={(e) => setPropertyId(e.target.value)}><option value="">All properties</option>{(props.data?.items || []).map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
      <label className="check"><input type="checkbox" checked={incl} onChange={(e) => setIncl(e.target.checked)} />Show reviewed</label></div>
    {error ? <div className="card"><ErrorState error={error} retry={reload} /></div> : loading && !data ? <div className="card"><Skeleton rows={5} /></div> : data && <div className="stack">
      <Alert kind="info"><div>{data.method} {data.not_available.join(" ")}</div></Alert>
      {!data.patterns.length ? <div className="card"><Empty title="No recurring patterns found" icon="checkCircle">Nothing in this period repeats enough to flag. This is a result, not an error.</Empty></div>
        : data.patterns.map((p: R) => <PatternCard key={p.key} p={p} onReview={can("workorder.manage") ? (x) => { f.setV({ status: "reviewed", note: "" }); setTarget(x); } : undefined} />)}</div>}
    {target && <Modal title="Review this pattern" narrow onClose={() => setTarget(null)} footer={<><button className="btn" onClick={() => setTarget(null)}>Back</button><button className="btn primary" form="rev" disabled={f.busy}>Save review</button></>}>
      <form id="rev" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post("/api/recurring/review", { pattern_key: target.key, status: f.v.status, note: f.v.note }); toast("ok", "Review saved"); setTarget(null); reload(true); }); }}>
        <p className="small">{target.title}</p>
        <Field label="Decision"><select value={f.v.status} onChange={f.set("status")}><option value="reviewed">Reviewed, keep watching</option><option value="action_planned">Action planned</option><option value="dismissed">Dismiss (explained or coincidence)</option></select></Field>
        <Field label={f.v.status === "reviewed" ? "Note (optional)" : "Note (required)"}><textarea style={{ minHeight: 60 }} value={f.v.note} onChange={f.set("note")} /></Field>
        <p className="xs muted">A reviewed pattern is hidden until new matching requests arrive. The review is recorded in the audit log.</p><FormError message={f.error} /></form></Modal>}
  </>);
}

/** Small card for a request page: patterns this request is part of. Renders nothing when there are none. */
export function RequestRecurring({ requestId }: { requestId: number }) {
  const { data } = useLoad(() => get<R>(`/api/requests/${requestId}/recurring`), [requestId]);
  if (!data?.patterns?.length) return null;
  return (<div className="card"><div className="card-head"><h2>Part of a recurring pattern</h2></div><div className="card-body stack tight">
    {data.patterns.slice(0, 3).map((p: R) => <div key={p.key} className="small"><span className={`badge ${STR[p.strength]}`}>{p.strength}</span> {p.why}</div>)}
    <Link className="small" to="/recurring">See all recurring issues</Link></div></div>);
}
