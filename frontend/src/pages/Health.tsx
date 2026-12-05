import { Link, useParams } from "react-router-dom";
import { get, type R } from "../api";
import { Alert, Empty, ErrorState, PageHead, Skeleton, useLoad } from "../components/ui";

const LEVEL: Record<string, [string, string]> = { action_needed: ["red", "Action needed"], watch: ["amber", "Watch"], no_concerns: ["green", "No concerns found"], not_enough_data: ["plain", "Not enough data"] };
const FS: Record<string, [string, string]> = { action: ["red", "Action"], watch: ["amber", "Watch"], ok: ["green", "OK"], unknown: ["plain", "Not enough data"], no_data: ["plain", "No data"] };

export function Health() {
  const { data, error, loading, reload } = useLoad(() => get<R>("/api/property-health"), []);
  return (<>
    <PageHead title="Property health" sub="Each property is summarized by named factors with the numbers and records behind them. There is no score: the attention level is the worst factor that could be assessed." />
    {error ? <div className="card"><ErrorState error={error} retry={reload} /></div> : loading && !data ? <div className="card"><Skeleton rows={5} /></div> : data && (!data.properties.length ? <div className="card"><Empty title="No properties yet" /></div> : <div className="stack">
      {data.properties.map((p: R) => <div key={p.property_id} className="card"><div className="card-body stack tight">
        <div className="row between"><Link to={`/property-health/${p.property_id}`}><strong>{p.property_name}</strong></Link><span className={`badge ${LEVEL[p.attention_level][0]}`}>{LEVEL[p.attention_level][1]}</span></div>
        <div className="small muted">{p.city} · {p.units} unit{p.units === 1 ? "" : "s"} · {p.assessed} factors assessed</div>
        {p.concerns.map((c: R) => <div key={c.key} className="small"><span className={`badge ${FS[c.status][0]}`}>{FS[c.status][1]}</span> <strong>{c.label}:</strong> {c.measure}</div>)}
        <div><Link className="btn sm" to={`/property-health/${p.property_id}`}>See the evidence</Link></div></div></div>)}
      {data.truncated && <Alert kind="info">Showing the first 100 properties.</Alert>}</div>)}
  </>);
}

export function HealthDetail() {
  const { id } = useParams();
  const { data: h, error, loading, reload } = useLoad(() => get<R>(`/api/properties/${id}/health`), [id]);
  if (error) return <div className="card"><ErrorState error={error} retry={reload} /></div>;
  if (loading && !h) return <div className="card"><Skeleton rows={6} /></div>;
  if (!h) return null;
  return (<>
    <PageHead crumbs={[{ to: "/property-health", label: "Property health" }, { label: h.property_name }]} title={h.property_name}
      sub={<span className="row"><span className={`badge ${LEVEL[h.attention_level][0]}`}>{LEVEL[h.attention_level][1]}</span><Link to={`/properties/${h.property_id}`}>Property record</Link></span>} />
    <div style={{ marginBottom: "1rem" }}><Alert kind="info">{h.disclaimer}{h.not_assessed.length > 0 && <> Not assessed: {h.not_assessed.join(", ")}.</>}</Alert></div>
    <div className="grid side"><div className="stack">
      {h.factors.map((f: R) => <div key={f.key} className="card"><div className="card-body stack tight">
        <div className="row between"><strong>{f.label}</strong><span className={`badge ${FS[f.status][0]}`}>{FS[f.status][1]}</span></div>
        <div className="small">{f.measure}</div>
        {f.records.length > 0 && <ul className="small" style={{ margin: 0, paddingLeft: "1.1rem" }}>{f.records.map((r: R, i: number) => <li key={i}>{r.link ? <Link to={r.link}>{r.id ? `#${r.id} ` : ""}{r.title}</Link> : r.title}{r.unit_number ? ` (unit ${r.unit_number})` : ""}{r.detail ? `: ${r.detail}` : ""}</li>)}</ul>}
        <div className="xs muted"><strong>Rule:</strong> {f.rule}</div></div></div>)}</div>
      <div className="stack"><div className="card"><div className="card-head"><h2>Recommended actions</h2></div><div className="card-body stack tight">
        {!h.recommended_actions.length ? <span className="small muted">Nothing to do right now based on the factors that could be assessed.</span> : h.recommended_actions.map((a: R, i: number) => <div key={i} className="small"><span className={`badge ${FS[a.status][0]}`}>{FS[a.status][1]}</span> {a.action}<div className="xs muted">{a.factor}</div></div>)}</div></div></div></div>
  </>);
}
