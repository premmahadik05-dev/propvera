import { useState } from "react";
import { Link } from "react-router-dom";
import { dollars, get, label, qs, type R } from "../api";
import { useAuth } from "../auth";
import { BarList } from "../components/charts";
import { Empty, ErrorState, PageHead, Skeleton, useLoad, Field } from "../components/ui";

const hrs = (s?: R) => !s || s.median == null ? <span className="muted" title={`${s?.n ?? 0} records`}>n={s?.n ?? 0}</span> : <>{s.median} h <span className="xs muted">median, n={s.n}</span></>;
const bucketLabel = (b: string) => b.length === 7 ? new Date(b + "-01T00:00:00").toLocaleDateString(undefined, { month: "short", year: "2-digit" }) : new Date(b + "T00:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });

function Volume({ rows }: { rows: R[] }) {
  const max = Math.max(1, ...rows.flatMap((r) => [r.created, r.resolved]));
  return (<div><div className="pairs" role="img" aria-label={`Requests created and resolved per period. ${rows.map((r) => `${bucketLabel(r.bucket)}: ${r.created} created, ${r.resolved} resolved`).join("; ")}`}>
    {rows.map((r) => <div key={r.bucket} className="pair" title={`${bucketLabel(r.bucket)}: ${r.created} created, ${r.resolved} resolved`}><i className="c" style={{ height: `${Math.max(2, (r.created / max) * 100)}%` }} /><i className="r" style={{ height: `${Math.max(2, (r.resolved / max) * 100)}%` }} /></div>)}</div>
    <div className="spark-axis"><span>{bucketLabel(rows[0].bucket)}</span><span><span className="sw" style={{ background: "#172A43" }} /> created <span className="sw" style={{ background: "#C6A66A" }} /> resolved · peak {max}</span><span>{bucketLabel(rows[rows.length - 1].bucket)}</span></div>
    <details><summary className="small">Show as a table</summary><div className="table-wrap"><table><thead><tr><th>Period starting</th><th>Created</th><th>Resolved</th></tr></thead><tbody>{rows.map((r) => <tr key={r.bucket}><td>{bucketLabel(r.bucket)}</td><td>{r.created}</td><td>{r.resolved}</td></tr>)}</tbody></table></div></details></div>);
}

export default function Analytics() {
  const { can } = useAuth();
  const [days, setDays] = useState("90"); const [propertyId, setPropertyId] = useState(""); const [category, setCategory] = useState(""); const [priority, setPriority] = useState(""); const [vendorId, setVendorId] = useState("");
  const meta = useLoad(() => get<R>("/api/meta"), []);
  const props = useLoad(() => get<R>("/api/properties?page_size=100"), []);
  const vendors = useLoad(() => get<R>("/api/vendors?page_size=100"), []);
  const { data: d, error, loading, reload } = useLoad(() => get<R>(`/api/analytics${qs({ days, property_id: propertyId, category, priority, vendor_id: vendorId })}`), [days, propertyId, category, priority, vendorId]);
  const sla = d?.sla_compliance;
  return (<>
    <PageHead title="Operational analytics" sub="Counts and times calculated from your own requests and work orders. Where there is too little data, the page says so instead of showing a number."
      actions={can("reports.export") && d ? <a className="btn" href={`/api/analytics/export${qs({ section: "volume", days, property_id: propertyId })}`}>Export volume CSV</a> : undefined} />
    <div className="filters">
      <Field label="Period"><select value={days} onChange={(e) => setDays(e.target.value)}>{[["30", "Last 30 days"], ["90", "Last 90 days"], ["180", "Last 6 months"], ["365", "Last 12 months"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      <Field label="Property"><select value={propertyId} onChange={(e) => setPropertyId(e.target.value)}><option value="">All properties</option>{(props.data?.items || []).map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
      <Field label="Category"><select value={category} onChange={(e) => setCategory(e.target.value)}><option value="">All</option>{(meta.data?.categories || []).map((c: string) => <option key={c} value={c}>{label(c)}</option>)}</select></Field>
      <Field label="Priority"><select value={priority} onChange={(e) => setPriority(e.target.value)}><option value="">All</option>{["emergency", "high", "normal", "low"].map((c) => <option key={c} value={c}>{label(c)}</option>)}</select></Field>
      <Field label="Vendor"><select value={vendorId} onChange={(e) => setVendorId(e.target.value)}><option value="">All vendors</option>{(vendors.data?.items || []).map((v: R) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></Field></div>
    {error ? <div className="card"><ErrorState error={error} retry={reload} /></div> : loading && !d ? <div className="card"><Skeleton rows={8} /></div> : d && <div className="stack">
      <div className="grid cols-4">
        {[["Requests received", d.totals.created], ["Resolved", d.totals.resolved], ["Open now", d.totals.open_now], ["Overdue now", d.totals.overdue_now]].map(([l, v]) => <div key={l as string} className="card"><div className="card-body"><div className="small muted">{l}</div><div className="bigstat">{v}</div></div></div>)}</div>
      <div className="grid cols-2">
        <div className="card"><div className="card-head"><h2>Volume</h2></div><div className="card-body">{d.volume.length ? <Volume rows={d.volume} /> : <Empty title="No data in this period" icon="chart" />}</div></div>
        <div className="card"><div className="card-head"><h2>Open backlog by age</h2></div><div className="card-body"><BarList data={d.backlog_age} gold /><p className="xs muted">Snapshot of requests open today, not limited to the period.</p></div></div></div>
      <div className="grid cols-2">
        <div className="card"><div className="card-head"><h2>Resolution time</h2></div><div className="card-body stack tight"><div>Overall: {hrs(d.resolution.overall)}</div>
          <table><thead><tr><th>Category</th><th>Time to complete</th></tr></thead><tbody>{Object.entries(d.resolution.by_category).map(([k, s]) => <tr key={k}><td>{label(k)}</td><td>{hrs(s as R)}</td></tr>)}</tbody></table>
          <table><thead><tr><th>Priority</th><th>Time to complete</th></tr></thead><tbody>{Object.entries(d.resolution.by_priority).map(([k, s]) => <tr key={k}><td>{label(k)}</td><td>{hrs(s as R)}</td></tr>)}</tbody></table>
          <p className="xs muted">From reported to completed, for requests resolved in the period. Shown only with 3 or more records.</p></div></div>
        <div className="card"><div className="card-head"><h2>On-time completion</h2></div><div className="card-body stack tight"><div className="bigstat">{sla.rate_percent != null ? `${sla.rate_percent}%` : "Not enough data"}</div>
          <div className="small">{sla.met} on time · {sla.missed} late · {sla.no_due_date} without a due date</div>{sla.note && <p className="xs muted">{sla.note}</p>}
          <Link className="small" to="/attention">Open delays and SLA alerts</Link></div></div></div>
      <div className="card"><div className="card-head"><h2>Categories</h2></div><div className="table-wrap"><table className="stack-table"><thead><tr><th>Category</th><th>Requests</th><th>Share</th><th>Previous period</th></tr></thead><tbody>
        {d.categories.length ? d.categories.map((c: R) => <tr key={c.category}><td data-label="Category">{label(c.category)}</td><td data-label="Requests">{c.count}</td><td data-label="Share">{c.share_percent}%</td><td data-label="Previous period">{c.previous_period}</td></tr>) : <tr><td colSpan={4} className="muted">No requests in this period.</td></tr>}</tbody></table></div></div>
      <div className="card"><div className="card-head"><h2>Vendor workload</h2></div><div className="table-wrap"><table className="stack-table"><thead><tr><th>Vendor</th><th>Active now</th><th>Completed</th><th>Time to complete</th><th>Finished after due date</th><th>Recorded spend</th></tr></thead><tbody>
        {d.vendors.length ? d.vendors.map((v: R) => <tr key={v.vendor_id}><td data-label="Vendor"><Link to={`/vendors/${v.vendor_id}`}>{v.vendor_name}</Link></td><td data-label="Active now">{v.active_now}</td><td data-label="Completed">{v.completed_in_period}</td><td data-label="Time to complete">{hrs(v.hours_to_complete)}</td>
          <td data-label="Finished after due date">{v.late_share_percent != null ? `${v.late_share_percent}% of ${v.with_due}` : <span className="muted">n={v.with_due}</span>}</td><td data-label="Recorded spend">{v.costed ? `${dollars(v.actual_cost_cents)} (${v.costed} jobs)` : "-"}</td></tr>) : <tr><td colSpan={6} className="muted">No vendor work in this period.</td></tr>}</tbody></table></div></div>
      <div className="grid cols-2">
        <div className="card"><div className="card-head"><h2>Verification</h2></div><div className="card-body"><dl className="kv">
          <dt>Awaiting a person</dt><dd>{d.verification.awaiting}</dd><dt>Information requested</dt><dd>{d.verification.information_requested}</dd><dt>Verified in period</dt><dd>{d.verification.verified_in_period}</dd>
          <dt>Sent back</dt><dd>{d.verification.sent_back_in_period}</dd><dt>Reopened</dt><dd>{d.verification.reopened_in_period}</dd><dt>Completed to verified</dt><dd>{hrs(d.verification.hours_completed_to_verified)}</dd></dl>
          {can("workorder.verify") && <Link className="small" to="/verification">Open the verification queue</Link>}</div></div>
        <div className="card"><div className="card-head"><h2>Cost</h2></div><div className="card-body stack tight"><div className="bigstat">{dollars(d.cost.total_actual_cents)}</div>
          <div className="small">Actual cost recorded on {d.cost.jobs_with_actual_cost} of {d.cost.completed_jobs} completed jobs.</div>
          {d.cost.estimate_vs_actual.n > 0 && <div className="small">Where both exist ({d.cost.estimate_vs_actual.n} jobs): estimated {dollars(d.cost.estimate_vs_actual.estimated_cents)}, actual {dollars(d.cost.estimate_vs_actual.actual_cents)}.</div>}
          <p className="xs muted">{d.cost.note}</p></div></div></div>
      <div className="card"><div className="card-head"><h2>Properties</h2></div><div className="table-wrap"><table className="stack-table"><thead><tr><th>Property</th><th>Received</th><th>Resolved</th><th>Open now</th><th>Overdue now</th><th>Time to complete</th></tr></thead><tbody>
        {d.properties.length ? d.properties.map((p: R) => <tr key={p.property_id}><td data-label="Property"><Link to={`/properties/${p.property_id}`}>{p.property_name}</Link></td><td data-label="Received">{p.created}</td><td data-label="Resolved">{p.resolved}</td><td data-label="Open now">{p.open_now}</td><td data-label="Overdue now">{p.overdue_now}</td><td data-label="Time to complete">{hrs(p.resolution_hours)}</td></tr>) : <tr><td colSpan={6} className="muted">No property activity in this period.</td></tr>}</tbody></table></div></div>
      <div className="small faint">{d.method} In view: {d.data_quality.requests_in_view} requests. {d.data_quality.no_category} received without a category, {d.data_quality.no_due_date} without a due date, {d.data_quality.completed_without_cost} completed jobs without a cost.{d.data_quality.truncated_at_row_cap && " The view was capped at 20,000 requests; narrow the filters."}</div></div>}
  </>);
}
