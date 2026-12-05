import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { fmtDate, get, post, put, qs, type R } from "../api";
import { useAuth } from "../auth";
import RequestTable from "../components/RequestTable";
import { Alert, Empty, ErrorState, Field, FormError, Icon, Modal, PageHead, Pager, SearchInput, Skeleton, StatusBadge, useDebounced, useForm, useLoad, useToast } from "../components/ui";

function TenantModal({ initial, onClose, onDone }: { initial?: R; onClose: () => void; onDone: (t: R) => void }) {
  const toast = useToast();
  const f = useForm({ full_name: initial?.full_name ?? "", email: initial?.email === "hidden" ? "" : initial?.email ?? "", phone: initial?.phone === "hidden" ? "" : initial?.phone ?? "", property_id: String(initial?.property_id ?? ""), unit_id: String(initial?.unit_id ?? ""), status: initial?.status ?? "active" });
  const props = useLoad(() => get<R>("/api/properties?page_size=200"), []);
  const units = useLoad(() => f.v.property_id ? get<R>(`/api/units?property_id=${f.v.property_id}&page_size=200`) : Promise.resolve({ items: [] } as R), [f.v.property_id]);
  return (<Modal title={initial ? "Edit tenant" : "Add a tenant"} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" form="tenant" disabled={f.busy}>{f.busy ? "Saving..." : "Save tenant"}</button></>}>
    <form id="tenant" className="form-grid" noValidate onSubmit={(e) => { e.preventDefault(); f.run(async () => { const body = { full_name: f.v.full_name, email: f.v.email, phone: f.v.phone, unit_id: f.v.unit_id ? Number(f.v.unit_id) : null, status: f.v.status };
      const t = initial ? await put<R>(`/api/tenants/${initial.id}`, body) : await post<R>("/api/tenants", body); toast("ok", "Tenant saved"); onDone(t); onClose(); }); }}>
      <Field label="Full name" className="full" error={f.fields.full_name}><input value={f.v.full_name} onChange={f.set("full_name")} required /></Field>
      <Field label="Email" error={f.fields.email}><input type="email" value={f.v.email} onChange={f.set("email")} /></Field><Field label="Phone" error={f.fields.phone}><input value={f.v.phone} onChange={f.set("phone")} /></Field>
      <Field label="Property"><select value={f.v.property_id} onChange={(e) => f.setV((p) => ({ ...p, property_id: e.target.value, unit_id: "" }))}><option value="">No unit yet</option>{props.data?.items.map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
      <Field label="Unit" error={f.fields.unit_id}><select value={f.v.unit_id} onChange={f.set("unit_id")} disabled={!f.v.property_id}><option value="">Choose a unit</option>{units.data?.items.map((u: R) => <option key={u.id} value={u.id}>{u.unit_number}</option>)}</select></Field>
      <Field label="Tenancy"><select value={f.v.status} onChange={f.set("status")}><option value="active">Active</option><option value="pending">Pending move-in</option><option value="former">Former</option></select></Field>
      <div className="full"><FormError message={f.error} /></div></form></Modal>);
}

export function Tenants() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [q, setQ] = useState(""); const dq = useDebounced(q);
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [show, setShow] = useState(false);
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/tenants${qs({ q: dq, status, page, page_size: 20 })}`), [dq, status, page]);
  return (<>
    <PageHead title="Tenants" sub="People who live in your units." actions={can("tenant.write") && <button className="btn primary" onClick={() => setShow(true)}><Icon name="plus" size={16} />Add tenant</button>} />
    <div className="card"><div className="filters"><Field label="Search" className="wide"><SearchInput value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Name, unit or property" /></Field>
      <Field label="Tenancy"><select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All</option><option value="active">Active</option><option value="pending">Pending</option><option value="former">Former</option></select></Field></div>
      {error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton /> : data && (!data.items.length ? <Empty title={dq || status ? "No matching tenants" : "No tenants yet"} action={!dq && can("tenant.write") ? <button className="btn primary" onClick={() => setShow(true)}>Add a tenant</button> : undefined} /> :
        <div className="table-wrap"><table className="stack-table"><thead><tr><th>Name</th><th>Unit</th><th>Tenancy</th><th>Contact</th></tr></thead><tbody>{data.items.map((t: R) => <tr key={t.id} className="clickable" onClick={() => nav(`/tenants/${t.id}`)}>
          <td data-label="Name"><span className="title">{t.full_name}</span></td><td data-label="Unit">{t.property_name ? `${t.property_name}, ${t.unit_number}` : "-"}</td><td data-label="Tenancy"><StatusBadge status={t.status} /></td>
          <td data-label="Contact" className="muted">{t.contact_hidden ? "Hidden for your role" : t.email || t.phone || "-"}</td></tr>)}</tbody></table></div>)}
      {data && <Pager page={page} pageSize={20} total={data.total} onPage={setPage} />}</div>
    {show && <TenantModal onClose={() => setShow(false)} onDone={(t) => nav(`/tenants/${t.id}`)} />}</>);
}

export function TenantDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const toast = useToast();
  const { data: t, error, loading, reload } = useLoad(() => get<R>(`/api/tenants/${id}`), [id]);
  const [edit, setEdit] = useState(false);
  if (error) return <div className="card"><ErrorState error={error} retry={reload} /></div>;
  if (loading && !t) return <div className="card"><Skeleton rows={5} /></div>;
  if (!t) return null;
  return (<>
    <PageHead crumbs={[{ to: "/tenants", label: "Tenants" }, { label: t.full_name }]} title={t.full_name} sub={<span className="row"><StatusBadge status={t.status} />{t.archived_at && <StatusBadge status="archived" />}</span>}
      actions={can("tenant.write") && <><button className="btn" onClick={() => setEdit(true)}>Edit</button>{t.archived_at ? <button className="btn" onClick={async () => { await post(`/api/tenants/${id}/restore`); reload(true); }}>Restore</button> : <button className="btn" onClick={async () => { await post(`/api/tenants/${id}/archive`); toast("ok", "Tenant archived as a former tenant"); reload(true); }}>Archive</button>}</>} />
    {can("tenant.write") && !t.archived_at && <ResidentAccess tenantId={Number(id)} email={t.email} />}
    {t.contact_hidden && <div style={{ marginBottom: "1rem" }}><Alert kind="info">Contact details are hidden for your role.</Alert></div>}
    <div className="grid side"><div className="card"><div className="card-head"><h2>Requests</h2></div><RequestTable rows={t.requests} /></div>
      <div className="stack"><div className="card"><div className="card-head"><h2>Details</h2></div><div className="card-body"><dl className="kv" style={{ gridTemplateColumns: "90px 1fr" }}><dt>Unit</dt><dd>{t.unit_id ? <Link to={`/units/${t.unit_id}`}>{t.property_name}, {t.unit_number}</Link> : "-"}</dd><dt>Email</dt><dd>{t.email || "-"}</dd><dt>Phone</dt><dd>{t.phone || "-"}</dd><dt>Added</dt><dd>{fmtDate(t.created_at)}</dd></dl></div></div>
        {can("comms.draft") && <div className="card"><div className="card-head"><h2>Messages</h2></div>{!t.communications.length ? <Empty title="No messages" /> : t.communications.map((c: R) => <Link key={c.id} className="notif" to="/communications" style={{ textDecoration: "none" }}><div className="row between"><strong>{c.subject}</strong><StatusBadge status={c.status} /></div></Link>)}</div>}</div></div>
    {edit && <TenantModal initial={t} onClose={() => setEdit(false)} onDone={() => reload(true)} />}</>);
}


function ResidentAccess({ tenantId, email }: { tenantId: number; email: string }) {
  const toast = useToast(); const [link, setLink] = useState("");
  const { data, reload } = useLoad(() => get<R>(`/api/tenants/${tenantId}/resident-access`), [tenantId]);
  if (!data) return null;
  const invite = async () => { try { const r = await post<R>(`/api/tenants/${tenantId}/resident-invite`); setLink(location.origin + r.invite_path); reload(true); } catch (e) { toast("error", (e as Error).message); } };
  const revoke = async () => { await post(`/api/tenants/${tenantId}/resident-access/revoke`); setLink(""); toast("ok", "Portal access removed"); reload(true); };
  return (<div className="card" style={{ marginBottom: "1rem" }}><div className="card-head"><h2>Resident portal</h2></div><div className="card-body stack tight">
    <p className="small" style={{ margin: 0 }}>{data.has_account ? (data.active ? "This resident has an active portal account." : "Portal access has been removed.") : data.pending_invite ? "An invitation is waiting to be used." : email ? "Not invited yet." : "Add an email address to invite this tenant."}</p>
    <div className="row">{!data.has_account && email && <button className="btn sm" onClick={invite}>{data.pending_invite ? "Create a new invitation link" : "Create invitation link"}</button>}{(data.has_account || data.pending_invite) && <button className="btn sm ghost" onClick={revoke}>Remove portal access</button>}</div>
    {link && <div className="small"><strong>Send this link to the resident yourself</strong> (Propvera does not email it; it works once for 7 days):<div style={{ wordBreak: "break-all" }}><code>{link}</code></div></div>}</div></div>);
}
