import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ago, del, fmtDateTime, get, label, patch, post, put, qs, toCents, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Confirm, Empty, ErrorState, Field, FormError, Modal, PageHead, Pager, Skeleton, StatusBadge, useForm, useLoad, useToast } from "../components/ui";

function Profile() {
  const { me, refresh, logout } = useAuth();
  const toast = useToast(); const nav = useNavigate();
  const p = useForm({ name: me!.user.name, phone: me!.user.phone || "" });
  const pw = useForm({ current_password: "", new_password: "" });
  const prefs = useForm({ ...(me!.notification_prefs || { in_app: true, overdue: true, approvals: true, assignments: true }) });
  const [all, setAll] = useState(false);
  return (<div className="stack">
    <div className="card"><div className="card-head"><h2>Your profile</h2></div><form className="card-body form-grid" onSubmit={(e) => { e.preventDefault(); p.run(async () => { await patch("/api/auth/profile", p.v); await refresh(); toast("ok", "Profile saved"); }); }}>
      <Field label="Name" error={p.fields.name}><input value={p.v.name} onChange={p.set("name")} /></Field><Field label="Phone"><input value={p.v.phone} onChange={p.set("phone")} /></Field>
      <div className="full"><FormError message={p.error} /></div><div className="full"><button className="btn primary" disabled={p.busy}>Save profile</button> <span className="muted small">Signed in as {me!.user.email}, {me!.role_label}</span></div></form></div>
    <div className="card"><div className="card-head"><h2>Notifications</h2></div><form className="card-body stack" onSubmit={(e) => { e.preventDefault(); prefs.run(async () => { await put("/api/auth/notification-prefs", prefs.v); await refresh(); toast("ok", "Preferences saved"); }); }}>
      <p className="muted small">In-app notifications appear under the bell. Propvera does not send notification emails.</p>
      {([["in_app", "Show in-app notifications"], ["overdue", "Overdue and emergency alerts"], ["approvals", "Approval requests and decisions"], ["assignments", "Assignments"]] as const).map(([k, l]) => <label key={k} className="check"><input type="checkbox" checked={!!prefs.v[k]} onChange={prefs.set(k)} />{l}</label>)}
      <div><button className="btn primary" disabled={prefs.busy}>Save preferences</button></div></form></div>
    <div className="card"><div className="card-head"><h2>Password and sessions</h2></div><form className="card-body stack" onSubmit={(e) => { e.preventDefault(); pw.run(async () => { await post("/api/auth/password", pw.v); toast("ok", "Password changed. Other devices were signed out."); pw.setV({ current_password: "", new_password: "" }); await refresh(); }); }}>
      <div className="form-grid"><Field label="Current password" error={pw.fields.current_password}><input type="password" autoComplete="current-password" value={pw.v.current_password} onChange={pw.set("current_password")} /></Field>
        <Field label="New password" hint="At least 10 characters" error={pw.fields.new_password}><input type="password" autoComplete="new-password" value={pw.v.new_password} onChange={pw.set("new_password")} /></Field></div>
      <FormError message={pw.error} /><div className="row"><button className="btn primary" disabled={pw.busy || !pw.v.new_password}>Change password</button><button type="button" className="btn" onClick={() => setAll(true)}>Sign out of all devices</button></div></form></div>
    {all && <Confirm title="Sign out everywhere?" confirmLabel="Sign out everywhere" onClose={() => setAll(false)} onConfirm={async () => { await post("/api/auth/sign-out-everywhere"); await logout(); nav("/login"); }}><p>Every browser and device signed in as you will be signed out, including this one.</p></Confirm>}</div>);
}

function Organization() {
  const { refresh } = useAuth(); const toast = useToast();
  const { data, error, reload } = useLoad(() => get<R>("/api/org/settings"), []);
  const f = useForm({ name: "", threshold: "", timezone: "", emergency: "", high: "", normal: "", low: "" });
  const [init, setInit] = useState(false);
  if (data && !init) { setInit(true); f.setV({ name: data.name, threshold: String(data.approval_threshold_cents / 100), timezone: data.timezone, emergency: String(data.due_hours.emergency), high: String(data.due_hours.high), normal: String(data.due_hours.normal), low: String(data.due_hours.low) }); }
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Skeleton />;
  return (<div className="card"><div className="card-head"><h2>Organization settings</h2></div><form className="card-body stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await put("/api/org/settings", { name: f.v.name, approval_threshold_cents: toCents(f.v.threshold), timezone: f.v.timezone, due_hours: { emergency: +f.v.emergency, high: +f.v.high, normal: +f.v.normal, low: +f.v.low } }); await refresh(); toast("ok", "Settings saved"); reload(true); }); }}>
    <div className="form-grid"><Field label="Organization name" error={f.fields.name}><input value={f.v.name} onChange={f.set("name")} /></Field>
      <Field label="Time zone" error={f.fields.timezone}><input value={f.v.timezone} onChange={f.set("timezone")} /></Field>
      <Field label="Spend approval threshold (USD)" hint="A vendor assignment at or above this estimate needs a manager or owner to approve." error={f.fields.approval_threshold_cents}><input inputMode="decimal" value={f.v.threshold} onChange={f.set("threshold")} /></Field></div>
    <div><div className="label">Target hours from approval to due date</div><div className="form-grid" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>{(["emergency", "high", "normal", "low"] as const).map((k) => <Field key={k} label={label(k)}><input type="number" min={1} value={f.v[k]} onChange={f.set(k)} /></Field>)}</div></div>
    <FormError message={f.error} /><div><button className="btn primary" disabled={f.busy}>Save settings</button></div></form></div>);
}

const POLICY_LABELS: [string, string][] = [["require_photo", "A completion photo is attached"], ["require_report", "A structured completion report and notes of at least 20 characters"],
  ["require_cost", "The actual cost is recorded"], ["require_independent_verifier", "Someone other than the person who recorded completion verifies it"]];

function VerificationPolicy() {
  const { me, refresh } = useAuth(); const toast = useToast();
  const [pol, setPol] = useState<Record<string, boolean>>({ ...(me!.org.verification_policy || {}) });
  return (<div className="card"><div className="card-head"><h2>Completion verification policy</h2></div><form className="card-body stack" onSubmit={async (e) => { e.preventDefault(); try { await put("/api/org/settings", { verification_policy: pol }); await refresh(); toast("ok", "Policy saved"); } catch (er) { toast("error", (er as Error).message); } }}>
    <p className="small muted">Before a person can approve completed work, require that:</p>
    {POLICY_LABELS.map(([k, l]) => <label key={k} className="check"><input type="checkbox" checked={!!pol[k]} onChange={(e) => setPol({ ...pol, [k]: e.target.checked })} />{l}</label>)}
    <p className="small muted">A verifier can still approve with a written override reason. Overrides are recorded in the audit log. Checks are always shown, whatever you choose here.</p>
    <div><button className="btn primary">Save policy</button></div></form></div>);
}

function SlaPolicy() {
  const toast = useToast();
  const { data, reload } = useLoad(() => get<R>("/api/sla/policy"), []);
  const [v, setV] = useState<R | null>(null);
  if (data && !v) setV(JSON.parse(JSON.stringify(data.policy)));
  if (!v) return <div className="card"><Skeleton rows={3} /></div>;
  const P = ["emergency", "high", "normal", "low"];
  const num = (x: string) => Math.max(1, parseInt(x || "1", 10) || 1);
  const rows: [string, string][] = [["assign_hours", "Approved, vendor assigned within (hours)"], ["start_hours", "Assigned, work started within (hours)"], ["stalled_hours", "No activity of any kind for more than (hours)"]];
  return (<div className="card"><div className="card-head"><h2>Service levels (SLA)</h2></div><form className="card-body stack" onSubmit={async (e) => { e.preventDefault(); try { await put("/api/sla/policy", v); toast("ok", "Service levels saved"); reload(true); } catch (er) { toast("error", (er as Error).message); } }}>
    <p className="small muted">Completion due dates come from "due hours" above. These allowed times decide when Propvera raises a delay alert. Alerts always show the measurement behind them.</p>
    <div className="form-grid"><Field label="New request reviewed within (hours)"><input inputMode="numeric" value={v.review_hours} onChange={(e) => setV({ ...v, review_hours: num(e.target.value) })} /></Field>
      <Field label="Completed work verified within (hours)"><input inputMode="numeric" value={v.verify_hours} onChange={(e) => setV({ ...v, verify_hours: num(e.target.value) })} /></Field>
      <Field label="Warn when this % of the time window is used"><input inputMode="numeric" value={v.warn_percent} onChange={(e) => setV({ ...v, warn_percent: Math.min(99, Math.max(10, num(e.target.value))) })} /></Field></div>
    {rows.map(([k, l]) => <fieldset key={k} className="stack tight" style={{ border: 0, padding: 0, margin: 0 }}><legend className="small">{l}</legend><div className="form-grid">{P.map((pr) => <Field key={pr} label={pr[0].toUpperCase() + pr.slice(1)}><input inputMode="numeric" aria-label={`${l} ${pr}`} value={v[k][pr]} onChange={(e) => setV({ ...v, [k]: { ...v[k], [pr]: num(e.target.value) } })} /></Field>)}</div></fieldset>)}
    <div><button className="btn primary">Save service levels</button></div></form></div>);
}

function PropertyPicker({ value, onChange, props }: { value: number[]; onChange: (v: number[]) => void; props: R[] }) {
  const toggle = (id: number) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  return (<fieldset className="stack" style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">Property access</legend>
    <p className="small muted">Leave all unchecked for access to every property. Check some to limit this person to those properties only.</p>
    {props.map((p) => <label key={p.id} className="check"><input type="checkbox" checked={value.includes(p.id)} onChange={() => toggle(p.id)} />{p.name}</label>)}
    {!props.length && <span className="small muted">No properties yet.</span>}</fieldset>);
}

function Team() {
  const { me } = useAuth(); const toast = useToast();
  const members = useLoad(() => get<R[]>("/api/org/members"), []);
  const invites = useLoad(() => get<R[]>("/api/invitations"), []);
  const meta = useLoad(() => get<R>("/api/meta"), []);
  const [show, setShow] = useState(false); const [link, setLink] = useState("");
  const f = useForm({ email: "", role: "staff" });
  const [invProps, setInvProps] = useState<number[]>([]);
  const allProps = useLoad(() => get<{ items: R[] }>("/api/properties?page_size=100"), []);
  const [access, setAccess] = useState<R | null>(null); const [accessSel, setAccessSel] = useState<number[]>([]);
  const [revoke, setRevoke] = useState<R | null>(null);
  async function change(m: R, body: R) { try { await patch(`/api/org/members/${m.user_id}`, body); toast("ok", "Member updated"); members.reload(true); } catch (e) { toast("error", (e as Error).message); members.reload(true); } }
  return (<div className="stack">
    <div className="card"><div className="card-head"><h2>Team members</h2><button className="btn primary sm" onClick={() => { setShow(true); setLink(""); setInvProps([]); f.setV({ email: "", role: "staff" }); }}>Invite someone</button></div>
      {members.error ? <ErrorState error={members.error} retry={members.reload} /> : !members.data ? <Skeleton /> : <div className="table-wrap"><table className="stack-table"><thead><tr><th>Person</th><th>Role</th><th>Property access</th><th>Status</th><th>Last sign-in</th></tr></thead><tbody>{members.data.map((m: R) => <tr key={m.user_id}>
        <td data-label="Person"><span className="title">{m.name}</span><div className="small muted">{m.email}</div></td>
        <td data-label="Role">{m.user_id === me!.user.id ? m.role_label : <select aria-label={`Role for ${m.name}`} value={m.role} onChange={(e) => change(m, { role: e.target.value })} style={{ width: "auto" }}>{(meta.data?.roles || []).map((r: R) => <option key={r.id} value={r.id}>{r.label}</option>)}</select>}</td>
        <td data-label="Property access">{(m.property_ids || []).length ? `${m.property_ids.length} propert${m.property_ids.length === 1 ? "y" : "ies"}` : "All"} {m.user_id !== me!.user.id && <button className="btn sm ghost" aria-label={`Change property access for ${m.name}`} onClick={() => { setAccess(m); setAccessSel(m.property_ids || []); }}>Change</button>}</td>
        <td data-label="Status"><StatusBadge status={m.status === "active" ? "active" : "archived"} /> {m.user_id !== me!.user.id && <button className="btn sm ghost" onClick={() => change(m, { status: m.status === "active" ? "suspended" : "active" })}>{m.status === "active" ? "Suspend" : "Reactivate"}</button>}</td>
        <td data-label="Last sign-in" className="muted">{m.last_login_at ? ago(m.last_login_at) : "Never"}</td></tr>)}</tbody></table></div>}</div>
    <div className="card"><div className="card-head"><h2>Invitations</h2></div>{!invites.data?.length ? <Empty title="No invitations" /> : <div className="table-wrap"><table><tbody>{invites.data.map((i: R) => <tr key={i.id}><td>{i.email}</td><td>{i.role_label}</td><td><StatusBadge status={i.state === "pending" ? "pending" : i.state === "accepted" ? "active" : "rejected"} /> <span className="small muted">{i.state}</span></td><td className="right">{i.state === "pending" && <button className="btn sm ghost" onClick={() => setRevoke(i)}>Revoke</button>}</td></tr>)}</tbody></table></div>}</div>
    <div className="card"><div className="card-head"><h2>Roles</h2></div><div className="table-wrap"><table><tbody>{(meta.data?.roles || []).map((r: R) => <tr key={r.id}><td className="title">{r.label}</td><td className="muted">{r.description}</td></tr>)}</tbody></table></div></div>
    {show && <Modal title="Invite a team member" onClose={() => setShow(false)} footer={link ? <button className="btn primary" onClick={() => { setShow(false); invites.reload(true); }}>Done</button> : <><button className="btn" onClick={() => setShow(false)}>Cancel</button><button className="btn primary" form="invite" disabled={f.busy}>Create invitation</button></>}>
      {link ? <div className="stack"><Alert kind="ok">Invitation created. Propvera does <strong>not</strong> email it. Copy this link and send it to {f.v.email} yourself. It is shown only once and expires in 7 days.</Alert><input readOnly value={location.origin + link} onFocus={(e) => e.target.select()} aria-label="Invitation link" /><button className="btn" onClick={() => { navigator.clipboard?.writeText(location.origin + link); toast("ok", "Link copied"); }}>Copy link</button></div> :
        <form id="invite" className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { const r = await post<R>("/api/invitations", { ...f.v, property_ids: invProps }); setLink(r.invite_path); }); }}>
          <Field label="Email" error={f.fields.email}><input type="email" value={f.v.email} onChange={f.set("email")} required /></Field>
          <Field label="Role"><select value={f.v.role} onChange={f.set("role")}>{(meta.data?.roles || []).filter((r: R) => r.id !== "owner").map((r: R) => <option key={r.id} value={r.id}>{r.label}</option>)}</select></Field><PropertyPicker value={invProps} onChange={setInvProps} props={allProps.data?.items || []} /><FormError message={f.error} /></form>}</Modal>}
    {access && <Modal title={`Property access: ${access.name}`} onClose={() => setAccess(null)} footer={<><button className="btn" onClick={() => setAccess(null)}>Cancel</button><button className="btn primary" onClick={async () => { try { await put(`/api/org/members/${access.user_id}/properties`, { property_ids: accessSel }); toast("ok", "Property access saved"); setAccess(null); members.reload(true); } catch (e) { toast("error", (e as Error).message); } }}>Save access</button></>}>
      <PropertyPicker value={accessSel} onChange={setAccessSel} props={allProps.data?.items || []} />
      <p className="small muted">Restricted people cannot see other properties, the audit log, data export or the Copilot. Changes are recorded in the audit log.</p></Modal>}
    {revoke && <Confirm title="Revoke this invitation?" danger confirmLabel="Revoke" onClose={() => setRevoke(null)} onConfirm={async () => { await del(`/api/invitations/${revoke.id}`); toast("ok", "Invitation revoked"); setRevoke(null); invites.reload(true); }}><p>{revoke.email} will no longer be able to use the link.</p></Confirm>}</div>);
}

function System() {
  const { data, error, reload } = useLoad(() => get<R>("/api/org/system-status"), []);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Skeleton />;
  return (<div className="stack"><div className="card"><div className="card-head"><h2>AI</h2><span className={`badge ${data.ai.configured ? "green" : "amber"}`}>{data.ai.configured ? "Configured" : "Not configured"}</span></div><div className="card-body stack">
    <p>{data.ai.message}</p><dl className="kv"><dt>Provider</dt><dd>{data.ai.provider}</dd><dt>Model</dt><dd>{data.ai.model}</dd></dl>
    {!data.ai.configured && <Alert kind="info">To turn AI on: open the <span className="mono">.env</span> file in the Propvera folder, set <span className="mono">ANTHROPIC_API_KEY=your key</span>, save, and restart with STOP_PROPVERA.bat then START_PROPVERA.bat. The key is never shown in the browser.</Alert>}</div></div>
    <div className="card"><div className="card-head"><h2>Email</h2><span className={`badge ${data.email.configured ? "green" : "amber"}`}>{data.email.configured ? "SMTP configured" : "Not configured"}</span></div><div className="card-body"><p>{data.email.configured ? "Approved messages can be emailed when a person clicks Send." : "Messages can be drafted and approved, then copied and sent manually. To enable sending, set the SMTP_ values in .env (see README)."}</p></div></div></div>);
}

function DataTab() {
  const toast = useToast();
  return (<div className="card"><div className="card-head"><h2>Export your data</h2></div><div className="card-body stack"><p>Download a JSON file of your properties, units, tenants, vendors, requests and work orders. It contains tenant contact details, so store it securely. This action is recorded in the audit log.</p>
    <div><button className="btn primary" onClick={async () => { try { const d = await get<R>("/api/org/export"); const url = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" })); const a = document.createElement("a"); a.href = url; a.download = "propvera-export.json"; a.click(); URL.revokeObjectURL(url); toast("ok", "Export downloaded"); } catch (e) { toast("error", (e as Error).message); } }}>Download JSON export</button></div></div></div>);
}

function Audit() {
  const [page, setPage] = useState(1); const [entity, setEntity] = useState(""); const [action, setAction] = useState("");
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/org/activity${qs({ page, page_size: 25, entity_type: entity, action })}`), [page, entity, action]);
  return (<div className="card"><div className="card-head"><h2>Audit log</h2><span className="muted small">Who did what, and when</span></div>
    <div className="filters"><Field label="Area"><select value={entity} onChange={(e) => { setEntity(e.target.value); setPage(1); }}><option value="">All</option>{["request", "work_order", "approval", "property", "unit", "tenant", "vendor", "communication", "user", "invitation", "organization", "attachment", "report"].map((x) => <option key={x} value={x}>{label(x)}</option>)}</select></Field>
      <Field label="Action starts with"><input value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} placeholder="e.g. request.closed" /></Field></div>
    {error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton /> : data && (!data.items.length ? <Empty title="No matching events" /> : <div className="table-wrap"><table className="stack-table"><thead><tr><th>When</th><th>Who</th><th>What</th><th>Action</th></tr></thead><tbody>{data.items.map((a: R) => <tr key={a.id}><td data-label="When" className="nowrap">{fmtDateTime(a.created_at)}</td><td data-label="Who">{a.actor_name}</td><td data-label="What">{a.summary}</td><td data-label="Action" className="mono small">{a.action}</td></tr>)}</tbody></table></div>)}
    {data && <Pager page={page} pageSize={25} total={data.total} onPage={setPage} />}</div>);
}

export default function Settings() {
  const { can } = useAuth();
  const [sp, setSp] = useSearchParams();
  const tabs = [["profile", "Profile and security", true], ["organization", "Organization", can("org.manage")], ["team", "Team and roles", can("users.manage")], ["system", "AI and email", can("org.manage")], ["data", "Data export", can("data.export")], ["audit", "Audit log", can("audit.view")]].filter((t) => t[2]) as [string, string, boolean][];
  const tab = tabs.some((t) => t[0] === sp.get("tab")) ? sp.get("tab")! : "profile";
  return (<><PageHead title="Settings" />
    <div className="tabs" role="tablist">{tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className="tab" onClick={() => setSp({ tab: k })}>{l}</button>)}</div>
    {tab === "profile" && <Profile />}{tab === "organization" && <div className="stack"><Organization /><SlaPolicy /><VerificationPolicy /></div>}{tab === "team" && <Team />}{tab === "system" && <System />}{tab === "data" && <DataTab />}{tab === "audit" && <Audit />}</>);
}
