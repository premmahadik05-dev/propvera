import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { get, label, post, put, qs, type R } from "../api";
import { useAuth } from "../auth";
import Attachments from "../components/Attachments";
import HistorySummary from "../components/HistorySummary";
import RequestTable from "../components/RequestTable";
import { Alert, Confirm, Empty, ErrorState, Field, FormError, Icon, Modal, PageHead, Pager, SearchInput, Skeleton, StatCard, StatusBadge, useDebounced, useForm, useLoad, useToast } from "../components/ui";
import { PropertyThumb } from "../components/brand";
import { ViewToggle, useView } from "../components/ViewToggle";
import { NewRequestModal } from "./Requests";

const TYPES = ["apartment_building", "single_family", "townhome", "duplex", "condo", "mixed_use", "other"];

function PropertyModal({ initial, onClose, onDone }: { initial?: R; onClose: () => void; onDone: (p: R) => void }) {
  const toast = useToast();
  const f = useForm({ name: initial?.name ?? "", property_type: initial?.property_type ?? "apartment_building", address_line1: initial?.address_line1 ?? "", city: initial?.city ?? "", region: initial?.region ?? "", postal_code: initial?.postal_code ?? "", notes: initial?.notes ?? "" });
  return (<Modal title={initial ? "Edit property" : "Add a property"} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" form="prop" disabled={f.busy}>{f.busy ? "Saving..." : "Save property"}</button></>}>
    <form id="prop" className="form-grid" onSubmit={(e) => { e.preventDefault(); f.run(async () => { const p = initial ? await put<R>(`/api/properties/${initial.id}`, f.v) : await post<R>("/api/properties", f.v); toast("ok", "Property saved"); onDone(p); onClose(); }); }} noValidate>
      <Field label="Name" className="full" error={f.fields.name}><input value={f.v.name} onChange={f.set("name")} required /></Field>
      <Field label="Type"><select value={f.v.property_type} onChange={f.set("property_type")}>{TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}</select></Field>
      <Field label="Street address" error={f.fields.address_line1}><input value={f.v.address_line1} onChange={f.set("address_line1")} required /></Field>
      <Field label="City" error={f.fields.city}><input value={f.v.city} onChange={f.set("city")} required /></Field>
      <Field label="State" hint="2-letter code, e.g. OH" error={f.fields.region}><input value={f.v.region} onChange={f.set("region")} maxLength={2} required /></Field>
      <Field label="ZIP code" error={f.fields.postal_code}><input value={f.v.postal_code} onChange={f.set("postal_code")} required /></Field>
      <Field label="Notes" className="full"><textarea value={f.v.notes} onChange={f.set("notes")} style={{ minHeight: 60 }} /></Field><div className="full"><FormError message={f.error} /></div></form></Modal>);
}

export function Properties() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [q, setQ] = useState(""); const dq = useDebounced(q);
  const [page, setPage] = useState(1);
  const [archived, setArchived] = useState(false);
  const [show, setShow] = useState(false);
  const [view, setView] = useView("properties");
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/properties${qs({ q: dq, page, page_size: 20, include_archived: archived })}`), [dq, page, archived]);
  return (<>
    <PageHead title="Properties" sub="Your portfolio: buildings and homes, with units, occupancy and open maintenance." actions={can("property.write") && <button className="btn primary" onClick={() => setShow(true)}><Icon name="plus" size={16} />Add property</button>} />
    <div className="card"><div className="filters"><Field label="Search" className="wide"><SearchInput value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Name, address or city" /></Field>
      <label className="check" style={{ paddingBottom: ".6rem" }}><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} />Show archived</label>
      <div style={{ paddingBottom: ".2rem" }}><ViewToggle view={view} setView={setView} /></div></div>
      {error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton /> : data && (!data.items.length ? <Empty icon="building" title={dq ? "No matching properties" : "No properties yet"} action={!dq && can("property.write") ? <button className="btn primary" onClick={() => setShow(true)}>Add your first property</button> : undefined}>{!dq && "Properties hold units, tenants and requests."}</Empty> :
        view === "cards" ? <div className="card-grid">{data.items.map((p: R) => <Link key={p.id} to={`/properties/${p.id}`} className="tile">
          <div className="tile-media"><PropertyThumb type={p.property_type} seed={p.id} />{p.status === "archived" ? <StatusBadge status="archived" /> : p.open_requests > 0 ? <span className="badge amber">{p.open_requests} open</span> : <span className="badge green">No open requests</span>}</div>
          <div className="tile-body"><div className="eyebrow" style={{ fontSize: ".66rem" }}>{label(p.property_type)}</div><h3>{p.name}</h3><div className="small muted row" style={{ gap: ".35rem", flexWrap: "nowrap" }}><Icon name="pin" size={14} /><span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.address_line1}, {p.city}, {p.region} {p.postal_code}</span></div></div>
          <div className="tile-stats"><div><strong>{p.unit_count ?? 0}</strong>Units</div><div><strong>{p.open_requests ?? 0}</strong>Open requests</div><div><strong>{p.region || "-"}</strong>State</div></div></Link>)}</div> :
        <div className="table-wrap"><table className="stack-table"><thead><tr><th>Property</th><th>Address</th><th>Type</th><th>Units</th><th>Open requests</th></tr></thead><tbody>
          {data.items.map((p: R) => <tr key={p.id} className="clickable" onClick={() => nav(`/properties/${p.id}`)}><td data-label="Property"><span className="title">{p.name}</span> {p.status === "archived" && <StatusBadge status="archived" />}</td>
            <td data-label="Address">{p.address_line1}, {p.city}, {p.region} {p.postal_code}</td><td data-label="Type">{label(p.property_type)}</td><td data-label="Units">{p.unit_count}</td><td data-label="Open requests">{p.open_requests}</td></tr>)}</tbody></table></div>)}
      {data && <Pager page={page} pageSize={20} total={data.total} onPage={setPage} />}</div>
    {show && <PropertyModal onClose={() => setShow(false)} onDone={(p) => nav(`/properties/${p.id}`)} />}
  </>);
}

function UnitModal({ propertyId, onClose, onDone }: { propertyId: number; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const f = useForm({ unit_number: "", unit_type: "apartment", bedrooms: "1", bathrooms: "1" });
  return (<Modal title="Add a unit" narrow onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" form="unit" disabled={f.busy}>Save unit</button></>}>
    <form id="unit" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post("/api/units", { property_id: propertyId, unit_number: f.v.unit_number, unit_type: f.v.unit_type, bedrooms: Number(f.v.bedrooms), bathrooms: Number(f.v.bathrooms) }); toast("ok", "Unit added"); onDone(); onClose(); }); }}>
      <Field label="Unit number" error={f.fields.unit_number}><input value={f.v.unit_number} onChange={f.set("unit_number")} required /></Field>
      <Field label="Type"><select value={f.v.unit_type} onChange={f.set("unit_type")}>{["studio", "apartment", "house", "townhome", "room", "other"].map((t) => <option key={t} value={t}>{label(t)}</option>)}</select></Field>
      <div className="form-grid"><Field label="Bedrooms"><input type="number" min={0} step={0.5} value={f.v.bedrooms} onChange={f.set("bedrooms")} /></Field><Field label="Bathrooms"><input type="number" min={0} step={0.5} value={f.v.bathrooms} onChange={f.set("bathrooms")} /></Field></div><FormError message={f.error} /></form></Modal>);
}

export function PropertyDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const toast = useToast();
  const nav = useNavigate();
  const { data: p, error, loading, reload } = useLoad(() => get<R>(`/api/properties/${id}`), [id]);
  const reqs = useLoad(() => get<R>(`/api/requests?property_id=${id}&page_size=10`), [id]);
  const [modal, setModal] = useState<"" | "edit" | "unit" | "archive">("");
  if (error) return <div className="card"><ErrorState error={error} retry={reload} /></div>;
  if (loading && !p) return <div className="card"><Skeleton rows={6} /></div>;
  if (!p) return null;
  return (<>
    <PageHead crumbs={[{ to: "/properties", label: "Properties" }, { label: p.name }]} title={p.name} sub={<>{p.address_line1}, {p.city}, {p.region} {p.postal_code} {p.status === "archived" && <StatusBadge status="archived" />}</>}
      actions={can("property.write") && <>{p.status === "archived" ? <button className="btn" onClick={async () => { await post(`/api/properties/${id}/restore`); toast("ok", "Restored"); reload(true); }}>Restore</button> : <>
        <button className="btn" onClick={() => setModal("edit")}>Edit</button><button className="btn" onClick={() => setModal("archive")}>Archive</button><button className="btn primary" onClick={() => setModal("unit")}><Icon name="plus" size={16} />Add unit</button></>}</>} />
    <div className="grid cols-4" style={{ marginBottom: "1.1rem" }}><StatCard label="Units" value={p.unit_count} icon="building" /><StatCard label="Occupied" value={p.occupied_units} icon="users" tone="good" />
      <StatCard label="Vacant" value={p.vacant_units} icon="grid" tone="gold" /><StatCard label="Open requests" value={p.open_requests} icon="inbox" to={`/requests?property_id=${p.id}`} /></div>
    <div className="grid side"><div className="stack">
      <div className="card"><div className="card-head"><h2>Units</h2></div>{!p.units.length ? <Empty title="No units yet" action={can("property.write") ? <button className="btn primary" onClick={() => setModal("unit")}>Add a unit</button> : undefined} /> :
        <div className="table-wrap"><table className="stack-table"><thead><tr><th>Unit</th><th>Type</th><th>Beds / baths</th><th>Occupancy</th><th>Tenants</th></tr></thead><tbody>{p.units.map((u: R) => <tr key={u.id} className="clickable" onClick={() => nav(`/units/${u.id}`)}>
          <td data-label="Unit"><Link className="title" to={`/units/${u.id}`}>{u.unit_number}</Link></td><td data-label="Type">{label(u.unit_type)}</td><td data-label="Beds / baths">{u.bedrooms} / {u.bathrooms}</td><td data-label="Occupancy"><StatusBadge status={u.occupancy_status} /></td><td data-label="Tenants">{u.tenants.map((t: R) => t.full_name).join(", ") || "-"}</td></tr>)}</tbody></table></div>}</div>
      <div className="card"><div className="card-head"><h2>Recent requests</h2><Link className="small" to={`/requests?property_id=${id}`}>View all</Link></div>{reqs.data ? <RequestTable rows={reqs.data.items} hideLocation /> : <Skeleton rows={2} />}</div></div>
      <div className="stack"><div className="card"><div className="card-head"><h2>Maintenance history</h2></div><div className="card-body"><HistorySummary path={`/api/properties/${id}/history-summary`} /></div></div>
        <div className="card"><div className="card-head"><h2>Photos and documents</h2></div><div className="card-body"><Attachments entityType="property" entityId={p.id} /></div></div>
        {p.notes && <div className="card card-body"><strong>Notes</strong><p className="muted">{p.notes}</p></div>}</div></div>
    {modal === "edit" && <PropertyModal initial={p} onClose={() => setModal("")} onDone={() => reload(true)} />}
    {modal === "unit" && <UnitModal propertyId={p.id} onClose={() => setModal("")} onDone={() => reload(true)} />}
    {modal === "archive" && <Confirm title="Archive this property?" confirmLabel="Archive" danger onClose={() => setModal("")} onConfirm={async () => { try { await post(`/api/properties/${id}/archive`); toast("ok", "Property archived"); setModal(""); reload(true); } catch (e) { toast("error", (e as Error).message); setModal(""); } }}>
      <p>Archived properties are hidden from lists and pickers but all history is kept. You can restore it later. Properties with open requests cannot be archived.</p></Confirm>}
  </>);
}

export function UnitDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const toast = useToast();
  const { data: u, error, loading, reload } = useLoad(() => get<R>(`/api/units/${id}`), [id]);
  const [newReq, setNewReq] = useState(false);
  if (error) return <div className="card"><ErrorState error={error} retry={reload} /></div>;
  if (loading && !u) return <div className="card"><Skeleton rows={6} /></div>;
  if (!u) return null;
  return (<>
    <PageHead crumbs={[{ to: "/properties", label: "Properties" }, { to: `/properties/${u.property_id}`, label: u.property_name }, { label: `Unit ${u.unit_number}` }]} title={`Unit ${u.unit_number}`}
      sub={<span className="row"><StatusBadge status={u.occupancy_status} /><span className="muted">{label(u.unit_type)} · {u.bedrooms} bd / {u.bathrooms} ba</span></span>}
      actions={<>{can("request.write") && <button className="btn primary" onClick={() => setNewReq(true)}>Log request</button>}
        {can("unit.write") && (u.archived_at ? <button className="btn" onClick={async () => { await post(`/api/units/${id}/restore`); reload(true); }}>Restore</button> : <button className="btn" onClick={async () => { try { await post(`/api/units/${id}/archive`); toast("ok", "Unit archived"); reload(true); } catch (e) { toast("error", (e as Error).message); } }}>Archive</button>)}</>} />
    <div className="grid side"><div className="stack">
      <div className="card"><div className="card-head"><h2>Tenants</h2></div>{!u.tenant_records.length ? <Empty title="No tenants registered" /> : <div className="table-wrap"><table><tbody>{u.tenant_records.map((t: R) => <tr key={t.id}><td><Link to={`/tenants/${t.id}`}>{t.full_name}</Link></td><td><StatusBadge status={t.status} /></td><td className="muted">{t.email}</td></tr>)}</tbody></table></div>}</div>
      <div className="card"><div className="card-head"><h2>Request history</h2></div><RequestTable rows={u.requests} hideLocation /></div></div>
      <div className="stack"><div className="card"><div className="card-head"><h2>Maintenance history</h2></div><div className="card-body"><HistorySummary path={`/api/units/${id}/history-summary`} /></div></div>
        <div className="card"><div className="card-head"><h2>Photos and documents</h2></div><div className="card-body"><Attachments entityType="unit" entityId={u.id} /></div></div></div></div>
    {newReq && <NewRequestModal presetUnit={{ property_id: u.property_id, unit_id: u.id }} onClose={() => setNewReq(false)} />}
    {u.archived_at && <div style={{ marginTop: "1rem" }}><Alert kind="warn">This unit is archived.</Alert></div>}
  </>);
}
