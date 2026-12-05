import { useState } from "react";
import { get, post, put, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, ErrorState, PageHead, Skeleton, useLoad, useToast } from "../components/ui";

const LIVE_TEXT: Record<string, string> = { not_applicable: "No AI involved", not_tested: "Live AI not yet tested", tested_ok: "Live AI tested successfully", failed: "Live check failed" };

export default function AICenter() {
  const { can } = useAuth(); const toast = useToast();
  const { data, error, loading, reload } = useLoad(() => get<R>("/api/ai/control-center"), []);
  const [busy, setBusy] = useState(false); const [msg, setMsg] = useState("");
  if (error) return <ErrorState error={error} retry={reload} />;
  if (loading && !data) return <Skeleton />;
  if (!data) return null;
  const manage = can("org.manage"); const p = data.provider;
  const toggle = async (k: string, on: boolean) => { setBusy(true); try { await put("/api/ai/control-center/switches", { [k]: on }); await reload(true); toast("ok", "Saved"); } catch (e) { setMsg(e instanceof Error ? e.message : "Could not save"); } finally { setBusy(false); } };
  const live = async () => { setBusy(true); setMsg(""); try { await post("/api/ai/live-check"); await reload(true); } catch (e) { setMsg(e instanceof Error ? e.message : "The live check could not run"); await reload(true); } finally { setBusy(false); } };
  return (<>
    <PageHead title="AI Control Center" sub="What AI can do here, whether it is configured, and what has actually been tested. Nothing is marked live until a real provider call has succeeded." />
    <div className="card"><div className="card-body stack">
      <div className="row between"><div><div className="label">Provider</div><strong>{p.name}{p.is_test_stub ? " (test stub)" : ""}</strong> <span className="muted">{p.model}</span></div>
        <span className={`badge ${data.live_summary === "Live AI tested successfully" ? "green" : data.live_summary === "Live AI check failed" ? "red" : "grey"}`} data-testid="live-summary">{data.live_summary}</span></div>
      <p className="muted" style={{ margin: 0 }}>{p.message}</p>
      {data.live_check && <p className="small" style={{ margin: 0 }}>Last live check: {data.live_check.ok ? "succeeded" : `failed (${data.live_check.error_code})`} with {data.live_check.model || "the configured model"}, {new Date(data.live_check.when).toLocaleString()}.</p>}
      {manage && <div className="row"><button className="btn" disabled={busy || !p.configured || p.is_test_stub} onClick={live}>{busy ? "Checking…" : "Run live check"}</button>
        <span className="small muted">Makes one real call to the provider with a fixed harmless sample. Nothing you have stored is sent.</span></div>}
      {msg && <Alert kind="error">{msg}</Alert>}
      <p className="small muted" style={{ margin: 0 }}>{data.disclaimer}</p></div></div>
    <h2 style={{ margin: "1.6rem 0 .8rem" }}>Features</h2>
    <div className="table-wrap card"><table className="stack-table"><thead><tr><th>Feature</th><th>Status</th><th>Live AI</th><th>Switch</th></tr></thead><tbody>
      {data.features.map((f: R) => <tr key={f.key}><td data-label="Feature"><strong>{f.name}</strong><div className="small muted">{f.description}</div></td>
        <td data-label="Status"><div><span className={`badge ${f.availability === "Operational" ? "green" : "amber"}`}>{f.availability}</span></div><div>{f.status_label}</div><div className="small muted">Implemented: yes. Integration tests: {f.integration_tests}.</div></td>
        <td data-label="Live AI">{LIVE_TEXT[f.live]}</td>
        <td data-label="Switch">{f.can_switch ? <label className="check"><input type="checkbox" checked={f.enabled} disabled={!manage || busy} onChange={(e) => toggle(f.can_switch, e.target.checked)} aria-label={`${f.name} on or off`} />{f.enabled ? "On" : "Off"}</label> : <span className="muted">Always on</span>}</td></tr>)}
    </tbody></table></div>
    <h2 style={{ margin: "1.6rem 0 .8rem" }}>Not built</h2>
    <ul className="intel-list">{data.not_built.map((n: R) => <li key={n.key}><strong>{n.name}</strong>: {n.description}</li>)}</ul>
    <p className="small muted">AI classifications in the last 30 days: {data.usage_last_30_days.ai_classifications_succeeded} succeeded, {data.usage_last_30_days.ai_classifications_failed} failed.</p>
  </>);
}
