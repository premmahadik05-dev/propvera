import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiError, get, post, type R } from "../api";
import { Logo } from "../components/brand";
import { Alert, Empty, Field, FormError, PasswordInput, Skeleton, useForm, useLoad } from "../components/ui";

/** Resident portal. A separate sign-in from staff: it never calls a staff endpoint, and staff endpoints never accept its session. */
function Shell({ children, me, onOut }: { children: React.ReactNode; me?: R; onOut?: () => void }) {
  useEffect(() => { document.title = "Resident portal | Propvera"; return () => { document.title = "Propvera"; }; }, []);
  return (<div style={{ maxWidth: 760, margin: "0 auto", padding: "1.25rem" }}>
    <header className="row between" style={{ marginBottom: "1.25rem" }}><Logo size={34} />{me && <div className="small row">{me.name} · {me.property}, unit {me.unit} <button className="btn sm ghost" onClick={onOut}>Sign out</button></div>}</header>
    <main id="main">{children}</main></div>);
}

export function ResidentLogin() {
  const nav = useNavigate(); const f = useForm({ email: "", password: "" });
  return (<Shell><h1>Resident sign in</h1>
    <form className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post("/api/resident/login", f.v); nav("/resident"); }); }}>
      <FormError message={f.error} /><Field label="Email"><input type="email" autoComplete="username" value={f.v.email} onChange={f.set("email")} required /></Field>
      <Field label="Password"><PasswordInput value={f.v.password} onChange={f.set("password")} autoComplete="current-password" required /></Field>
      <button className="btn primary" disabled={f.busy}>Sign in</button>
      <p className="small muted">Your property manager sends you a one-time link to create your account. This portal is for residents only. Staff sign in <Link to="/login">here</Link>.</p></form></Shell>);
}

export function ResidentAccept() {
  const { token } = useParams(); const nav = useNavigate(); const f = useForm({ password: "" });
  const { data, error } = useLoad(() => get<R>(`/api/resident/invitations/${token}`), [token]);
  return (<Shell><h1>Create your resident account</h1>
    {error ? <Alert kind="error">This invitation is not valid or has already been used. Ask your property manager for a new link.</Alert> : !data ? <Skeleton rows={2} /> :
      <form className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { await post(`/api/resident/invitations/${token}/accept`, f.v); nav("/resident"); }); }}>
        <p>Hello {data.name}. You are creating an account for <strong>{data.email}</strong> with {data.organization}.</p><FormError message={f.error} />
        <Field label="Choose a password" hint="At least 10 characters, not a common password."><PasswordInput value={f.v.password} onChange={f.set("password")} autoComplete="new-password" required /></Field>
        <button className="btn primary" disabled={f.busy}>Create account</button></form>}</Shell>);
}

export default function ResidentHome() {
  const nav = useNavigate();
  const me = useLoad(() => get<R>("/api/resident/me"), []);
  const list = useLoad(() => get<R>("/api/resident/reports"), []);
  const [q, setQ] = useState(""); const [ans, setAns] = useState<R | null>(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const f = useForm({ title: "", description: "", entry_permission: false }); const [sent, setSent] = useState<R | null>(null);
  useEffect(() => { if (me.error instanceof ApiError && me.error.status === 401) nav("/resident/login"); }, [me.error, nav]);
  if (me.error) return <Shell><Alert kind="error">{me.error instanceof ApiError ? me.error.message : "Something went wrong."}</Alert><p><Link to="/resident/login">Sign in</Link></p></Shell>;
  const ask = async (e: React.FormEvent) => { e.preventDefault(); setBusy(true); setErr(""); try { const r = await post<R>("/api/resident/assistant", { question: q }); setAns(r); if (r.suggested_report) { f.setV((p) => ({ ...p, title: r.suggested_report.title, description: r.suggested_report.description })); } } catch (x) { setErr(x instanceof ApiError ? x.message : "Could not answer"); } finally { setBusy(false); } };
  return (<Shell me={me.data} onOut={async () => { await post("/api/resident/logout"); nav("/resident/login"); }}>
    <h1>Resident portal</h1>
    <section className="card" aria-labelledby="ask-h"><div className="card-body stack"><h2 id="ask-h">Ask a question</h2>
      <p className="small muted">Answers are quotes from documents your property manager shared with residents. Nothing is generated and nothing is sent unless you press Submit on a report.</p>
      <form className="row" onSubmit={ask}><Field label="Your question"><input value={q} minLength={3} maxLength={300} onChange={(e) => setQ(e.target.value)} placeholder="for example: when is trash collected" required /></Field><button className="btn" disabled={busy}>Ask</button></form>
      {err && <Alert kind="error">{err}</Alert>}
      {ans?.notice && <Alert kind="error">{ans.notice}</Alert>}
      {ans?.answers.map((a: R, i: number) => <blockquote key={i} style={{ margin: 0, whiteSpace: "pre-wrap" }}>{a.text}<div className="xs muted">From: {a.document}{a.page ? `, page ${a.page}` : ""}</div></blockquote>)}
      {ans && ans.your_reports.length > 0 && <div><strong>Your reports</strong>{ans.your_reports.map((r: R) => <div key={r.id} className="small">{r.title}: {r.status}</div>)}</div>}
      {ans?.message && <p className="small">{ans.message}</p>}</div></section>
    <section className="card" aria-labelledby="rep-h" style={{ marginTop: "1rem" }}><div className="card-body stack"><h2 id="rep-h">Report a problem</h2>
      {sent ? <Alert kind="ok">Sent to your property manager. They will review it before anything is scheduled. {sent.safety_notice}</Alert> : null}
      <form className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { setSent(await post<R>("/api/resident/reports", f.v)); f.setV({ title: "", description: "", entry_permission: false }); list.reload(true); }); }}>
        <FormError message={f.error} /><Field label="What is the problem?"><input value={f.v.title} maxLength={200} onChange={f.set("title")} required /></Field>
        <Field label="Details" hint="Where it is, when it started, whether it is getting worse."><textarea rows={4} value={f.v.description} maxLength={4000} onChange={f.set("description")} required /></Field>
        <label className="check"><input type="checkbox" checked={f.v.entry_permission} onChange={f.set("entry_permission")} /> Staff may enter my home if I am not there</label>
        <p className="xs muted" style={{ margin: 0 }}>For gas smells, fire, flooding or anyone in danger, call your local emergency number first. Staff read reports during working hours.</p>
        <button className="btn primary" disabled={f.busy}>Submit report</button></form></div></section>
    <section className="card" aria-labelledby="my-h" style={{ marginTop: "1rem" }}><div className="card-body stack"><h2 id="my-h">Your reports</h2>
      {!list.data ? <Skeleton rows={2} /> : list.data.items.length === 0 ? <Empty title="No reports yet" /> : list.data.items.map((r: R) => (
        <div key={r.id} className="stack tight"><div className="row between"><strong>{r.title}</strong><span className="badge amber">{r.status}</span></div>
          <div className="small muted">{new Date(r.submitted_at).toLocaleDateString()}</div>{r.reply && <div className="small"><strong>Message from your property manager:</strong> {r.reply}</div>}</div>))}</div></section></Shell>);
}
