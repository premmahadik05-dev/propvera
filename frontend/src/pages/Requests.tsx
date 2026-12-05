import { IntakeAssist } from "../components/IntakeAssist";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { get, post, qs, upload, type R } from "../api";
import { useAuth } from "../auth";
import RequestTable from "../components/RequestTable";
import { Alert, ErrorState, Field, FormError, Icon, Modal, PageHead, Pager, SearchInput, Skeleton, useDebounced, useForm, useLoad, useToast } from "../components/ui";

const QUICK: [string, string, string][] = [["All requests", "", ""], ["Needs review", "status", "new,under_review"], ["Emergency", "priority", "emergency"], ["In progress", "status", "in_progress"], ["Waiting for approval", "status", "waiting_for_approval"], ["Completed", "status", "completed"], ["Overdue", "overdue", "true"]];
const STATUSES = ["new", "under_review", "approved", "waiting_for_approval", "assigned", "scheduled", "in_progress", "waiting_for_parts", "completed", "verified", "closed", "cancelled"];

export function NewRequestModal({ onClose, presetUnit }: { onClose: () => void; presetUnit?: { property_id?: number; unit_id?: number } }) {
  const nav = useNavigate();
  const toast = useToast();
  const f = useForm({ property_id: String(presetUnit?.property_id ?? ""), unit_id: String(presetUnit?.unit_id ?? ""), tenant_id: "", title: "", description: "", source: "phone", entry_permission: false });
  const props = useLoad(() => get<R>("/api/properties?page_size=200"), []);
  const units = useLoad(() => f.v.property_id ? get<R>(`/api/units?property_id=${f.v.property_id}&page_size=200`) : Promise.resolve({ items: [] } as R), [f.v.property_id]);
  const tenants = useLoad(() => f.v.unit_id ? get<R>(`/api/tenants?unit_id=${f.v.unit_id}&page_size=50`) : Promise.resolve({ items: [] } as R), [f.v.unit_id]);
  const [photo, setPhoto] = useState<File | null>(null); const [attach, setAttach] = useState(true);
  const submit = (e: React.FormEvent) => { e.preventDefault();
    f.run(async () => { const r = await post<R>("/api/requests", { unit_id: Number(f.v.unit_id), tenant_id: f.v.tenant_id ? Number(f.v.tenant_id) : null, title: f.v.title, description: f.v.description, source: f.v.source, entry_permission: f.v.entry_permission });
      if (photo && attach) { try { const fm = new FormData(); fm.append("file", photo); fm.append("entity_type", "request"); fm.append("entity_id", String(r.id)); await upload("/api/attachments", fm); } catch { toast("error", "Request logged, but the photo could not be attached"); } }
      toast("ok", "Request logged"); onClose(); nav(`/requests/${r.id}`); }); };
  return (<Modal title="Log a maintenance request" onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" form="new-req" disabled={f.busy}>{f.busy ? "Saving..." : "Log request"}</button></>}>
    <form id="new-req" className="form-grid" onSubmit={submit} noValidate>
      <Field label="Property"><select value={f.v.property_id} onChange={(e) => f.setV((p) => ({ ...p, property_id: e.target.value, unit_id: "", tenant_id: "" }))} required><option value="">Choose a property</option>{props.data?.items.map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
      <Field label="Unit" error={f.fields.unit_id}><select value={f.v.unit_id} onChange={(e) => f.setV((p) => ({ ...p, unit_id: e.target.value, tenant_id: "" }))} disabled={!f.v.property_id} required><option value="">Choose a unit</option>{units.data?.items.map((u: R) => <option key={u.id} value={u.id}>{u.unit_number}</option>)}</select></Field>
      <IntakeAssist unitId={f.v.unit_id} onDraft={(d, file) => { f.setV((p) => ({ ...p, title: d.title.slice(0, 200), description: d.description })); setPhoto(file); }} />
      {photo && <label className="check full"><input type="checkbox" checked={attach} onChange={(e) => setAttach(e.target.checked)} />Attach the photo to this request</label>}
      <Field label="Tenant" hint="Optional. Only tenants registered to the unit."><select value={f.v.tenant_id} onChange={f.set("tenant_id")} disabled={!f.v.unit_id}><option value="">No tenant / unknown</option>{tenants.data?.items.map((t: R) => <option key={t.id} value={t.id}>{t.full_name}</option>)}</select></Field>
      <Field label="How was it reported?"><select value={f.v.source} onChange={f.set("source")}>{["phone", "email", "portal", "staff", "walk_in"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</select></Field>
      <Field label="Short title" className="full" error={f.fields.title}><input value={f.v.title} onChange={f.set("title")} maxLength={200} placeholder="e.g. Kitchen sink leaking" required /></Field>
      <Field label="What is happening?" className="full" error={f.fields.description} hint="Include where, since when, and anything about safety or access."><textarea value={f.v.description} onChange={f.set("description")} required /></Field>
      <label className="check full"><input type="checkbox" checked={f.v.entry_permission} onChange={f.set("entry_permission")} />Tenant gave permission to enter if they are not home</label>
      <div className="full"><FormError message={f.error} /></div>
    </form></Modal>);
}

export default function Requests() {
  const { can } = useAuth();
  const [sp, setSp] = useSearchParams();
  const [show, setShow] = useState(false);
  const get1 = (k: string) => sp.get(k) || "";
  const [q, setQ] = useState(get1("q"));
  const dq = useDebounced(q);
  const page = Number(sp.get("page") || 1);
  const params = { q: dq, status: get1("status"), priority: get1("priority"), category: get1("category"), property_id: get1("property_id"), overdue: get1("overdue") === "true", sort: get1("sort") || "newest", page };
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); if (k !== "page") n.delete("page"); setSp(n, { replace: true }); };
  const props = useLoad(() => get<R>("/api/properties?page_size=200"), []);
  const meta = useLoad(() => get<R>("/api/meta"), []);
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/requests${qs({ ...params, page_size: 20 })}`), [dq, sp.toString()]);
  const active = ["status", "priority", "category", "property_id", "overdue"].some((k) => sp.get(k)) || dq;
  return (<>
    <PageHead title="Requests" sub="Your maintenance inbox: every request from first report to closed. AI suggestions are labelled and always need a person's approval." actions={can("request.write") && <button className="btn primary" onClick={() => setShow(true)}><Icon name="plus" size={16} />Log request</button>} />
    <div className="chips" role="group" aria-label="Quick filters" style={{ marginBottom: "1rem" }}>
      {QUICK.map(([l, k, v]) => { const on = k ? get1(k) === v : !["status", "overdue", "priority"].some((x) => sp.get(x));
        return <button key={l} type="button" className="chip-btn" aria-pressed={on} onClick={() => { const n = new URLSearchParams(sp); ["status", "overdue", "priority", "page"].forEach((x) => n.delete(x)); if (k) n.set(k, v); setSp(n, { replace: true }); }}>{l}</button>; })}
    </div>
    <div className="card">
      <div className="filters" role="search">
        <Field label="Search" className="wide"><SearchInput value={q} onChange={(e) => { setQ(e.target.value); set("page", ""); }} placeholder="Title, description, tenant, unit or #id" /></Field>
        <Field label="Status"><select value={get1("status")} onChange={(e) => set("status", e.target.value)}><option value="">All</option><option value="new,under_review">needs review (new or under review)</option>{STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}</select></Field>
        <Field label="Priority"><select value={get1("priority")} onChange={(e) => set("priority", e.target.value)}><option value="">All</option>{["emergency", "high", "normal", "low"].map((s) => <option key={s}>{s}</option>)}</select></Field>
        <Field label="Category"><select value={get1("category")} onChange={(e) => set("category", e.target.value)}><option value="">All</option>{(meta.data?.categories || []).map((s: string) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}</select></Field>
        <Field label="Property"><select value={get1("property_id")} onChange={(e) => set("property_id", e.target.value)}><option value="">All</option>{props.data?.items.map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
        <Field label="Sort"><select value={get1("sort") || "newest"} onChange={(e) => set("sort", e.target.value)}><option value="newest">Newest</option><option value="oldest">Oldest</option><option value="priority">Priority</option><option value="due">Due date</option></select></Field>
        <label className="check" style={{ paddingBottom: ".5rem" }}><input type="checkbox" checked={get1("overdue") === "true"} onChange={(e) => set("overdue", e.target.checked ? "true" : "")} />Overdue only</label>
        {active && <button className="btn ghost" onClick={() => { setQ(""); setSp({}, { replace: true }); }}>Clear filters</button>}
      </div>
      {error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton rows={6} /> : data && (<>
        {!data.items.length && !active ? <div className="empty"><div className="empty-icon"><Icon name="inbox" size={22} /></div><div className="big">No requests yet</div><p>Log the first request when a tenant reports an issue.</p>{can("request.write") && <button className="btn primary" onClick={() => setShow(true)}>Log request</button>}</div> : <RequestTable rows={data.items} />}
        <Pager page={page} pageSize={20} total={data.total} onPage={(p) => set("page", String(p))} /></>)}
    </div>
    {show && <NewRequestModal onClose={() => setShow(false)} />}
    {!can("request.write") && <div style={{ marginTop: "1rem" }}><Alert kind="info">Your role ({"read-only"}) can view requests but not log or change them.</Alert></div>}
  </>);
}
