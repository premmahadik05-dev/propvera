import { useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { dollars, fmtDate, get, label, post, put, qs, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Avatar, Empty, ErrorState, Field, FormError, Icon, Modal, PageHead, Pager, SearchInput, Skeleton, StatCard, StatusBadge, useDebounced, useForm, useLoad, useToast } from "../components/ui";
import { ViewToggle, useView } from "../components/ViewToggle";

function VendorModal({ initial, trades, onClose, onDone }: { initial?: R; trades: string[]; onClose: () => void; onDone: (v: R) => void }) {
  const toast = useToast();
  const f = useForm({ name: initial?.name ?? "", contact_name: initial?.contact_name ?? "", email: initial?.email ?? "", phone: initial?.phone ?? "", service_areas: initial?.service_areas ?? "", availability_notes: initial?.availability_notes ?? "", notes: initial?.notes ?? "", is_active: initial?.is_active ?? true, trades: (initial?.trades ?? []) as string[] });
  const toggle = (t: string) => f.setV((p) => ({ ...p, trades: p.trades.includes(t) ? p.trades.filter((x) => x !== t) : [...p.trades, t] }));
  return (<Modal title={initial ? "Edit vendor" : "Add a vendor"} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" form="vendor" disabled={f.busy}>{f.busy ? "Saving..." : "Save vendor"}</button></>}>
    <form id="vendor" className="form-grid" noValidate onSubmit={(e) => { e.preventDefault(); f.run(async () => { const v = initial ? await put<R>(`/api/vendors/${initial.id}`, f.v) : await post<R>("/api/vendors", f.v); toast("ok", "Vendor saved"); onDone(v); onClose(); }); }}>
      <Field label="Company name" className="full" error={f.fields.name}><input value={f.v.name} onChange={f.set("name")} required /></Field>
      <Field label="Contact person"><input value={f.v.contact_name} onChange={f.set("contact_name")} /></Field><Field label="Phone" error={f.fields.phone}><input value={f.v.phone} onChange={f.set("phone")} /></Field>
      <Field label="Email" className="full" error={f.fields.email}><input type="email" value={f.v.email} onChange={f.set("email")} /></Field>
      <fieldset className="full" style={{ border: "1px solid var(--line)", borderRadius: 8 }}><legend className="label">Trades</legend><div className="row">{trades.map((t) => <label key={t} className="check"><input type="checkbox" checked={f.v.trades.includes(t)} onChange={() => toggle(t)} />{label(t)}</label>)}</div>{f.fields.trades && <span className="err">{f.fields.trades}</span>}</fieldset>
      <Field label="Service areas"><input value={f.v.service_areas} onChange={f.set("service_areas")} /></Field><Field label="Availability notes"><input value={f.v.availability_notes} onChange={f.set("availability_notes")} /></Field>
      <label className="check full"><input type="checkbox" checked={f.v.is_active} onChange={f.set("is_active")} />Active (can be assigned new work)</label>
      <div className="full"><FormError message={f.error} /></div></form></Modal>);
}

export function Vendors() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [q, setQ] = useState(""); const dq = useDebounced(q);
  const [trade, setTrade] = useState(""); const [active, setActive] = useState("");
  const [page, setPage] = useState(1); const [show, setShow] = useState(false);
  const [view, setView] = useView("vendors");
  const meta = useLoad(() => get<R>("/api/meta"), []);
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/vendors${qs({ q: dq, trade, active, page, page_size: 20 })}`), [dq, trade, active, page]);
  return (<>
    <PageHead title="Vendors" sub="Your vendor directory: contractors and service companies, their trades, contacts and assignments." actions={can("vendor.write") && <button className="btn primary" onClick={() => setShow(true)}><Icon name="plus" size={16} />Add vendor</button>} />
    <div className="card"><div className="filters"><Field label="Search" className="wide"><SearchInput value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Company, contact or area" /></Field>
      <Field label="Trade"><select value={trade} onChange={(e) => { setTrade(e.target.value); setPage(1); }}><option value="">All</option>{(meta.data?.trades || []).map((t: string) => <option key={t} value={t}>{label(t)}</option>)}</select></Field>
      <Field label="Status"><select value={active} onChange={(e) => { setActive(e.target.value); setPage(1); }}><option value="">All</option><option value="true">Active</option><option value="false">Inactive</option></select></Field><div style={{ paddingBottom: ".2rem" }}><ViewToggle view={view} setView={setView} /></div></div>
      {error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton /> : data && (!data.items.length ? <Empty icon="truck" title={dq || trade || active ? "No matching vendors" : "No vendors yet"} action={!dq && can("vendor.write") ? <button className="btn primary" onClick={() => setShow(true)}>Add a vendor</button> : undefined} /> :
        view === "cards" ? <div className="card-grid">{data.items.map((v: R) => <Link key={v.id} to={`/vendors/${v.id}`} className="tile vendor-tile">
          <div className="row" style={{ flexWrap: "nowrap", alignItems: "flex-start" }}><Avatar name={v.name} size="lg" tone="gold" /><div className="grow"><h3 style={{ fontSize: "1rem" }}>{v.name}</h3><div className="small muted">{v.contact_name || "No contact person"}</div></div><StatusBadge status={v.is_active ? "active" : "former"} /></div>
          <div>{v.trades.length ? v.trades.map((t: string) => <span key={t} className="chip">{label(t)}</span>) : <span className="small muted">No trades listed</span>}</div>
          <div className="contact"><span><Icon name="phone" size={14} />{v.phone || "No phone"}</span><span><Icon name="mail" size={14} />{v.email || "No email"}</span>{v.service_areas && <span><Icon name="pin" size={14} />{v.service_areas}</span>}</div></Link>)}</div> :
        <div className="table-wrap"><table className="stack-table"><thead><tr><th>Vendor</th><th>Trades</th><th>Contact</th><th>Status</th></tr></thead><tbody>{data.items.map((v: R) => <tr key={v.id} className="clickable" onClick={() => nav(`/vendors/${v.id}`)}>
          <td data-label="Vendor"><span className="title">{v.name}</span></td><td data-label="Trades">{v.trades.map((t: string) => <span key={t} className="chip">{label(t)}</span>)}</td><td data-label="Contact" className="muted">{v.contact_name || v.phone || "-"}</td><td data-label="Status"><StatusBadge status={v.is_active ? "active" : "former"} /></td></tr>)}</tbody></table></div>)}
      {data && <Pager page={page} pageSize={20} total={data.total} onPage={setPage} />}</div>
    {show && <VendorModal trades={meta.data?.trades || []} onClose={() => setShow(false)} onDone={(v) => nav(`/vendors/${v.id}`)} />}</>);
}

export function VendorDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const toast = useToast();
  const meta = useLoad(() => get<R>("/api/meta"), []);
  const { data: v, error, loading, reload } = useLoad(() => get<R>(`/api/vendors/${id}`), [id]);
  const [edit, setEdit] = useState(false);
  if (error) return <div className="card"><ErrorState error={error} retry={reload} /></div>;
  if (loading && !v) return <div className="card"><Skeleton rows={5} /></div>;
  if (!v) return null;
  const s = v.stats;
  return (<>
    <PageHead crumbs={[{ to: "/vendors", label: "Vendors" }, { label: v.name }]} title={v.name} sub={<span className="row"><StatusBadge status={v.is_active ? "active" : "former"} />{v.archived_at && <StatusBadge status="archived" />}{v.trades.map((t: string) => <span key={t} className="chip">{label(t)}</span>)}</span>}
      actions={can("vendor.write") && <><button className="btn" onClick={() => setEdit(true)}>Edit</button>{v.archived_at ? <button className="btn" onClick={async () => { await post(`/api/vendors/${id}/restore`); reload(true); }}>Restore</button> : <button className="btn" onClick={async () => { try { await post(`/api/vendors/${id}/archive`); toast("ok", "Vendor archived"); reload(true); } catch (e) { toast("error", (e as Error).message); } }}>Archive</button>}</>} />
    <Alert kind="info">Performance figures below come only from work orders recorded in Propvera. Nothing is rated or estimated.</Alert>
    <div className="grid cols-4" style={{ margin: "1.1rem 0" }}><StatCard label="Work orders" value={s.total_work_orders} icon="wrench" /><StatCard label="Active now" value={s.active_work_orders} icon="activity" />
      <StatCard label="Completed" value={s.completed_work_orders} icon="checkCircle" tone="good" meta={`${s.verified_work_orders} verified`} /><StatCard label="Avg. time to complete" value={s.avg_hours_to_complete == null ? "-" : `${s.avg_hours_to_complete} h`} icon="clock" /></div>
    <div className="grid side"><div className="card"><div className="card-head"><h2>Work orders</h2><span className="muted small">Actual spend {dollars(s.total_actual_spend_cents)}</span></div>{!v.work_orders.length ? <Empty title="No work orders yet" /> :
      <div className="table-wrap"><table><tbody>{v.work_orders.map((w: R) => <tr key={w.id}><td><Link to={`/work-orders/${w.id}`}>#{w.id} {w.request_title}</Link><div className="small muted">{w.property_name}, {w.unit_number}</div></td><td><StatusBadge status={w.status} /></td><td>{dollars(w.actual_cost_cents ?? w.estimated_cost_cents)}</td><td className="muted">{fmtDate(w.created_at)}</td></tr>)}</tbody></table></div>}</div>
      <div className="card"><div className="card-head"><h2>Contact</h2></div><div className="card-body"><dl className="kv" style={{ gridTemplateColumns: "100px 1fr" }}><dt>Contact</dt><dd>{v.contact_name || "-"}</dd><dt>Phone</dt><dd>{v.phone || "-"}</dd><dt>Email</dt><dd>{v.email || "-"}</dd><dt>Areas</dt><dd>{v.service_areas || "-"}</dd><dt>Availability</dt><dd>{v.availability_notes || "-"}</dd></dl></div></div></div>
    {edit && <VendorModal initial={v} trades={meta.data?.trades || []} onClose={() => setEdit(false)} onDone={() => reload(true)} />}</>);
}
