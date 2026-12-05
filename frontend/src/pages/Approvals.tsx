import { useState } from "react";
import { Link } from "react-router-dom";
import { ago, dollars, get, post, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Empty, ErrorState, Field, FormError, Modal, PageHead, Pager, Skeleton, StatusBadge, useForm, useLoad, useToast } from "../components/ui";

export default function Approvals() {
  const { can, me } = useAuth();
  const toast = useToast();
  const [status, setStatus] = useState("pending");
  const [page, setPage] = useState(1);
  const [target, setTarget] = useState<{ a: R; decision: "approve" | "reject" } | null>(null);
  const f = useForm({ note: "" });
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/approvals?status=${status}&page=${page}&page_size=15`), [status, page]);
  return (<>
    <PageHead title="Approvals" sub="Spending at or above your organization's threshold needs a manager or owner. You cannot approve spend you requested yourself." />
    <div className="tabs" role="tablist">{["pending", "approved", "rejected"].map((s) => <button key={s} role="tab" aria-selected={status === s} className="tab" onClick={() => { setStatus(s); setPage(1); }}>{s[0].toUpperCase() + s.slice(1)}</button>)}</div>
    {error ? <div className="card"><ErrorState error={error} retry={reload} /></div> : loading && !data ? <div className="card"><Skeleton /></div> : data && (!data.items.length ? <div className="card"><Empty title={status === "pending" ? "Nothing waiting for approval" : `No ${status} approvals`} /></div> :
      <div className="stack">{data.items.map((a: R) => (<div className="card" key={a.id}><div className="card-body stack tight">
        <div className="row between"><div><strong>{a.payload.vendor_name}</strong> for <Link to={`/work-orders/${a.work_order_id}`}>{a.request_title}</Link></div><StatusBadge status={a.status} /></div>
        <div className="muted small">{a.property_name}, unit {a.unit_number} · requested by {a.requested_by_name} {ago(a.created_at)}</div>
        <div className="row"><span className="badge navy">Estimate {dollars(a.payload.estimated_cost_cents)}</span><span className="small muted">{a.reason}</span></div>
        {a.payload.note && <div className="small">Note: {a.payload.note}</div>}
        {a.status !== "pending" && <div className="small muted">{a.status === "approved" ? "Approved" : "Rejected"} by {a.decided_by_name} {ago(a.decided_at)}{a.decision_note && `: ${a.decision_note}`}</div>}
        {a.status === "pending" && (can("spend.approve") ? (a.requested_by_id === me?.user.id ? <Alert kind="info">You requested this, so someone else must approve it. You can still reject it.</Alert> : null) : <Alert kind="info">Only a property manager, administrator or owner can decide this.</Alert>)}
        {a.status === "pending" && can("spend.approve") && <div className="row"><button className="btn primary" disabled={a.requested_by_id === me?.user.id} onClick={() => { f.setV({ note: "" }); setTarget({ a, decision: "approve" }); }}>Approve</button><button className="btn danger" onClick={() => { f.setV({ note: "" }); setTarget({ a, decision: "reject" }); }}>Reject</button></div>}</div></div>))}
        <div className="card"><Pager page={page} pageSize={15} total={data.total} onPage={setPage} /></div></div>)}
    {target && <Modal title={target.decision === "approve" ? "Approve this spend?" : "Reject this assignment?"} narrow onClose={() => setTarget(null)} footer={<><button className="btn" onClick={() => setTarget(null)}>Back</button>
      <button className={`btn ${target.decision === "approve" ? "primary" : "danger"}`} disabled={f.busy || (target.decision === "reject" && f.v.note.trim().length < 5)} form="decide">{target.decision === "approve" ? "Approve" : "Reject"}</button></>}>
      <form id="decide" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post(`/api/approvals/${target.a.id}/decide`, { decision: target.decision, note: f.v.note }); toast("ok", target.decision === "approve" ? "Approved. The vendor is now assigned." : "Rejected. The work order is open again."); setTarget(null); reload(true); }); }}>
        <p>{target.a.payload.vendor_name}, {dollars(target.a.payload.estimated_cost_cents)} for {target.a.request_title}.</p>
        <Field label={target.decision === "reject" ? "Reason (required)" : "Note (optional)"}><textarea value={f.v.note} onChange={f.set("note")} style={{ minHeight: 60 }} /></Field><FormError message={f.error} /></form></Modal>}
  </>);
}
