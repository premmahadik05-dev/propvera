import { useState } from "react";
import { Link } from "react-router-dom";
import { ago, del, get, post, put, qs, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Confirm, Empty, ErrorState, Field, FormError, PageHead, Pager, Skeleton, StatusBadge, useForm, useLoad, useToast } from "../components/ui";

export default function Communications() {
  const { can } = useAuth();
  const toast = useToast();
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<R | null>(null);
  const [discard, setDiscard] = useState<R | null>(null);
  const meta = useLoad(() => get<R>("/api/meta"), []);
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/communications${qs({ status, page, page_size: 15 })}`), [status, page]);
  const f = useForm({ subject: "", body: "", to_email: "" });
  const emailOn = !!meta.data?.email_configured;
  const select = (c: R) => { setOpen(c); f.setV({ subject: c.subject, body: c.body, to_email: c.to_email || "" }); f.setError(""); };
  async function step(path: string, msg: string) { try { const c = await post<R>(path); toast("ok", msg); setOpen(c); reload(true); } catch (e) { toast("error", (e as Error).message); reload(true); } }
  return (<>
    <PageHead title="Communications" sub="Draft, review and approve messages to tenants and vendors. Nothing is sent without a person approving it." />
    <Alert kind={emailOn ? "info" : "warn"}>{emailOn ? "Email sending is configured. Approved messages are sent only when you click Send." : "Email sending is not configured on this server. Approve a message, copy it into your own email, then mark it as sent manually. See the README to configure SMTP."}</Alert>
    <div className="tabs" role="tablist" style={{ marginTop: "1rem" }}>{["", "draft", "approved", "sent", "copied", "failed"].map((s) => <button key={s} role="tab" aria-selected={status === s} className="tab" onClick={() => { setStatus(s); setPage(1); }}>{s ? s[0].toUpperCase() + s.slice(1) : "All"}</button>)}</div>
    <div className="grid side">
      <div className="card">{error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton /> : data && (!data.items.length ? <Empty title="No messages here">Draft one from a request using "Draft message".</Empty> :
        <div>{data.items.map((c: R) => <button key={c.id} className="notif" style={{ width: "100%", textAlign: "left", border: 0, borderBottom: "1px solid var(--line)", background: open?.id === c.id ? "var(--surface-2)" : undefined, cursor: "pointer", font: "inherit" }} onClick={() => select(c)}>
          <div className="row between"><strong>{c.subject}</strong><StatusBadge status={c.status} /></div><div className="small muted">To {c.recipient_type}{c.to_email ? ` (${c.to_email})` : ""} · {c.source === "ai" ? "AI draft" : "template draft"} · {ago(c.created_at)}</div></button>)}</div>)}
        {data && <Pager page={page} pageSize={15} total={data.total} onPage={setPage} />}</div>
      <div className="card">{!open ? <Empty title="Select a message" /> : <div className="card-body stack">
        <div className="row between"><h2>{open.status === "draft" ? "Edit draft" : "Message"}</h2><StatusBadge status={open.status} /></div>
        <div className="small muted">{open.source === "ai" ? "Written by AI. Check every fact before sending." : "Created from a template (not AI)."} {open.request_id && <Link to={`/requests/${open.request_id}`}>Open request</Link>}</div>
        {open.error && <Alert kind="error">{open.error}</Alert>}
        <Field label="To (email)" error={f.fields.to_email}><input type="email" value={f.v.to_email} onChange={f.set("to_email")} disabled={open.status !== "draft"} /></Field>
        <Field label="Subject" error={f.fields.subject}><input value={f.v.subject} onChange={f.set("subject")} disabled={open.status !== "draft"} /></Field>
        <Field label="Message" error={f.fields.body}><textarea value={f.v.body} onChange={f.set("body")} disabled={open.status !== "draft"} style={{ minHeight: 200 }} /></Field>
        <FormError message={f.error} />
        {open.approved_by_name && <div className="small muted">Approved by {open.approved_by_name} {ago(open.approved_at)}{open.sent_at && ` · ${open.delivery_method === "smtp" ? "emailed" : "marked as sent manually"} ${ago(open.sent_at)}`}</div>}
        <div className="row">
          {open.status === "draft" && can("comms.draft") && <button className="btn" disabled={f.busy} onClick={() => f.run(async () => { const c = await put<R>(`/api/communications/${open.id}`, f.v); toast("ok", "Draft saved"); setOpen(c); reload(true); })}>Save changes</button>}
          {["draft", "failed"].includes(open.status) && can("comms.send") && <button className="btn primary" onClick={() => step(`/api/communications/${open.id}/approve`, "Approved")}>Approve</button>}
          {open.status === "approved" && can("comms.send") && <>{emailOn && <button className="btn primary" onClick={() => step(`/api/communications/${open.id}/send`, "Email sent")}>Send email</button>}
            <button className="btn" onClick={async () => { await navigator.clipboard?.writeText(`${open.subject}\n\n${open.body}`).catch(() => {}); toast("info", "Copied to clipboard"); }}>Copy text</button>
            <button className="btn" onClick={() => step(`/api/communications/${open.id}/mark-copied`, "Marked as sent manually")}>Mark as sent manually</button></>}
          {["draft", "failed"].includes(open.status) && can("comms.draft") && <button className="btn ghost" onClick={() => setDiscard(open)}>Discard</button>}</div>
        {open.status === "draft" && !can("comms.send") && <div className="small muted">A property manager or above must approve this draft.</div>}</div>}</div></div>
    {discard && <Confirm title="Discard this draft?" danger confirmLabel="Discard" onClose={() => setDiscard(null)} onConfirm={async () => { try { await del(`/api/communications/${discard.id}`); toast("ok", "Draft discarded"); setOpen(null); reload(true); } catch (e) { toast("error", (e as Error).message); } setDiscard(null); }}><p>The draft will be deleted. Sent messages are never deleted.</p></Confirm>}
  </>);
}
