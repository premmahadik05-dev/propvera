import { RequestIntel } from "../components/RequestIntel";
import { RequestRecurring } from "./Recurring";
import { RequestCost, RequestMemory } from "./History";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ago, fmtDate, fmtDateTime, get, label, post, type R } from "../api";
import { useAuth } from "../auth";
import AIPanel from "../components/AIPanel";
import Attachments from "../components/Attachments";
import { Alert, Empty, ErrorState, Field, FormError, Modal, PageHead, PriorityBadge, Skeleton, StatusBadge, Stepper, useForm, useLoad, useToast } from "../components/ui";

const LIFECYCLE = ["Reported", "Under review", "Approved", "Vendor assigned", "In progress", "Completed", "Verified", "Closed"];
const STAGE: Record<string, number> = { new: 0, under_review: 1, approved: 2, waiting_for_approval: 2, assigned: 3, scheduled: 3, in_progress: 4, waiting_for_parts: 4, completed: 5, verified: 6, closed: 8 };

function DraftModal({ req, onClose, onDone, aiConfigured }: { req: R; onClose: () => void; onDone: () => void; aiConfigured: boolean }) {
  const toast = useToast();
  const hasVendor = req.work_orders.some((w: R) => w.vendor_name);
  const f = useForm({ recipient_type: "tenant", use_ai: false });
  return (<Modal title="Draft a message" onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={f.busy} form="draft-form">{f.busy ? "Drafting..." : "Create draft"}</button></>}>
    <form id="draft-form" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post("/api/communications/draft", { request_id: req.id, recipient_type: f.v.recipient_type, use_ai: f.v.use_ai }); toast("ok", "Draft created. Review it in Communications."); onDone(); onClose(); }); }}>
      <Field label="Who is it for?"><select value={f.v.recipient_type} onChange={f.set("recipient_type")}><option value="tenant" disabled={!req.tenant_id}>Tenant{req.tenant_id ? "" : " (none on this request)"}</option><option value="vendor" disabled={!hasVendor}>Vendor{hasVendor ? "" : " (assign one first)"}</option></select></Field>
      <label className="check"><input type="checkbox" checked={f.v.use_ai} disabled={!aiConfigured} onChange={f.set("use_ai")} />Write the draft with AI {!aiConfigured && <span className="muted small">(AI not configured)</span>}</label>
      <p className="small muted">Either way the message is only a draft. A person reviews, approves and sends it. Tenant names and contact details are never sent to AI.</p><FormError message={f.error} /></form></Modal>);
}

export default function RequestDetail() {
  const { id } = useParams();
  const { can, me } = useAuth();
  const toast = useToast();
  const { data: r, error, loading, reload } = useLoad(() => get<R>(`/api/requests/${id}`), [id]);
  const meta = useLoad(() => get<R>("/api/meta"), []);
  const comms = useLoad(() => can("comms.draft") ? get<R>(`/api/communications?request_id=${id}`) : Promise.resolve({ items: [] } as R), [id]);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiErr, setAiErr] = useState("");
  const [modal, setModal] = useState<"" | "cancel" | "priority" | "close" | "draft">("");
  const review = useForm({ category: "", priority: "", note: "" });
  const note = useForm({ body: "" });
  const small = useForm({ reason: "", priority: "normal", note: "", resolution: "" });
  const ai = meta.data?.ai || { configured: false };

  useEffect(() => { if (r && !review.v.category && !review.v.priority) review.setV({ category: r.category || "", priority: r.priority || "", note: "" }); /* eslint-disable-next-line */ }, [r?.id]);

  async function act(path: string, body: R = {}, msg = "Saved") {
    try { await post(path, body); toast("ok", msg); await reload(true); return true; } catch (e) { toast("error", (e as Error).message); return false; }
  }
  async function runAI() {
    setAiBusy(true); setAiErr("");
    try { await post(`/api/requests/${id}/classify`); await reload(true); toast("ok", "AI suggestion ready for your review"); }
    catch (e) { setAiErr((e as Error).message); await reload(true); }
    finally { setAiBusy(false); }
  }
  if (error) return <div className="card"><ErrorState error={error} retry={reload} /></div>;
  if (loading && !r) return <div className="card"><Skeleton rows={8} /></div>;
  if (!r) return null;
  const reviewable = ["new", "under_review"].includes(r.status);
  const aiHigh = r.ai_result && (r.ai_result.suggested_priority === "emergency" || r.ai_result.safety_concern);
  const needsNote = reviewable && aiHigh && review.v.priority && review.v.priority !== "emergency";
  const activeWo = r.work_orders.find((w: R) => !["cancelled"].includes(w.status));
  const canCancel = can("request.review") && !["closed", "cancelled", "verified", "completed"].includes(r.status) && !r.work_orders.some((w: R) => !["cancelled", "verified"].includes(w.status));
  const noOpen = !r.work_orders.some((w: R) => !["cancelled"].includes(w.status));

  return (<>
    <PageHead crumbs={[{ to: "/requests", label: "Requests" }, { label: `#${r.id}` }]} title={r.title}
      sub={<span className="row"><StatusBadge status={r.status} /><PriorityBadge priority={r.priority} />{r.is_overdue && <span className="badge red">Overdue</span>}<span className="muted">{r.property_name}, unit {r.unit_number}</span></span>}
      actions={<>
        {can("comms.draft") && <button className="btn" onClick={() => setModal("draft")}>Draft message</button>}
        {can("request.review") && !reviewable && !["closed", "cancelled", "verified", "completed"].includes(r.status) && <button className="btn" onClick={() => { small.setV((v) => ({ ...v, priority: r.priority })); setModal("priority"); }}>Change priority</button>}
        {can("request.close") && r.status === "verified" && <button className="btn primary" onClick={() => setModal("close")}>Close request</button>}
        {canCancel && <button className="btn danger" onClick={() => setModal("cancel")}>Cancel request</button>}</>} />
    {r.status !== "cancelled" && STAGE[r.status] !== undefined && <div className="card" style={{ marginBottom: "1.1rem" }}><Stepper label="Request lifecycle" steps={LIFECYCLE.map((l) => ({ label: l }))} current={STAGE[r.status]} /></div>}
    {r.status === "cancelled" && <div style={{ marginBottom: "1.1rem" }}><Alert kind="warn">This request was cancelled.{r.cancel_reason ? ` Reason: ${r.cancel_reason}` : ""}</Alert></div>}
    <div className="grid side">
      <div className="stack">
        <div className="card"><div className="card-head"><h2>Description</h2><span className="small muted">Logged {ago(r.created_at)} via {r.source}</span></div><div className="card-body stack">
          <p style={{ whiteSpace: "pre-wrap", margin: 0 }}>{r.description}</p>
          <dl className="kv"><dt>Entry permission</dt><dd>{r.entry_permission ? "Tenant allows entry when not home" : "Not granted. Arrange access with the tenant."}</dd>
            <dt>Category</dt><dd>{label(r.category)}</dd><dt>Due</dt><dd>{fmtDate(r.due_date)}{r.is_overdue && <span className="badge red" style={{ marginLeft: ".5rem" }}>Overdue</span>}</dd>
            {r.review_note && <><dt>Review note</dt><dd>{r.review_note}</dd></>}{r.resolution_notes && <><dt>Resolution</dt><dd>{r.resolution_notes}</dd></>}{r.cancel_reason && <><dt>Cancelled because</dt><dd>{r.cancel_reason}</dd></>}</dl></div></div>

        {(reviewable || r.ai_status !== "not_run" || can("request.review")) && <AIPanel req={r} aiConfigured={!!ai.configured} aiMessage={ai.message} canRun={can("request.review") && reviewable} busy={aiBusy} onRun={runAI}
          onUse={(a) => review.setV((v) => ({ ...v, category: a.category, priority: a.suggested_priority }))} />}
        {aiErr && <Alert kind="error">{aiErr}</Alert>}
        <RequestIntel requestId={r.id} />
        <RequestRecurring requestId={r.id} />
        <RequestMemory requestId={r.id} />
        <RequestCost requestId={r.id} />

        {reviewable && can("request.review") && <div className="card"><div className="card-head"><h2>Review and approve</h2></div><form className="card-body stack" onSubmit={(e) => { e.preventDefault(); review.run(async () => { await post(`/api/requests/${id}/review`, review.v); toast("ok", "Request approved"); await reload(true); }); }}>
          <p className="muted small">You decide the final category and priority. {r.ai_result ? "The AI suggestion is only a starting point." : "AI has not been used, so classify by hand."}</p>
          <div className="form-grid"><Field label="Category" error={review.fields.category}><select value={review.v.category} onChange={review.set("category")} required><option value="">Choose...</option>{(meta.data?.categories || []).map((c: string) => <option key={c} value={c}>{label(c)}</option>)}</select></Field>
            <Field label="Priority" error={review.fields.priority}><select value={review.v.priority} onChange={review.set("priority")} required><option value="">Choose...</option>{(meta.data?.priorities || []).map((c: string) => <option key={c} value={c}>{label(c)}</option>)}</select></Field>
            <Field label={needsNote ? "Reason for the lower priority (required)" : "Review note (optional)"} className="full" error={review.fields.note} hint={needsNote ? "The AI flagged this as urgent or a safety concern. Explain why you are rating it lower." : undefined}><textarea value={review.v.note} onChange={review.set("note")} style={{ minHeight: 70 }} /></Field></div>
          {needsNote && <Alert kind="warn">The AI flagged this request as urgent or a safety concern.</Alert>}
          <FormError message={review.error} /><div className="row"><button className="btn primary" disabled={review.busy || !review.v.category || !review.v.priority}>{review.busy ? "Approving..." : "Approve request"}</button></div></form></div>}

        <div className="card"><div className="card-head"><h2>Work orders</h2>
          {can("workorder.manage") && r.status === "approved" && noOpen && <button className="btn sm primary" onClick={() => act(`/api/requests/${id}/work-orders`, {}, "Work order created")}>Create work order</button>}</div>
          {!r.work_orders.length ? <Empty title="No work order yet">{r.status === "approved" ? "Create one to assign a vendor." : "A work order can be created once the request is approved."}</Empty> :
            <div className="table-wrap"><table><tbody>{r.work_orders.map((w: R) => <tr key={w.id}><td><Link to={`/work-orders/${w.id}`}>Work order #{w.id}</Link></td><td><StatusBadge status={w.status} /></td><td>{w.vendor_name || <span className="muted">No vendor yet</span>}</td></tr>)}</tbody></table></div>}
          {activeWo?.status === "pending_approval" && <div className="card-foot small">Waiting for a manager to approve the spend. <Link to="/approvals">Open approvals</Link></div>}</div>

        <div className="card"><div className="card-head"><h2>Timeline</h2></div><div className="card-body stack">
          {can("request.write") && <form className="row" style={{ alignItems: "flex-start" }} onSubmit={(e) => { e.preventDefault(); note.run(async () => { await post(`/api/requests/${id}/notes`, note.v); note.setV({ body: "" }); await reload(true); toast("ok", "Note added"); }); }}>
            <div className="grow"><textarea aria-label="Internal note" placeholder="Add an internal note (not sent to anyone)" value={note.v.body} onChange={note.set("body")} style={{ minHeight: 56 }} /></div><button className="btn" disabled={note.busy || !note.v.body.trim()}>Add note</button></form>}
          <FormError message={note.error} />
          <ul className="timeline">{[...r.timeline].reverse().map((e: R) => <li key={e.id} className={e.kind}><div>{e.kind === "status" ? <><StatusBadge status={e.to_status} /> {e.body}</> : e.body || label(e.kind)}</div><div className="small muted">{e.actor_name} · {fmtDateTime(e.created_at)}</div></li>)}</ul></div></div>
      </div>

      <div className="stack">
        <div className="card"><div className="card-head"><h2>Location and tenant</h2></div><div className="card-body"><dl className="kv" style={{ gridTemplateColumns: "100px 1fr" }}>
          <dt>Property</dt><dd><Link to={`/properties/${r.property_id}`}>{r.property_name}</Link></dd><dt>Unit</dt><dd><Link to={`/units/${r.unit_id}`}>{r.unit_number}</Link></dd>
          <dt>Tenant</dt><dd>{r.tenant_id ? <Link to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</Link> : "Unknown"}</dd>
          {r.tenant_id && <><dt>Phone</dt><dd>{r.tenant_phone || "-"}</dd><dt>Email</dt><dd>{r.tenant_email || "-"}</dd></>}
          <dt>Vendor</dt><dd>{r.assigned_vendor_name || "-"}</dd></dl>
          {r.tenant_phone === "hidden" && <p className="small muted" style={{ marginTop: ".6rem" }}>Contact details are hidden for your role.</p>}</div></div>
        <div className="card"><div className="card-head"><h2>Photos and documents</h2></div><div className="card-body"><Attachments entityType="request" entityId={r.id} /></div></div>
        {can("comms.draft") && <div className="card"><div className="card-head"><h2>Messages</h2><Link to="/communications" className="small">Open center</Link></div>
          {!comms.data?.items.length ? <Empty title="No messages drafted" /> : <div>{comms.data.items.map((c: R) => <Link key={c.id} to="/communications" className="notif" style={{ textDecoration: "none" }}><div className="row between"><strong>{c.subject}</strong><StatusBadge status={c.status} /></div><div className="small muted">To {c.recipient_type} · {c.source === "ai" ? "AI draft" : "template draft"}</div></Link>)}</div>}</div>}
        {me && <div className="small faint">Signed in as {me.role_label}. Estimated cost and spend approvals are handled on the work order.</div>}
      </div>
    </div>

    {modal === "cancel" && <Modal title="Cancel this request?" narrow onClose={() => setModal("")} footer={<><button className="btn" onClick={() => setModal("")}>Keep it</button><button className="btn danger" disabled={small.busy || small.v.reason.trim().length < 3} onClick={() => small.run(async () => { await post(`/api/requests/${id}/cancel`, { reason: small.v.reason }); setModal(""); toast("ok", "Request cancelled"); await reload(true); })}>Cancel request</button></>}>
      <Field label="Reason (recorded in the timeline)"><textarea value={small.v.reason} onChange={small.set("reason")} /></Field><FormError message={small.error} /></Modal>}
    {modal === "priority" && <Modal title="Change priority" narrow onClose={() => setModal("")} footer={<><button className="btn" onClick={() => setModal("")}>Cancel</button><button className="btn primary" disabled={small.busy} onClick={() => small.run(async () => { await post(`/api/requests/${id}/priority`, { priority: small.v.priority, note: small.v.note }); setModal(""); toast("ok", "Priority updated"); await reload(true); })}>Save</button></>}>
      <div className="stack"><Field label="New priority"><select value={small.v.priority} onChange={small.set("priority")}>{["emergency", "high", "normal", "low"].map((p) => <option key={p}>{p}</option>)}</select></Field>
        <Field label="Reason" hint="Required (10+ characters) when lowering an urgent request."><textarea value={small.v.note} onChange={small.set("note")} /></Field><FormError message={small.error} /></div></Modal>}
    {modal === "close" && <Modal title="Close this request" narrow onClose={() => setModal("")} footer={<><button className="btn" onClick={() => setModal("")}>Cancel</button><button className="btn primary" disabled={small.busy} onClick={() => small.run(async () => { await post(`/api/requests/${id}/close`, { resolution_notes: small.v.resolution }); setModal(""); toast("ok", "Request closed"); await reload(true); })}>Close request</button></>}>
      <div className="stack"><Field label="Resolution notes" hint="Only verified work can be closed."><textarea value={small.v.resolution} onChange={small.set("resolution")} /></Field><FormError message={small.error} /></div></Modal>}
    {modal === "draft" && <DraftModal req={r} aiConfigured={!!ai.configured} onClose={() => setModal("")} onDone={() => comms.reload(true)} />}
  </>);
}
