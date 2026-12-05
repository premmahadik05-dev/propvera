import { VendorMatches } from "../components/VendorMatches";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { dollars, fmtDate, fmtDateTime, get, label, post, qs, toCents, type R } from "../api";
import { useAuth } from "../auth";
import Attachments from "../components/Attachments";
import { VerificationPanel, VerifyModal, useVerification } from "../components/Verification";
import { Alert, Empty, ErrorState, Field, FormError, Icon, Modal, PageHead, Pager, PriorityBadge, SearchInput, Skeleton, StatusBadge, Stepper, useDebounced, useForm, useLoad, useToast } from "../components/ui";

const WO_STAGE: Record<string, number> = { open: 0, pending_approval: 1, assigned: 2, scheduled: 3, in_progress: 4, waiting_for_parts: 4, completed: 5, verified: 7 };
const WO_QUICK: [string, string][] = [["All", ""], ["Open", "open"], ["Pending approval", "pending_approval"], ["Active with vendor", "assigned,scheduled,in_progress,waiting_for_parts"], ["Awaiting verification", "completed"], ["Verified", "verified"]];

const WO_STATUSES = ["open", "pending_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts", "completed", "verified", "cancelled"];

export function WorkOrders() {
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const page = Number(sp.get("page") || 1);
  const status = sp.get("status") || "";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); if (k !== "page") n.delete("page"); setSp(n, { replace: true }); };
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/work-orders${qs({ q: dq, status, page, page_size: 20 })}`), [dq, sp.toString()]);
  return (<>
    <PageHead title="Work orders" sub="Jobs raised from approved requests: vendor assignment, spend approval, progress and verified completion." />
    <div className="chips" role="group" aria-label="Quick filters" style={{ marginBottom: "1rem" }}>{WO_QUICK.map(([l, v]) => <button key={l} type="button" className="chip-btn" aria-pressed={status === v} onClick={() => set("status", v)}>{l}</button>)}</div>
    <div className="card"><div className="filters"><Field label="Search" className="wide"><SearchInput value={q} onChange={(e) => setQ(e.target.value)} placeholder="Request title or unit" /></Field>
      <Field label="Status"><select value={status} onChange={(e) => set("status", e.target.value)}><option value="">All</option>{WO_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}<option value="assigned,scheduled,in_progress,waiting_for_parts">Active (with vendor)</option></select></Field></div>
      {error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton /> : data && (!data.items.length ? <Empty title="No work orders" icon="wrench">Approve a request, then create a work order from it.</Empty> :
        <div className="table-wrap"><table className="stack-table"><thead><tr><th>Work order</th><th>Location</th><th>Vendor</th><th>Status</th><th>Estimate</th><th>Scheduled</th></tr></thead><tbody>
          {data.items.map((w: R) => <tr key={w.id} className={`clickable prio-${w.priority || "none"}`} onClick={() => nav(`/work-orders/${w.id}`)}><td data-label="Work order"><span className="title">#{w.id} {w.request_title}</span><div><PriorityBadge priority={w.priority} /></div></td>
            <td data-label="Location">{w.property_name}<div className="small muted">Unit {w.unit_number}</div></td><td data-label="Vendor">{w.vendor_name || <span className="muted">Unassigned</span>}</td>
            <td data-label="Status"><StatusBadge status={w.status} /></td><td data-label="Estimate">{dollars(w.estimated_cost_cents)}</td><td data-label="Scheduled">{fmtDate(w.scheduled_for)}</td></tr>)}</tbody></table></div>)}
      {data && <Pager page={page} pageSize={20} total={data.total} onPage={(p) => set("page", String(p))} />}</div></>);
}

function AssignModal({ wo, onClose, onDone }: { wo: R; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const vendors = useLoad(() => get<R>("/api/vendors?active=true&page_size=200"), []);
  const settings = useLoad(() => get<R>("/api/org/settings"), []);
  const f = useForm({ vendor_id: "", cost: "", scheduled_for: "", note: "" });
  const cents = toCents(f.v.cost);
  const threshold = settings.data?.approval_threshold_cents;
  const needsApproval = Number.isFinite(cents) && threshold != null && cents >= threshold;
  const vendor = vendors.data?.items.find((v: R) => String(v.id) === f.v.vendor_id);
  return (<Modal title={wo.vendor_id ? "Reassign vendor" : "Assign a vendor"} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" form="assign" disabled={f.busy || !f.v.vendor_id || !Number.isFinite(cents)}>{needsApproval ? "Request approval" : "Assign vendor"}</button></>}>
    <form id="assign" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { const w = await post<R>(`/api/work-orders/${wo.id}/assign`, { vendor_id: Number(f.v.vendor_id), estimated_cost_cents: cents, scheduled_for: f.v.scheduled_for ? new Date(f.v.scheduled_for).toISOString() : null, note: f.v.note });
      toast("ok", w.status === "pending_approval" ? "Sent for approval" : "Vendor assigned"); onDone(); onClose(); }); }}>
      {wo.request_id && <VendorMatches requestId={wo.request_id} chosen={f.v.vendor_id} onChoose={(id) => f.setV((p) => ({ ...p, vendor_id: String(id) }))} />}
      <Field label="Vendor" error={f.fields.vendor_id}><select value={f.v.vendor_id} onChange={f.set("vendor_id")} required><option value="">Choose a vendor</option>{vendors.data?.items.map((v: R) => <option key={v.id} value={v.id}>{v.name} ({v.trades.map(label).join(", ")})</option>)}</select></Field>
      {vendor && wo.category && !vendor.trades.length && <Alert kind="warn">This vendor has no trades listed.</Alert>}
      <div className="form-grid"><Field label="Estimated cost (USD)" error={f.fields.estimated_cost_cents}><input inputMode="decimal" value={f.v.cost} onChange={f.set("cost")} placeholder="250.00" required /></Field>
        <Field label="Scheduled for (optional)"><input type="datetime-local" value={f.v.scheduled_for} onChange={f.set("scheduled_for")} /></Field></div>
      <Field label="Note to record (optional)"><textarea style={{ minHeight: 60 }} value={f.v.note} onChange={f.set("note")} /></Field>
      {needsApproval && <Alert kind="warn"><div><strong>Approval required.</strong> At or above {dollars(threshold)}, a manager or owner must approve this spend before the vendor is assigned.</div></Alert>}
      <FormError message={f.error} /></form></Modal>);
}

export function WorkOrderDetail() {
  const { id } = useParams();
  const { can, me } = useAuth();
  const toast = useToast();
  const { data: w, error, loading, reload } = useLoad(() => get<R>(`/api/work-orders/${id}`), [id]);
  const [modal, setModal] = useState<"" | "assign" | "status" | "verify">("");
  const ver = useVerification(id!);
  const [target, setTarget] = useState("in_progress");
  const f = useForm({ note: "", scheduled_for: "", completion_notes: "", actual_cost: "", decision: "approve", work_description: "" });
  if (error) return <div className="card"><ErrorState error={error} retry={reload} /></div>;
  if (loading && !w) return <div className="card"><Skeleton rows={6} /></div>;
  if (!w) return null;
  const mg = can("workorder.manage");
  const NEXT: Record<string, [string, string][]> = {
    assigned: [["scheduled", "Schedule visit"], ["in_progress", "Start work"], ["waiting_for_parts", "Waiting for parts"]],
    scheduled: [["in_progress", "Start work"], ["waiting_for_parts", "Waiting for parts"]],
    in_progress: [["waiting_for_parts", "Waiting for parts"], ["completed", "Mark completed"]],
    waiting_for_parts: [["scheduled", "Schedule visit"], ["in_progress", "Resume work"]],
  };
  const open = (s: string) => { setTarget(s); f.setV((v) => ({ ...v, note: "", completion_notes: w.completion_notes || "", scheduled_for: "" })); setModal("status"); };
  const cents = f.v.actual_cost ? toCents(f.v.actual_cost) : undefined;
  const lastDecision = [...w.events].reverse().find((e: R) => e.from_status === "pending_approval");
  return (<>
    <PageHead crumbs={[{ to: "/work-orders", label: "Work orders" }, { label: `#${w.id}` }]} title={`Work order #${w.id}`}
      sub={<span className="row"><StatusBadge status={w.status} /><PriorityBadge priority={w.priority} /><Link to={`/requests/${w.request_id}`}>{w.request_title}</Link></span>}
      actions={<>
        {mg && ["open", "assigned"].includes(w.status) && <button className="btn primary" onClick={() => setModal("assign")}>{w.vendor_id ? "Reassign vendor" : "Assign vendor"}</button>}
        {mg && (NEXT[w.status] || []).map(([s, l]) => <button key={s} className={`btn ${s === "completed" ? "primary" : ""}`} onClick={() => open(s)}>{l}</button>)}
        {mg && ["open", "assigned", "scheduled", "in_progress", "waiting_for_parts"].includes(w.status) && <button className="btn danger" onClick={() => open("cancelled")}>Cancel</button>}
        {can("workorder.verify") && w.status === "completed" && <button className="btn primary" onClick={() => { f.setV((v) => ({ ...v, note: "", decision: "approve" })); setModal("verify"); }}>Verify work</button>}</>} />
    {w.status === "pending_approval" && <div style={{ marginBottom: "1rem" }}><Alert kind="warn"><div><strong>Waiting for spend approval.</strong> {can("spend.approve") ? <Link to="/approvals">Review it in Approvals.</Link> : "A manager or owner must approve before a vendor is assigned."}</div></Alert></div>}
    {w.status === "completed" && !can("workorder.verify") && <div style={{ marginBottom: "1rem" }}><Alert kind="info">The work is complete and waiting for a manager to verify it.</Alert></div>}
    {(() => {
      const approvalUsed = w.status === "pending_approval" || w.events.some((e: R) => e.to_status === "pending_approval");
      const prev = [...w.events].reverse().find((e: R) => e.to_status !== "cancelled")?.to_status || "open";
      const cur = w.status === "cancelled" ? (WO_STAGE[prev] ?? 0) : (WO_STAGE[w.status] ?? 0);
      const steps = [{ label: "Created" }, { label: approvalUsed ? "Spend approval" : "Spend approval (not needed)", skipped: !approvalUsed && cur > 1 }, { label: "Vendor assigned" }, { label: "Scheduled", skipped: !w.scheduled_for && cur > 3 }, { label: "In progress" }, { label: "Completed" }, { label: "Verified" }];
      return <div className="card" style={{ marginBottom: "1.1rem" }}><Stepper label="Work order workflow" steps={steps} current={cur} stopped={w.status === "cancelled"} /></div>;
    })()}
    <div className="grid side"><div className="stack">
      <div className="card"><div className="card-head"><h2>Details</h2></div><div className="card-body"><dl className="kv">
        <dt>Property</dt><dd>{w.property_name}, unit {w.unit_number}</dd><dt>Vendor</dt><dd>{w.vendor_name ? <>{w.vendor_name} {w.vendor_phone && <span className="muted">· {w.vendor_phone}</span>}</> : "Not assigned"}</dd>
        <dt>Estimated cost</dt><dd>{dollars(w.estimated_cost_cents)}</dd><dt>Actual cost</dt><dd>{dollars(w.actual_cost_cents)}</dd><dt>Scheduled</dt><dd>{fmtDateTime(w.scheduled_for)}</dd>
        <dt>Request due</dt><dd>{fmtDate(w.due_date)}</dd><dt>Entry permission</dt><dd>{w.entry_permission ? "Granted" : "Not granted"}</dd><dt>Instructions</dt><dd style={{ whiteSpace: "pre-wrap" }}>{w.instructions || "-"}</dd>
        {w.work_description && <><dt>Progress notes</dt><dd>{w.work_description}</dd></>}{w.completion_notes && <><dt>Completion notes</dt><dd>{w.completion_notes}</dd></>}
        {w.verified_at && <><dt>Verified</dt><dd>{w.verified_by_name} on {fmtDate(w.verified_at)}{w.verification_note && ` - ${w.verification_note}`}</dd></>}</dl></div></div>
      <div className="card"><div className="card-head"><h2>History</h2></div><ul className="timeline card-body">{[...w.events].reverse().map((e: R) => <li key={e.id} className="status"><div><StatusBadge status={e.to_status} /> {e.note}</div><div className="small muted">{e.actor_name} · {fmtDateTime(e.created_at)}</div></li>)}</ul></div></div>
      <div className="stack">
        <div className="card"><div className="card-head"><h2><Icon name="dollar" size={16} />Spend and approval</h2></div><div className="card-body"><dl className="kv" style={{ gridTemplateColumns: "120px 1fr" }}>
          <dt>Estimate</dt><dd><strong>{dollars(w.estimated_cost_cents)}</strong></dd><dt>Actual</dt><dd>{dollars(w.actual_cost_cents)}</dd>
          {me?.org.approval_threshold_cents != null && <><dt>Threshold</dt><dd>{dollars(me.org.approval_threshold_cents)}</dd></>}
          <dt>Approval</dt><dd>{w.status === "pending_approval" ? <span className="badge amber">Waiting for approval</span>
            : lastDecision?.to_status === "assigned" ? <span className="badge green">Approved</span>
              : lastDecision?.to_status === "open" && w.status === "open" ? <span className="badge red">Rejected, reassign needed</span>
                : lastDecision?.to_status === "open" ? <span className="badge plain">Earlier request rejected</span>
                : w.estimated_cost_cents != null ? <span className="badge plain">Not required</span> : <span className="muted">No estimate yet</span>}</dd></dl>
          <p className="xs muted" style={{ margin: ".8rem 0 0" }}>Spend at or above the threshold needs approval from a second authorised person. Nobody can approve their own request.</p></div></div>
        <VerificationPanel wo={w} onChanged={() => reload(true)} />
        <div className="card"><div className="card-head"><h2>Completion evidence</h2></div><div className="card-body"><Attachments entityType="work_order" entityId={w.id} kinds={["completion_evidence", "photo", "document"]} /></div></div>
        <div className="small faint">{me?.role_label}. Statuses move forward only through the buttons above.</div></div></div>

    {modal === "assign" && <AssignModal wo={w} onClose={() => setModal("")} onDone={() => reload(true)} />}
    {modal === "status" && <Modal title={target === "cancelled" ? "Cancel work order" : label(target)} narrow onClose={() => setModal("")} footer={<><button className="btn" onClick={() => setModal("")}>Back</button>
      <button className={`btn ${target === "cancelled" ? "danger" : "primary"}`} disabled={f.busy || (target === "completed" && !f.v.completion_notes.trim()) || (target === "cancelled" && !f.v.note.trim()) || (target === "scheduled" && !f.v.scheduled_for && !w.scheduled_for)} form="status">Confirm</button></>}>
      <form id="status" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post(`/api/work-orders/${id}/status`, { status: target, note: f.v.note, scheduled_for: f.v.scheduled_for ? new Date(f.v.scheduled_for).toISOString() : null, completion_notes: f.v.completion_notes, actual_cost_cents: target === "completed" && cents !== undefined && Number.isFinite(cents) ? cents : null, work_description: f.v.work_description });
        toast("ok", "Work order updated"); setModal(""); reload(true); }); }}>
        {target === "scheduled" && <Field label="Visit date and time" error={f.fields.scheduled_for}><input type="datetime-local" value={f.v.scheduled_for} onChange={f.set("scheduled_for")} /></Field>}
        {target === "completed" && <><Field label="What was done?" error={f.fields.completion_notes}><textarea value={f.v.completion_notes} onChange={f.set("completion_notes")} required /></Field><Field label="Actual cost (USD)" error={f.fields.actual_cost_cents}><input inputMode="decimal" value={f.v.actual_cost} onChange={f.set("actual_cost")} placeholder={w.estimated_cost_cents ? String(w.estimated_cost_cents / 100) : ""} /></Field>
          <p className="small muted">A manager will verify the work before the request can close. You can attach completion photos afterwards.</p></>}
        <Field label={target === "cancelled" ? "Reason (required)" : "Note (optional)"}><textarea style={{ minHeight: 60 }} value={f.v.note} onChange={f.set("note")} /></Field><FormError message={f.error} /></form></Modal>}
    {modal === "verify" && <VerifyModal wo={w} detail={ver.data ?? undefined} onClose={() => setModal("")} onDone={() => { reload(true); ver.reload(true); }} />}
  </>);
}
