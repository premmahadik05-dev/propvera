import { get, type R } from "../api";
import { Alert, ErrorState, Skeleton, useLoad } from "./ui";

/** Ranked vendor suggestions computed from real vendor and work-order data. Choosing one only fills the form; a person still assigns. */
export function VendorMatches({ requestId, onChoose, chosen }: { requestId: number; onChoose: (vendorId: number) => void; chosen: string }) {
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/requests/${requestId}/vendor-matches`), [requestId]);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (loading && !data) return <Skeleton rows={2} />;
  if (!data) return null;
  const list: R[] = [...data.recommended, ...data.alternatives];
  return (<section className="vm" aria-label="Suggested vendors">
    <div className="label">Suggested vendors <span className="badge grey plain">Rule-based from your data, not AI</span></div>
    {!list.length && <Alert kind="info">{data.notes.join(" ")}</Alert>}
    {list.map((v, i) => (<div key={v.vendor_id} className={`vm-card ${String(v.vendor_id) === chosen ? "on" : ""}`}>
      <div className="row between"><strong>{i < data.recommended.length ? (i === 0 ? "Best match: " : "Recommended: ") : "Alternative: "}{v.name}</strong>
        <button type="button" className="btn sm" onClick={() => onChoose(v.vendor_id)} aria-label={`Select ${v.name}`}>{String(v.vendor_id) === chosen ? "Selected" : "Select"}</button></div>
      <ul className="intel-list">{v.why.map((w: string) => <li key={w}>{w}</li>)}</ul>
      {v.scheduling.length > 0 && <div className="small" style={{ color: "#8a5a00" }}>Scheduling: {v.scheduling.join("; ")}</div>}
      {v.availability_note && <div className="small muted">Vendor's availability note: {v.availability_note}</div>}
      <details className="small"><summary>How the score was built ({v.score} points)</summary><ul className="intel-list">{Object.entries(v.points).map(([k, n]) => <li key={k}>{k}: {String(n)}</li>)}</ul></details>
    </div>))}
    {data.notes.length > 0 && list.length > 0 && <p className="small muted" style={{ margin: 0 }}>{data.notes.join(" ")}</p>}
    <p className="small muted" style={{ margin: 0 }}>{data.basis.approval} {data.basis.does_not_use[0] && `Not used: ${data.basis.does_not_use.join("; ")}.`}</p>
  </section>);
}
