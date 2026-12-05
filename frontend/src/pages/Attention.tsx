import { useState } from "react";
import { Link } from "react-router-dom";
import { ago, fmtDateTime, get, post, qs, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Empty, ErrorState, PageHead, Pager, Skeleton, useLoad, useToast, Field } from "../components/ui";

const SEV: Record<string, string> = { critical: "red", warning: "amber", notice: "plain" };
const KINDS: [string, string][] = [["", "All kinds"], ["overdue", "Overdue"], ["due_soon", "Due soon"], ["stalled", "Stalled"], ["unreviewed", "Not reviewed"], ["unassigned", "No vendor assigned"], ["vendor_not_started", "Vendor has not started"], ["awaiting_verification", "Waiting for verification"]];

/** The measurements behind an alert, in plain words. */
export function why(a: R): string {
  const e = a.evidence || {};
  switch (a.kind) {
    case "overdue": return `${e.hours_over} hours past the due date (${fmtDateTime(e.due_date)}). Priority: ${e.priority || "unset"}.`;
    case "due_soon": return `${e.window_used_percent}% of the time window is used (warning starts at ${e.warn_percent}%). ${e.hours_left} hours left.`;
    case "stalled": return `Nothing recorded for ${e.hours_idle} hours. Allowed for this priority: ${e.allowed_hours} hours.`;
    case "unreviewed": return `Waiting ${e.hours_waiting} hours for review. Allowed: ${e.allowed_hours} hours.`;
    case "unassigned": return `Approved ${e.hours_since_approval} hours ago and no work order exists. Allowed: ${e.allowed_hours} hours.`;
    case "vendor_not_started": return e.visit_time_passed ? `The scheduled visit time has passed and work has not started.` : `Assigned ${e.hours_since_assignment} hours ago and not started. Allowed: ${e.allowed_hours} hours.`;
    default: return `Completed ${e.hours_waiting} hours ago and not verified. Allowed: ${e.allowed_hours} hours.`;
  }
}

export default function Attention() {
  const { can } = useAuth(); const toast = useToast();
  const [tab, setTab] = useState<"now" | "history">("now");
  const [kind, setKind] = useState(""); const [severity, setSeverity] = useState(""); const [propertyId, setPropertyId] = useState("");
  const [page, setPage] = useState(1);
  const props = useLoad(() => get<R>("/api/properties?page_size=100"), []);
  const now = useLoad(() => get<R>(`/api/sla/attention${qs({ kind, severity, property_id: propertyId })}`), [kind, severity, propertyId]);
  const hist = useLoad(() => get<R>(`/api/sla/alerts${qs({ kind, severity, property_id: propertyId, page, page_size: 15 })}`), [kind, severity, propertyId, page, tab]);
  async function ack(a: R) { try { await post(`/api/sla/alerts/${a.id}/acknowledge`, { note: "" }); toast("ok", "Acknowledged"); now.reload(true); hist.reload(true); } catch (e) { toast("error", (e as Error).message); } }
  const d = now.data;
  const c = d?.compliance;
  return (<>
    <PageHead title="Operational attention" sub="Delays found by rules over your real timestamps and your own SLA policy. Each item shows the measurement behind it. Nothing here is a prediction." />
    {now.error ? <div className="card"><ErrorState error={now.error} retry={now.reload} /></div> : !d ? <div className="card"><Skeleton rows={6} /></div> : <>
      <div className="grid cols-4" style={{ marginBottom: "1rem" }}>
        {(["critical", "warning", "notice"] as const).map((s) => <div key={s} className="card"><div className="card-body"><div className="small muted">{s[0].toUpperCase() + s.slice(1)}</div><div className="bigstat">{d.counts.by_severity[s]}</div></div></div>)}
        <div className="card"><div className="card-body"><div className="small muted">On-time completion, last {d.compliance_days} days</div>
          <div className="bigstat">{c.rate_percent != null ? `${c.rate_percent}%` : "Not enough data"}</div><div className="xs muted">{c.measured} measured: {c.met} on time, {c.missed} late{c.no_due_date ? `, ${c.no_due_date} without a due date` : ""}. {c.note || ""}</div></div></div></div>
      <div className="tabs" role="tablist"><button role="tab" aria-selected={tab === "now"} className="tab" onClick={() => setTab("now")}>Needs attention ({d.counts.total})</button><button role="tab" aria-selected={tab === "history"} className="tab" onClick={() => setTab("history")}>Alert history</button></div>
      <div className="filters">
        <Field label="Kind"><select value={kind} onChange={(e) => { setKind(e.target.value); setPage(1); }}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Severity"><select value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1); }}><option value="">All</option><option value="critical">Critical</option><option value="warning">Warning</option><option value="notice">Notice</option></select></Field>
        <Field label="Property"><select value={propertyId} onChange={(e) => { setPropertyId(e.target.value); setPage(1); }}><option value="">All properties</option>{(props.data?.items || []).map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field></div>
      {tab === "now" ? <div className="grid side"><div className="stack">
        <p className="small muted">{d.sort}</p>
        {!d.items.length ? <div className="card"><Empty title="Nothing needs attention" icon="checkCircle">No request is past, or close to, its allowed time under your SLA policy.</Empty></div>
          : d.items.map((a: R) => <div key={a.id} className="card"><div className="card-body stack tight">
            <div className="row between"><div><span className={`badge ${SEV[a.severity]}`}>{a.severity}</span> <strong>{a.kind_label}</strong> · <Link to={a.link}>#{a.request_id} {a.request_title}</Link></div><span className="small muted">{ago(a.first_seen_at)}</span></div>
            <div className="small muted">{a.property_name}, unit {a.unit_number}{a.vendor_name ? ` · ${a.vendor_name}` : ""} · priority {a.priority || "unset"}</div>
            <div className="small"><strong>Why:</strong> {why(a)}</div>
            <div className="small"><strong>Suggested next step:</strong> {a.recommendation} <span className="muted">Escalate to: {a.evidence.escalate_to}.</span></div>
            <div className="row">{a.acknowledged_at ? <span className="small muted">Acknowledged {ago(a.acknowledged_at)}</span> : can("workorder.manage") && <button className="btn sm" onClick={() => ack(a)}>Acknowledge</button>}<Link className="btn sm ghost" to={a.link}>Open request</Link></div></div></div>)}
        {d.truncated && <Alert kind="info">Showing the 100 most urgent. Use the filters to narrow the list.</Alert>}</div>
        <div className="stack">
          <div className="card"><div className="card-head"><h2>Vendors with delays</h2></div><div className="card-body stack tight">{!d.delayed_vendors.length ? <span className="small muted">No vendor has an open delay.</span> : d.delayed_vendors.map((v: R) => <div key={v.vendor_id}>
            <Link to={`/vendors/${v.vendor_id}`}><strong>{v.vendor_name}</strong></Link> <span className="small muted">{v.open_alerts} open: {v.kinds.join(", ")}</span>
            <div className="xs muted">{v.late_share_percent != null ? `${v.late_90d} of ${v.completed_with_due_date_90d} jobs finished after their due date in 90 days.` : v.history_note}</div></div>)}</div></div>
          <div className="card"><div className="card-head"><h2>By property</h2></div><div className="card-body stack tight">{!d.by_property.length ? <span className="small muted">None</span> : d.by_property.map((p: R) => <div key={p.property_id} className="row between"><Link to={`/properties/${p.property_id}`}>{p.property_name}</Link><span className="small">{p.critical} critical · {p.warning} warning · {p.notice} notice</span></div>)}</div></div>
          <div className="small faint">Checked {ago(d.scanned_at)}. Rules and allowed times are set under Settings, Service levels.</div></div></div>
        : <div className="card">{hist.error ? <ErrorState error={hist.error} retry={hist.reload} /> : !hist.data ? <Skeleton /> : !hist.data.items.length ? <Empty title="No alerts recorded" /> : <>
          <div className="table-wrap"><table className="stack-table"><thead><tr><th>Alert</th><th>Request</th><th>First seen</th><th>State</th></tr></thead><tbody>{hist.data.items.map((a: R) => <tr key={a.id}>
            <td data-label="Alert"><span className={`badge ${SEV[a.severity]}`}>{a.severity}</span> {a.kind_label}{a.peak_severity !== a.severity && <div className="xs muted">peak: {a.peak_severity}</div>}</td>
            <td data-label="Request"><Link to={a.link}>#{a.request_id} {a.request_title}</Link><div className="small muted">{a.property_name}</div></td>
            <td data-label="First seen">{fmtDateTime(a.first_seen_at)}</td>
            <td data-label="State">{a.resolved_at ? `Cleared ${fmtDateTime(a.resolved_at)}` : "Open"}{a.acknowledged_at && <div className="xs muted">Acknowledged{a.ack_note ? `: ${a.ack_note}` : ""}</div>}</td></tr>)}</tbody></table></div>
          <Pager page={page} pageSize={15} total={hist.data.total} onPage={setPage} /></>}</div>}</>}
  </>);
}
