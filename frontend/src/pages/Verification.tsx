import { useState } from "react";
import { Link } from "react-router-dom";
import { ago, get, qs, type R } from "../api";
import { Alert, Empty, ErrorState, PageHead, Pager, Skeleton, useLoad, Field } from "../components/ui";

const VIEWS: [string, string][] = [["awaiting", "Awaiting verification"], ["info_requested", "Information requested"], ["recent", "Recently verified"]];

export default function Verification() {
  const [view, setView] = useState("awaiting");
  const [page, setPage] = useState(1);
  const [propertyId, setPropertyId] = useState("");
  const props = useLoad(() => get<R>("/api/properties?page_size=100"), []);
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/verification/queue${qs({ view, page, page_size: 15, property_id: propertyId })}`), [view, page, propertyId]);
  const pol = data?.policy;
  const required = pol ? Object.entries(pol).filter(([, v]) => v).map(([k]) => k.replace("require_", "").replace(/_/g, " ")) : [];
  return (<>
    <PageHead title="Verification queue" sub="Completed work is not verified until a person checks it. The checks below are rules over recorded evidence, not AI, and they do not replace your judgement." />
    {data && <div style={{ marginBottom: "1rem" }}><Alert kind="info">{required.length ? <>This organization requires: <strong>{required.join(", ")}</strong>. Approval is blocked without it unless the verifier gives a recorded override reason.</> : <>No evidence is required by policy. Checks are shown for information. An owner or administrator can require evidence in Settings.</>}</Alert></div>}
    <div className="tabs" role="tablist">{VIEWS.map(([k, l]) => <button key={k} role="tab" aria-selected={view === k} className="tab" onClick={() => { setView(k); setPage(1); }}>{l}{data?.counts && k !== "recent" ? ` (${data.counts[k]})` : ""}</button>)}</div>
    <div className="filters"><Field label="Property"><select value={propertyId} onChange={(e) => { setPropertyId(e.target.value); setPage(1); }}><option value="">All properties</option>{(props.data?.items || []).map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field></div>
    {error ? <div className="card"><ErrorState error={error} retry={reload} /></div> : loading && !data ? <div className="card"><Skeleton /></div> : data && (!data.items.length
      ? <div className="card"><Empty title={view === "awaiting" ? "Nothing is waiting for verification" : view === "info_requested" ? "No information requests are open" : "Nothing has been verified yet"} /></div>
      : <div className="card"><div className="table-wrap"><table className="stack-table"><thead><tr><th>Work order</th><th>Property</th><th>Vendor</th><th>{view === "recent" ? "Verified" : "Waiting"}</th><th>Evidence</th></tr></thead><tbody>
        {data.items.map((w: R) => <tr key={w.id}>
          <td data-label="Work order"><Link className="title" to={`/work-orders/${w.id}`}>#{w.id} {w.request_title}</Link>{w.info_requested_at && <div className="small muted">Asked: {w.info_request_note}</div>}</td>
          <td data-label="Property">{w.property_name}, {w.unit_number}</td><td data-label="Vendor">{w.vendor_name || "-"}</td>
          <td data-label={view === "recent" ? "Verified" : "Waiting"}>{view === "recent" ? ago(w.verified_at) : w.waiting_hours != null ? (w.waiting_hours < 48 ? `${Math.round(w.waiting_hours)} h` : `${Math.round(w.waiting_hours / 24)} days`) : "-"}</td>
          <td data-label="Evidence"><span className={`badge ${w.required_failed.length ? "red" : w.checks_met === w.checks_total ? "green" : "amber"}`}>{w.checks_met}/{w.checks_total} checks</span> {w.photo_count} photo{w.photo_count === 1 ? "" : "s"}{w.flags.length > 0 && <div className="small muted">{w.flags[0]}</div>}</td></tr>)}</tbody></table></div>
        <Pager page={page} pageSize={15} total={data.total} onPage={setPage} /></div>)}
  </>);
}
