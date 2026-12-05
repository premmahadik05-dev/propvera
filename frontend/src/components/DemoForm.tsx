import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, get, post, type R } from "../api";

type Vals = { name: string; email: string; company: string; job_title: string; property_count: string; message: string };
const EMPTY: Vals = { name: "", email: "", company: "", job_title: "", property_count: "", message: "" };
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export function validate(v: Vals): Partial<Record<keyof Vals, string>> {
  const e: Partial<Record<keyof Vals, string>> = {};
  if (v.name.trim().length < 2) e.name = "Please enter your full name.";
  if (!v.email.trim()) e.email = "Please enter your business email.";
  else if (!EMAIL.test(v.email.trim())) e.email = "That email address does not look right.";
  if (v.company.trim().length < 2) e.company = "Please enter your company or organization.";
  if (v.property_count.trim()) { const n = Number(v.property_count); if (!Number.isInteger(n) || n < 1 || n > 1000000) e.property_count = "Enter a whole number of 1 or more, or leave it blank."; }
  if (v.message.trim().length < 10) e.message = "Please tell us a little about what you need (at least 10 characters).";
  return e;
}

/** The website's real demo request form. Posts to the Propvera backend; nothing is faked or stored in the browser. */
export function DemoForm() {
  const [v, setV] = useState<Vals>(EMPTY);
  const [hp, setHp] = useState("");
  const [errs, setErrs] = useState<Partial<Record<keyof Vals, string>>>({});
  const [formErr, setFormErr] = useState("");
  const [token, setToken] = useState("");
  const [phase, setPhase] = useState<"idle" | "sending" | "done">("idle");
  const lock = useRef(false);
  const done = useRef<HTMLDivElement>(null);
  const first = useRef<HTMLFormElement>(null);

  const loadToken = useCallback(async () => {
    try { const r = await get<R>("/api/public/demo-request/form"); setToken(r.token); return true; } catch { return false; }
  }, []);
  useEffect(() => { loadToken(); }, [loadToken]);
  useEffect(() => { if (phase === "done") done.current?.focus(); }, [phase]);

  const set = (k: keyof Vals) => (e: { target: { value: string } }) => { setV((p) => ({ ...p, [k]: e.target.value })); if (errs[k]) setErrs((p) => ({ ...p, [k]: undefined })); };

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (lock.current) return; // duplicate-submit guard
    setFormErr("");
    const e = validate(v); setErrs(e);
    if (Object.keys(e).length) { first.current?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus(); return; }
    lock.current = true; setPhase("sending");
    try {
      const tk = token || (await get<R>("/api/public/demo-request/form")).token;
      await post("/api/public/demo-request", { name: v.name, email: v.email.trim(), company: v.company, job_title: v.job_title, property_count: v.property_count.trim() ? Number(v.property_count) : null, message: v.message, token: tk, website: hp });
      setPhase("done");
    } catch (err) {
      setPhase("idle");
      const a = err as ApiError;
      if (a.fields && Object.keys(a.fields).length) { setErrs(Object.fromEntries(Object.entries(a.fields).map(([k, m]) => [k, String(m)])) as typeof errs); setFormErr("Please correct the highlighted fields."); }
      else if (a.code === "form_expired" || a.code === "too_fast") { await loadToken(); setFormErr(a.code === "too_fast" ? "That was very quick. Please check your details and press send again." : "The form timed out. Please press send again."); }
      else setFormErr(a.message || "Something went wrong. Please try again.");
    } finally { lock.current = false; }
  };

  if (phase === "done") return (<div className="demo-done" ref={done} tabIndex={-1} role="status">
    <span className="demo-tick" aria-hidden="true"><svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg></span>
    <h3>Thank you. Your request is in.</h3>
    <p>The Propvera team will review it and reply to <strong>{v.email.trim()}</strong>. Replies come from a person, not an automated sequence, so please allow a little time.</p>
    <button type="button" className="btn outline-light" onClick={() => { setV(EMPTY); setErrs({}); setHp(""); setPhase("idle"); loadToken(); }}>Send another request</button>
  </div>);

  const f = (k: keyof Vals, label: string, extra: R = {}, optional = false) => {
    const id = `dm-${k}`; const err = errs[k];
    const common = { id, name: k, value: v[k], onChange: set(k), "aria-invalid": err ? true : undefined, "aria-describedby": err ? `${id}-err` : undefined, disabled: phase === "sending", ...extra };
    return (<div className={`dm-field ${err ? "bad" : ""} ${k === "message" ? "full" : ""}`}>
      <label htmlFor={id}>{label}{optional ? <span className="dm-opt"> (optional)</span> : <span className="dm-req" aria-hidden="true"> *</span>}</label>
      {k === "message" ? <textarea rows={4} maxLength={2000} {...(common as R)} /> : <input {...(common as R)} />}
      {err && <p className="dm-err" id={`${id}-err`} role="alert">{err}</p>}
    </div>);
  };

  return (<form className="demo-form" onSubmit={submit} noValidate ref={first} aria-busy={phase === "sending"}>
    <div className="dm-grid">
      {f("name", "Full name", { autoComplete: "name", maxLength: 120 })}
      {f("email", "Business email", { type: "email", autoComplete: "email", inputMode: "email", maxLength: 254 })}
      {f("company", "Company / organization", { autoComplete: "organization", maxLength: 160 })}
      {f("job_title", "Job title", { autoComplete: "organization-title", maxLength: 120 }, true)}
      {f("property_count", "Number of properties", { type: "number", min: 1, max: 1000000, inputMode: "numeric" }, true)}
      {f("message", "Message / requirements", { placeholder: "What would you like to see, and what do you manage today?" })}
    </div>
    {/* Honeypot: hidden from people and assistive tech; bots tend to fill it. */}
    <div className="dm-hp" aria-hidden="true"><label>Leave this field empty<input type="text" name="website" tabIndex={-1} autoComplete="off" value={hp} onChange={(e) => setHp(e.target.value)} /></label></div>
    {formErr && <p className="dm-form-err" role="alert">{formErr}</p>}
    <button type="submit" className="btn gold lg dm-submit" disabled={phase === "sending"}>{phase === "sending" ? "Sending…" : "Request a Demo"}</button>
    <p className="dm-note">We use these details only to reply to your request. Please do not include tenant or other personal information.</p>
  </form>);
}
