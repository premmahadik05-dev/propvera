import { useState } from "react";
import { get, qs, type R } from "../api";
import { useAuth } from "../auth";
import { BarList, Donut } from "../components/charts";
import { Empty, ErrorState, Field, Icon, PageHead, Panel, Skeleton, StatCard, useLoad, useToast } from "../components/ui";

const key = (v: unknown) => String(v ?? "none").trim().toLowerCase().replace(/[\s-]+/g, "_") || "none";
function countBy(d: R, col: string) { const i = d.columns.indexOf(col); if (i < 0) return null; const out: Record<string, number> = {}; for (const r of d.rows) { const k = key(r[i]); out[k] = (out[k] || 0) + 1; } return out; }
function sumBy(d: R, nameCol: string, valCol: string) { const i = d.columns.indexOf(nameCol), j = d.columns.indexOf(valCol); if (i < 0 || j < 0) return null; const out: Record<string, number> = {}; for (const r of d.rows) { const n = Number(r[j]) || 0; if (n) out[String(r[i])] = (out[String(r[i])] || 0) + n; } return out; }

function ReportCharts({ kind, data }: { kind: string; data: R }) {
  const truncated = data.total > data.rows.length;
  const note = truncated ? `Based on the first ${data.rows.length} of ${data.total} rows.` : `Based on all ${data.total} rows.`;
  const status = countBy(data, "Status");
  const second = kind === "requests" ? ["Requests by priority", countBy(data, "Priority")] : kind === "work_orders" ? ["Work orders by vendor", countBy(data, "Vendor")]
    : kind === "vendors" ? ["Work orders per vendor", sumBy(data, "Vendor", "Work orders")] : ["Open requests per property", sumBy(data, "Property", "Open requests")];
  const third = kind === "vendors" ? ["Completed per vendor", sumBy(data, "Vendor", "Completed")] : kind === "properties" ? ["Occupied units per property", sumBy(data, "Property", "Occupied")] : kind === "requests" ? ["Requests by category", countBy(data, "Category")] : null;
  return (<div className="grid cols-3" style={{ marginBottom: "1.1rem", alignItems: "start" }}>
    <StatCard label="Rows in this report" value={data.total} icon="table" meta={note} />
    {status ? <Panel title="By status" icon="layers"><Donut ariaLabel="Rows by status" centerLabel="rows" items={Object.entries(status).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ key: k, value: v }))} /></Panel>
      : third && <Panel title={third[0] as string} icon="chart"><BarList data={(third[1] as Record<string, number>) || {}} gold /></Panel>}
    <Panel title={second[0] as string} icon="chart"><BarList data={(second[1] as Record<string, number>) || {}} /></Panel>
  </div>);
}

const KINDS = [["requests", "Requests"], ["work_orders", "Work orders"], ["vendors", "Vendor activity"], ["properties", "Property summary"]];

export default function Reports() {
  const { can } = useAuth();
  const toast = useToast();
  const [kind, setKind] = useState("requests");
  const [property, setProperty] = useState("");
  const [from, setFrom] = useState(""); const [to, setTo] = useState("");
  const props = useLoad(() => get<R>("/api/properties?page_size=200"), []);
  const params = { property_id: property, date_from: from ? new Date(from).toISOString() : "", date_to: to ? new Date(to + "T23:59:59").toISOString() : "" };
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/reports/${kind}${qs(params)}`), [kind, property, from, to]);
  async function exportCsv() {
    try { const text = await get<string>(`/api/reports/${kind}${qs({ ...params, format: "csv" })}`); const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
      const a = document.createElement("a"); a.href = url; a.download = `propvera-${kind}.csv`; a.click(); URL.revokeObjectURL(url); toast("ok", "CSV downloaded"); } catch (e) { toast("error", (e as Error).message); }
  }
  return (<>
    <PageHead title="Reports" sub="Operational analytics calculated straight from your records. Export any report as CSV." actions={can("reports.export") && <button className="btn primary" onClick={exportCsv}><Icon name="download" size={16} />Export CSV</button>} />

    <div className="card"><div className="filters" style={{ borderBottom: 0, borderRadius: "var(--radius)" }}><Field label="Report"><select value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      {(kind === "requests" || kind === "work_orders") && <><Field label="Property"><select value={property} onChange={(e) => setProperty(e.target.value)}><option value="">All</option>{props.data?.items.map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
        <Field label="From"><input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field><Field label="To"><input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field></>}</div></div>
    {data && data.rows.length > 0 && <div style={{ marginTop: "1.1rem" }}><ReportCharts kind={kind} data={data} /></div>}
    <div className="card">
      {error ? <ErrorState error={error} retry={reload} /> : loading && !data ? <Skeleton /> : data && (!data.rows.length ? <Empty title="No data for this report yet" icon="chart" /> :
        <div className="table-wrap"><table><thead><tr>{data.columns.map((c: string) => <th key={c}>{c}</th>)}</tr></thead><tbody>{data.rows.map((r: unknown[], i: number) => <tr key={i}>{r.map((c, j) => <td key={j}>{c == null ? "-" : String(c).includes("T") && /^\d{4}-\d\d-\d\dT/.test(String(c)) ? new Date(String(c)).toLocaleDateString() : String(c)}</td>)}</tr>)}</tbody></table></div>)}
      {data && <div className="pager muted small">{data.total} row{data.total === 1 ? "" : "s"}{data.total > data.rows.length && ` (showing the first ${data.rows.length}; export CSV for all)`}. Spreadsheet formulas in text are neutralised in the CSV.</div>}</div></>);
}
