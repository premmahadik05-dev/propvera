import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, fmtDate, fmtDateTime, get, label, post, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Field, FormError, Icon, Modal, Skeleton, useForm, useLoad, useToast } from "./ui";

export function useVerification(id: number | string) {
  return useLoad(() => get<R>(`/api/work-orders/${id}/verification`), [id]);
}

/** Verification decision dialog: approve, send back, or request more information. */
export function VerifyModal({ wo, detail, onClose, onDone }: { wo: R; detail?: R; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const f = useForm({ decision: "approve", note: "", override_reason: "" });
  const [needOverride, setNeedOverride] = useState<string[]>([]);
  const checks: R[] = detail?.checks?.items || [];
  const dec = f.v.decision;
  const send = () => f.run(async () => {
    try {
      await post(`/api/work-orders/${wo.id}/verify`, { decision: dec, note: f.v.note, override_reason: f.v.override_reason });
    } catch (e) {
      if (e instanceof ApiError && e.code === "evidence_required") { setNeedOverride((e as R).required_failed || ["evidence"]); }
      throw e;
    }
    toast("ok", dec === "approve" ? "Work verified" : dec === "reject" ? "Sent back to be fixed" : "More information requested");
    onClose(); onDone();
  });
  const needNote = dec !== "approve";
  return (<Modal title="Verify completed work" narrow onClose={onClose} footer={<><button className="btn" onClick={onClose}>Back</button>
    <button className={`btn ${dec === "reject" ? "danger" : "primary"}`} form="verify" disabled={f.busy || (needNote && f.v.note.trim().length < 5)}>
      {dec === "reject" ? "Send back" : dec === "request_info" ? "Request information" : needOverride.length ? "Approve with override" : "Verify"}</button></>}>
    <form id="verify" className="stack" onSubmit={(e) => { e.preventDefault(); send(); }}>
      {checks.length > 0 && <ul className="vchecks" aria-label="Evidence checks">{checks.map((c) => <li key={c.key} className={c.met ? "met" : c.required ? "req" : "miss"}>
        <span aria-hidden>{c.met ? "✓" : c.required ? "✕" : "○"}</span> {c.label}{c.required && !c.met && <strong> (required by policy)</strong>}<div className="small muted">{c.detail}</div></li>)}</ul>}
      <Field label="Decision"><select value={dec} onChange={f.set("decision")}>
        <option value="approve">Work is satisfactory</option><option value="request_info">I need more information or evidence</option><option value="reject">Needs more work</option></select></Field>
      <Field label={dec === "approve" ? "Verification note (optional)" : dec === "reject" ? "What still needs fixing? (required)" : "What is missing? (required)"}>
        <textarea style={{ minHeight: 60 }} value={f.v.note} onChange={f.set("note")} /></Field>
      {dec === "approve" && needOverride.length > 0 && <Alert kind="warn"><div><strong>Required evidence is missing ({needOverride.join(", ")}).</strong> Request more information, or approve anyway with a reason that will be recorded in the audit log.
        <Field label="Override reason (at least 10 characters)"><textarea style={{ minHeight: 56 }} value={f.v.override_reason} onChange={f.set("override_reason")} /></Field></div></Alert>}
      <FormError message={f.error} /></form></Modal>);
}

export function ReportModal({ wo, existing, onClose, onDone }: { wo: R; existing?: R; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const f = useForm({ performed_by: existing?.performed_by || wo.vendor_name || "", work_performed: existing?.work_performed || wo.completion_notes || "",
    parts_used: existing?.parts_used || "", labor_hours: existing?.labor_hours != null ? String(existing.labor_hours) : "", issue_resolved: existing?.issue_resolved || "yes",
    follow_up_needed: !!existing?.follow_up_needed, follow_up_notes: existing?.follow_up_notes || "" });
  return (<Modal title="Completion report" narrow onClose={onClose} footer={<><button className="btn" onClick={onClose}>Back</button><button className="btn primary" form="report" disabled={f.busy}>Save report</button></>}>
    <form id="report" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => {
      await post(`/api/work-orders/${wo.id}/completion-report`, { ...f.v, labor_hours: f.v.labor_hours === "" ? null : Number(f.v.labor_hours) });
      toast("ok", "Completion report saved"); onClose(); onDone(); }); }}>
      <Field label="Technician or company that did the work" error={f.fields.performed_by}><input value={f.v.performed_by} onChange={f.set("performed_by")} required /></Field>
      <Field label="Work performed" error={f.fields.work_performed}><textarea value={f.v.work_performed} onChange={f.set("work_performed")} required minLength={10} /></Field>
      <Field label="Parts or materials used (optional)"><input value={f.v.parts_used} onChange={f.set("parts_used")} /></Field>
      <div className="form-grid"><Field label="Labor hours (optional)" error={f.fields.labor_hours}><input inputMode="decimal" value={f.v.labor_hours} onChange={f.set("labor_hours")} /></Field>
        <Field label="Is the issue resolved?"><select value={f.v.issue_resolved} onChange={f.set("issue_resolved")}><option value="yes">Yes</option><option value="partially">Partially</option><option value="no">No</option></select></Field></div>
      <label className="check"><input type="checkbox" checked={f.v.follow_up_needed} onChange={f.set("follow_up_needed")} />Follow-up work is needed</label>
      {f.v.follow_up_needed && <Field label="Follow-up details"><textarea style={{ minHeight: 56 }} value={f.v.follow_up_notes} onChange={f.set("follow_up_notes")} /></Field>}
      <FormError message={f.error} /></form></Modal>);
}

function ProvideInfoModal({ wo, onClose, onDone }: { wo: R; onClose: () => void; onDone: () => void }) {
  const toast = useToast(); const f = useForm({ note: "" });
  return (<Modal title="Provide the requested information" narrow onClose={onClose} footer={<><button className="btn" onClick={onClose}>Back</button><button className="btn primary" form="provide" disabled={f.busy || f.v.note.trim().length < 5}>Send</button></>}>
    <form id="provide" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post(`/api/work-orders/${wo.id}/provide-info`, { note: f.v.note }); toast("ok", "Sent to the verifier"); onClose(); onDone(); }); }}>
      <Alert kind="info">{wo.info_request_note}</Alert><p className="small muted">Attach any photos or documents in the Completion evidence card first, then describe what you added.</p>
      <Field label="Your reply"><textarea value={f.v.note} onChange={f.set("note")} /></Field><FormError message={f.error} /></form></Modal>);
}

function ReopenModal({ wo, onClose, onDone }: { wo: R; onClose: () => void; onDone: () => void }) {
  const toast = useToast(); const f = useForm({ reason: "" });
  return (<Modal title="Reopen verified work" narrow onClose={onClose} footer={<><button className="btn" onClick={onClose}>Back</button><button className="btn danger" form="reopen" disabled={f.busy || f.v.reason.trim().length < 10}>Reopen</button></>}>
    <form id="reopen" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post(`/api/work-orders/${wo.id}/reopen`, { reason: f.v.reason }); toast("ok", "Work order reopened"); onClose(); onDone(); }); }}>
      <p className="small muted">The earlier verification stays in the history. The work order returns to in progress.</p>
      <Field label="Why is it being reopened? (at least 10 characters)"><textarea value={f.v.reason} onChange={f.set("reason")} /></Field><FormError message={f.error} /></form></Modal>);
}

export function VerificationPanel({ wo, onChanged }: { wo: R; onChanged: () => void }) {
  const { can } = useAuth();
  const { data, loading, reload } = useVerification(wo.id);
  const [modal, setModal] = useState<"" | "report" | "provide" | "reopen">("");
  const done = () => { reload(true); onChanged(); };
  if (loading && !data) return <div className="card"><div className="card-body"><Skeleton rows={4} /></div></div>;
  if (!data) return null;
  const chk: R = data.checks, cmp: R = data.comparison, rep: R = data.work_order.completion_report || {};
  const hasRep = !!rep.performed_by;
  const ops = can("workorder.manage");
  return (<>
    <div className="card"><div className="card-head"><h2><Icon name="checkCircle" size={16} />Completion verification</h2>
      {wo.status === "verified" && can("workorder.verify") && <button className="btn sm ghost" onClick={() => setModal("reopen")}>Reopen</button>}</div>
      <div className="card-body stack tight">
        {wo.status === "verified" ? <div className="stack tight"><span className="badge green">Verified by a person</span>
          <div className="small">{wo.verified_by_name} on {fmtDateTime(wo.verified_at)}</div>{wo.verification_note && <div className="small muted">{wo.verification_note}</div>}
          {data.snapshot?.override_reason && <Alert kind="warn">Approved with an override: {data.snapshot.override_reason}</Alert>}</div>
          : wo.status === "completed" ? <><span className="badge amber">{wo.info_requested_at ? "More information requested" : "Awaiting human verification"}</span>
            {wo.info_requested_at && <Alert kind="warn"><div><strong>The verifier asked:</strong> {wo.info_request_note}
              {ops && <div><button className="btn sm" style={{ marginTop: ".5rem" }} onClick={() => setModal("provide")}>Provide information</button></div>}</div></Alert>}</>
            : <div className="small muted">Verification happens after the work is marked completed. Completed is not the same as verified.</div>}
        {wo.reopen_count > 0 && <div className="small muted">Reopened {wo.reopen_count} time{wo.reopen_count === 1 ? "" : "s"}.</div>}
        {["in_progress", "completed"].includes(wo.status) && ops && <div><button className="btn sm" onClick={() => setModal("report")}>{hasRep ? "Edit completion report" : "Add completion report"}</button></div>}
        {hasRep && <dl className="kv" style={{ gridTemplateColumns: "120px 1fr" }}><dt>Performed by</dt><dd>{rep.performed_by}</dd><dt>Work</dt><dd style={{ whiteSpace: "pre-wrap" }}>{rep.work_performed}</dd>
          {rep.parts_used && <><dt>Parts</dt><dd>{rep.parts_used}</dd></>}{rep.labor_hours != null && <><dt>Labor</dt><dd>{rep.labor_hours} h</dd></>}
          <dt>Resolved</dt><dd>{label(rep.issue_resolved)}</dd>{rep.follow_up_needed && <><dt>Follow-up</dt><dd>{rep.follow_up_notes || "Needed"}</dd></>}</dl>}</div></div>
    {["completed", "verified"].includes(wo.status) && <div className="card"><div className="card-head"><h2>Evidence checks</h2></div><div className="card-body stack tight">
      <ul className="vchecks">{chk.items.map((c: R) => <li key={c.key} className={c.met ? "met" : c.required ? "req" : "miss"}><span aria-hidden>{c.met ? "✓" : c.required ? "✕" : "○"}</span> {c.label}{c.required && !c.met && <strong> (required by policy)</strong>}<div className="small muted">{c.detail}</div></li>)}</ul>
      {chk.flags.map((x: string) => <div key={x} className="small"><span className="badge amber">Note</span> {x}</div>)}
      <p className="xs muted">{data.limits.join(" ")}</p></div></div>}
    {["completed", "verified"].includes(wo.status) && <div className="card"><div className="card-head"><h2>Original complaint vs. completion</h2></div><div className="card-body stack tight">
      <div className="cmp"><div><div className="small muted">Reported {fmtDate(cmp.complaint.reported_at)}</div><strong>{cmp.complaint.title}</strong><p style={{ whiteSpace: "pre-wrap", margin: ".3rem 0 0" }}>{cmp.complaint.description}</p></div>
        <div><div className="small muted">Completion</div><p style={{ whiteSpace: "pre-wrap", margin: ".3rem 0 0" }}>{cmp.completion.notes || "-"}</p></div></div>
      {cmp.terms_not_mentioned_in_completion.length > 0 && <div className="small"><strong>Words in the complaint that the completion text does not mention:</strong> {cmp.terms_not_mentioned_in_completion.join(", ")}</div>}
      <p className="xs muted">{cmp.note}</p></div></div>}
    {modal === "report" && <ReportModal wo={wo} existing={hasRep ? rep : undefined} onClose={() => setModal("")} onDone={done} />}
    {modal === "provide" && <ProvideInfoModal wo={wo} onClose={() => setModal("")} onDone={done} />}
    {modal === "reopen" && <ReopenModal wo={wo} onClose={() => setModal("")} onDone={done} />}
    <Link to="/verification" className="small" hidden>queue</Link>
  </>);
}
