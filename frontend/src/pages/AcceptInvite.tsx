import { useNavigate, useParams } from "react-router-dom";
import { get, post, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Field, FormError, Skeleton, useForm, useLoad } from "../components/ui";

export default function AcceptInvite() {
  const { token = "" } = useParams();
  const nav = useNavigate();
  const { setMe } = useAuth();
  const { data, error, loading } = useLoad(() => get<R>(`/api/invitations/by-token/${token}`), [token]);
  const f = useForm({ name: "", password: "" });
  return (<div className="login-card" style={{ minHeight: "100%" }}><div className="card card-body stack" style={{ width: "min(440px,100%)" }}>
    <h2>Join your team on Propvera</h2>
    {loading && <Skeleton rows={2} />}
    {!!error && <Alert kind="error">This invitation is invalid, expired or already used. Ask your administrator for a new one.</Alert>}
    {data && <form className="stack" onSubmit={(e) => { e.preventDefault(); f.run(async () => { setMe(await post<any>(`/api/invitations/by-token/${token}/accept`, f.v)); nav("/"); }); }}>
      <p>You were invited to <strong>{data.org_name}</strong> as <strong>{data.role_label}</strong> ({data.email}).</p>
      {!data.existing_account && <Field label="Your name" error={f.fields.name}><input value={f.v.name} onChange={f.set("name")} required /></Field>}
      <Field label={data.existing_account ? "Your existing Propvera password" : "Choose a password"} error={f.fields.password}
        hint={data.existing_account ? undefined : "At least 10 characters."}><input type="password" value={f.v.password} onChange={f.set("password")} required /></Field>
      <FormError message={f.error} /><button className="btn primary" disabled={f.busy}>{f.busy ? "Joining..." : "Join organization"}</button></form>}
  </div></div>);
}
