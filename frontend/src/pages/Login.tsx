import { useEffect, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { get, type R } from "../api";
import { useAuth } from "../auth";
import { HeroVisual, Logo } from "../components/brand";
import { Alert, Field, FormError, Icon, PasswordInput, useForm, useLoad } from "../components/ui";

// Authentication is unchanged: the server sets an httpOnly session cookie and checks the CSRF header.
// The backend has no password reset, SSO, 2FA or "remember me", so none of those are shown here.
// Sign-up (create an organization) and invitation links are real flows and are kept.
export default function Login() {
  const { me, login, signup, sessionExpired } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [sp] = useSearchParams();
  const [mode, setMode] = useState<"login" | "signup">(sp.get("mode") === "signup" ? "signup" : "login");
  const f = useForm({ name: "", org_name: "", email: "", password: "" });
  const { data: pub } = useLoad(() => get<R>("/api/public/config"), []);
  useEffect(() => { document.title = mode === "login" ? "Sign in | Propvera" : "Create your organization | Propvera"; return () => { document.title = "Propvera"; }; }, [mode]);
  if (me) return <Navigate to={(loc.state as R)?.from || "/"} replace />;
  const submit = (e: React.FormEvent) => { e.preventDefault();
    f.run(async () => { if (mode === "login") await login(f.v.email, f.v.password); else await signup(f.v); nav((loc.state as R)?.from || "/"); }); };
  const isLogin = mode === "login";
  return (<div className="login-wrap">
    <section className="login-hero" aria-label="Propvera">
      <div className="art"><HeroVisual slot="signin" variant="panel" id="login" sizes="50vw" eager /></div>
      <span className="corner tl" aria-hidden="true" /><span className="corner br" aria-hidden="true" />
      <Logo size={44} />
      <div className="login-hero-copy">
        <div className="eyebrow on-dark">AI-Powered Real Estate Operations</div>
        <h2>Intelligence Behind Every Property.</h2>
        <p>Manage maintenance, coordinate vendors, and bring every property operation into focus.</p>
      </div>
      <div className="hero-foot"><span className="diamond" aria-hidden="true" />Intelligent Operations. Exceptional Property Experiences.</div>
    </section>
    <section className="login-card">
      <div className="login-panel">
        <div className="login-top"><Link to="/" className="back-link"><Icon name="arrowLeft" size={15} />Back to website</Link></div>
        <form className="stack login-form" onSubmit={submit} noValidate aria-busy={f.busy} aria-labelledby="signin-title">
          <div>
            <div className="eyebrow">{isLogin ? "Secure sign in" : "New workspace"}</div>
            <h1 id="signin-title">{isLogin ? "Welcome Back" : "Create your organization"}</h1>
            <p className="lead">{isLogin ? "Sign in to your Propvera workspace." : "Set up a private workspace for your team. You will be its owner."}</p>
          </div>
          {sessionExpired && <Alert kind="warn">Your session ended. Please sign in again.</Alert>}
          {pub?.demo_mode && isLogin && <Alert kind="info"><div>Demo mode: the demo logins were printed by the seed command and saved in <span className="mono">data\demo_credentials.txt</span> on this computer.</div></Alert>}
          {!isLogin && <><Field label="Your name" error={f.fields.name}><input value={f.v.name} onChange={f.set("name")} autoComplete="name" required /></Field>
            <Field label="Organization name" error={f.fields.org_name}><input value={f.v.org_name} onChange={f.set("org_name")} autoComplete="organization" required /></Field></>}
          <Field label="Email Address" error={f.fields.email}><input type="email" value={f.v.email} onChange={f.set("email")} autoComplete="email" inputMode="email" placeholder="you@company.com" required /></Field>
          <Field label="Password" error={f.fields.password} hint={!isLogin ? "At least 10 characters, not a common password." : undefined}>
            <PasswordInput value={f.v.password} onChange={f.set("password")} autoComplete={isLogin ? "current-password" : "new-password"} required /></Field>
          <FormError message={f.error} />
          <button className="btn primary lg block" disabled={f.busy}>{f.busy && <span className="spinner" aria-hidden="true" />}{f.busy ? (isLogin ? "Signing in..." : "Creating account...") : isLogin ? "Sign In" : "Create account"}</button>
          <div className="form-switch">
            {isLogin ? <>New to Propvera? <button type="button" className="linklike" onClick={() => { setMode("signup"); f.setError(""); }}>Create an organization</button></>
              : <>Already have an account? <button type="button" className="linklike" onClick={() => { setMode("login"); f.setError(""); }}>Sign in instead</button></>}
          </div>
          {isLogin && <p className="xs muted" style={{ margin: 0, textAlign: "center" }}>Invited by your team? Open the invitation link your administrator gave you.</p>}
        </form>
        <div className="secure-note"><Icon name="lock" size={14} />Sessions use http-only cookies with request forgery (CSRF) protection.</div>
      </div>
    </section>
  </div>);
}
