/* Lightweight SVG/CSS charts. No chart library. Every value is passed in from API data. */
import { Link } from "react-router-dom";
import { label } from "../api";
import { Empty } from "./ui";

export const SERIES = ["#172A43", "#C6A66A", "#4F6F94", "#8AA3C0", "#A68549", "#2E4A70", "#D9C7A0", "#687A8E"];
export const STATUS_COLOR: Record<string, string> = {
  new: "#4F6F94", under_review: "#6B5BA0", approved: "#172A43", waiting_for_approval: "#C98A1B", assigned: "#2E4A70", scheduled: "#8AA3C0",
  in_progress: "#C6A66A", waiting_for_parts: "#A66A12", completed: "#3C8C67", verified: "#227A56", closed: "#9AA6B4", cancelled: "#B4382E",
  emergency: "#B4382E", high: "#C98A1B", normal: "#4F6F94", low: "#9AA6B4", unassigned: "#CDC5B4",
  occupied: "#172A43", vacant: "#C6A66A", unavailable: "#CDC5B4",
};

type Item = { key: string; value: number; color?: string; to?: string };

/** Donut with legend. */
export function Donut({ items, centerLabel, centerValue, ariaLabel }: { items: Item[]; centerLabel: string; centerValue?: string | number; ariaLabel: string }) {
  const data = items.filter((i) => i.value > 0);
  const total = data.reduce((a, b) => a + b.value, 0);
  if (!total) return <Empty title="Nothing to show yet" icon="chart" />;
  const R = 62, C = 2 * Math.PI * R;
  let off = 0;
  return (<div className="donut-wrap">
    <div className="donut" role="img" aria-label={`${ariaLabel}: ${data.map((d) => `${label(d.key)} ${d.value}`).join(", ")}`}>
      <svg width="150" height="150" viewBox="0 0 150 150"><circle cx="75" cy="75" r={R} fill="none" stroke="#EFEBE3" strokeWidth="14" />
        {data.map((d, i) => { const len = (d.value / total) * C; const el = <circle key={d.key} cx="75" cy="75" r={R} fill="none" stroke={d.color || STATUS_COLOR[d.key] || SERIES[i % SERIES.length]} strokeWidth="14" strokeDasharray={`${Math.max(len - 1.5, .5)} ${C}`} strokeDashoffset={-off} />; off += len; return el; })}</svg>
      <div className="donut-center"><div><strong>{centerValue ?? total}</strong><span>{centerLabel}</span></div></div></div>
    <ul className="legend">{data.map((d, i) => <li key={d.key}><span className="sw" style={{ background: d.color || STATUS_COLOR[d.key] || SERIES[i % SERIES.length] }} />
      {d.to ? <Link to={d.to}>{label(d.key)}</Link> : <span>{label(d.key)}</span>}<span className="v">{d.value}</span></li>)}</ul>
  </div>);
}

/** Horizontal bar list, sorted descending. */
export function BarList({ data, to, gold }: { data: Record<string, number>; to?: (k: string) => string; gold?: boolean }) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map((e) => e[1]));
  if (!entries.length) return <Empty title="Nothing to show yet" icon="chart" />;
  return (<div className="bars">{entries.map(([k, v]) => (<div className="bar-row" key={k}>{to ? <Link to={to(k)} title={label(k)}>{label(k)}</Link> : <span title={label(k)}>{label(k)}</span>}
    <div className={`bar ${gold ? "gold" : ""}`}><i style={{ width: `${(v / max) * 100}%`, background: gold ? undefined : STATUS_COLOR[k] }} /></div><span className="right"><strong>{v}</strong></span></div>))}</div>);
}

/** Daily column chart with first/last date labels. */
export function ColumnChart({ points, ariaLabel }: { points: { date: string; count: number }[]; ariaLabel: string }) {
  if (!points.length) return <Empty title="No data in this period" icon="chart" />;
  const max = Math.max(1, ...points.map((p) => p.count));
  const fmt = (d: string) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
  return (<div><div className="spark" role="img" aria-label={ariaLabel}>{points.map((p) => <i key={p.date} title={`${fmt(p.date)}: ${p.count}`} style={{ height: `${Math.max(2, (p.count / max) * 100)}%` }} />)}</div>
    <div className="spark-axis"><span>{fmt(points[0].date)}</span><span>Peak {max} per day</span><span>{fmt(points[points.length - 1].date)}</span></div></div>);
}

/** Stacked horizontal meter (e.g. occupancy). */
export function Meter({ items }: { items: Item[] }) {
  const total = items.reduce((a, b) => a + b.value, 0) || 1;
  return <div className="meter" aria-hidden="true">{items.map((d, i) => <i key={d.key} style={{ width: `${(d.value / total) * 100}%`, background: d.color || STATUS_COLOR[d.key] || SERIES[i] }} />)}</div>;
}
