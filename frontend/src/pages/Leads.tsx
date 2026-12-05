import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ago, fmtDateTime, get, patch, qs, type R } from "../api";
import { Empty, ErrorState, Field, PageHead, Pager, SearchInput, Skeleton, useDebounced, useLoad, useToast } from "../components/ui";

export const LEAD_STATUSES = ["new", "contacted", "qualified", "closed"] as const;
const LABEL: Record<string, string> = { new: "New", contacted: "Contacted", qualified: "Qualified", closed: "Closed" };
const TONE: Record<string, string> = { new: "gold", contacted: "blue", qualified: "green", closed: "grey" };
const LeadBadge = ({ s }: { s: string }) => <span className={`badge ${TONE[s] || "grey"}`}>{LABEL[s] || s}</span>;

/** Demo requests from the public website. Platform-level data: only the platform administrator (see server rules) can open this. */
export function Leads() {
  const nav = useNavigate();
  const [q, setQ] = useState(""); const dq = useDebounced(q);
  const [status, setStatus] = useState(""); const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/leads${qs({ q: dq, status, page, per_page: 25 })}`), [dq, status, page]);
  return (<>
    <PageHead title="Demo requests" sub="People who asked for a demo through the website. Visible only to the platform administrator." />
    <div className="card">
      <div className="filters">
        <Field label="Search" className="wide"><SearchInput value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Name, email, company or message" /></Field>
        <Field label="Status"><select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All ({data ? Object.values<number>(data.counts).reduce((a, b) => a + b, 0) : "…"})</option>
          {LEAD_STATUSES.map((s) => <option key={s} value={s}>{LABEL[s]}{data ? ` (${data.counts[s]})` : ""}</option>)}</select></Field>
      </div>
      {error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton /> : data && (!data.items.length
        ? <Empty icon="inbox" title={dq || status ? "No matching demo requests" : "No demo requests yet"}>{dq || status ? "Try a different search or status." : "Requests sent from the website form will appear here."}</Empty>
        : <><div className="table-wrap"><table className="stack-table"><thead><tr><th>Contact</th><th>Company</th><th>Properties</th><th>Status</th><th>Received</th></tr></thead>
          <tbody>{data.items.map((l: R) => (<tr key={l.id} className="clickable" onClick={() => nav(`/leads/${l.id}`)}>
            <td data-label="Contact"><Link className="title" to={`/leads/${l.id}`} onClick={(e) => e.stopPropagation()}>{l.name}</Link><div className="small muted" style={{ overflowWrap: "anywhere" }}>{l.email}</div></td>
            <td data-label="Company">{l.company}{l.job_title && <div className="small muted">{l.job_title}</div>}</td>
            <td data-label="Properties">{l.property_count ?? "-"}</td>
            <td data-label="Status"><LeadBadge s={l.status} /></td>
            <td data-label="Received" className="nowrap" title={fmtDateTime(l.created_at)}>{ago(l.created_at)}</td></tr>))}</tbody></table></div>
          <Pager page={page} pageSize={25} total={data.total} onPage={setPage} /></>)}
    </div></>);
}

export function LeadDetail() {
  const { id } = useParams();
  const toast = useToast();
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/leads/${id}`), [id]);
  const [notes, setNotes] = useState(""); const [saving, setSaving] = useState(false); const [err, setErr] = useState("");
  const lock = useRef(false);
  useEffect(() => { if (data) setNotes(data.internal_notes || ""); }, [data?.id, data?.updated_at]);
  const save = async (body: R) => {
    if (lock.current) return; lock.current = true; setSaving(true); setErr("");
    try { await patch(`/api/leads/${id}`, body); toast("ok", "Saved"); await reload(true); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not save"); }
    finally { lock.current = false; setSaving(false); }
  };
  if (error) return <ErrorState error={error} retry={reload} />;
  if (loading && !data) return <Skeleton />;
  if (!data) return null;
  return (<>
    <PageHead crumbs={[{ to: "/leads", label: "Demo requests" }, { label: data.name }]} title={data.name} sub={<>{data.job_title ? `${data.job_title} at ` : ""}{data.company}</>} actions={<LeadBadge s={data.status} />} />
    <div className="grid side">
      <div className="card"><div className="card-body stack">
        <dl className="kv">
          <dt>Email</dt><dd><a href={`mailto:${data.email}`} style={{ overflowWrap: "anywhere" }}>{data.email}</a></dd>
          <dt>Company</dt><dd>{data.company}</dd>
          <dt>Job title</dt><dd>{data.job_title || "-"}</dd>
          <dt>Properties</dt><dd>{data.property_count ?? "-"}</dd>
          <dt>Received</dt><dd>{fmtDateTime(data.created_at)}</dd>
        </dl>
        <div><div className="label">Message</div><p style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", margin: ".3rem 0 0" }}>{data.message}</p></div>
      </div></div>
      <div className="card"><div className="card-body stack">
        <Field label="Status"><select value={data.status} disabled={saving} onChange={(e) => save({ status: e.target.value })}>{LEAD_STATUSES.map((s) => <option key={s} value={s}>{LABEL[s]}</option>)}</select></Field>
        <Field label="Internal notes" hint="Only visible here. Never shown to the visitor."><textarea rows={6} value={notes} maxLength={5000} onChange={(e) => setNotes(e.target.value)} /></Field>
        {err && <div className="alert error" role="alert">{err}</div>}
        <div className="row"><button className="btn primary" disabled={saving || notes === (data.internal_notes || "")} onClick={() => save({ internal_notes: notes })}>{saving ? "Saving…" : "Save notes"}</button>
          <span className="small muted">Last updated {ago(data.updated_at)}</span></div>
      </div></div>
    </div></>);
}
