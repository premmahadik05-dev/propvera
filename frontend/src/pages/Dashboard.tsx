import { useState } from "react";
import { Link } from "react-router-dom";
import { ago, get, label, qs, type R } from "../api";
import { useAuth } from "../auth";
import { BarList, ColumnChart, Donut, Meter, STATUS_COLOR } from "../components/charts";
import { Alert, Avatar, Empty, ErrorState, Icon, Panel, Skeleton, StatCard, useLoad } from "../components/ui";

const greeting = () => { const h = new Date().getHours(); return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening"; };

export default function Dashboard() {
  const { me } = useAuth();
  const [days, setDays] = useState("30");
  const [property, setProperty] = useState("");
  const props = useLoad(() => get<R>("/api/properties?page_size=200"), []);
  const { data: d, error, loading, reload } = useLoad(() => get<R>(`/api/dashboard${qs({ days, property_id: property })}`), [days, property]);
  const t = d?.totals;
  const empty = d && !d.occupancy.total && !t.open_requests && !t.created_in_period;
  const occ = d?.occupancy;
  const occPct = occ?.total ? Math.round((occ.occupied / occ.total) * 100) : null;
  const propertyCount = property ? 1 : props.data?.total;
  const today = new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" });
  return (<>
    <div className="welcome">
      <div><div className="date">{today}</div><h1 style={{ marginTop: ".3rem" }}>{greeting()}, {me?.user.name.split(" ")[0]}</h1>
        <div className="muted" style={{ marginTop: ".3rem" }}>Executive overview of operations at {me?.org.name}.</div></div>
      <div className="row">
        <select aria-label="Property" value={property} onChange={(e) => setProperty(e.target.value)} style={{ width: "auto", minWidth: 170 }}><option value="">All properties</option>
          {props.data?.items.map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        <select aria-label="Period" value={days} onChange={(e) => setDays(e.target.value)} style={{ width: "auto" }}>{["7", "30", "90", "365"].map((x) => <option key={x} value={x}>Last {x} days</option>)}</select>
      </div>
    </div>
    {error ? <div className="card"><ErrorState error={error} retry={reload} /></div> : loading && !d ? <div className="card"><Skeleton rows={6} /></div> : d && (<div className="stack" style={{ gap: "1.25rem" }}>
      {empty && <Alert kind="info"><div><strong>Your workspace is empty.</strong> Start by adding a property, then a unit and a tenant, then log your first maintenance request. <Link to="/properties">Add a property</Link></div></Alert>}

      <div className="grid cols-6">
        <StatCard label="Properties" value={propertyCount ?? "-"} icon="building" to="/properties" meta={occ?.total ? `${occ.total} units` : "No units yet"} />
        <StatCard label="Occupancy" value={occPct == null ? "-" : `${occPct}%`} icon="users" tone="gold" meta={occ?.total ? `${occ.occupied} of ${occ.total} units occupied` : "No units yet"} />
        <StatCard label="Open requests" value={t.open_requests} icon="inbox" to="/requests" meta={`${t.awaiting_review} awaiting review`} />
        <StatCard label="Active work orders" value={t.active_work_orders} icon="wrench" to="/work-orders" meta={`${t.awaiting_verification} awaiting verification`} />
        <StatCard label="Overdue requests" value={t.overdue} icon="clock" to="/requests?overdue=true" tone={t.overdue ? "warn" : undefined} meta={t.emergencies ? `${t.emergencies} emergency open` : "No open emergencies"} />
        <StatCard label="Approvals pending" value={t.pending_approvals} icon="shield" to="/approvals" meta="Spend above threshold" />
      </div>

      <div className="grid wide-left">
        <Panel title="Needs attention" icon="flag" bodyless actions={<span className="hint-text">{d.alerts.length} item{d.alerts.length === 1 ? "" : "s"}</span>}>
          {!d.alerts.length ? <Empty title="Nothing urgent right now" icon="checkCircle">No emergencies, overdue requests or AI flags waiting.</Empty> :
            <div>{d.alerts.map((a: R, i: number) => (<Link key={i} to={a.link} className="attention-item">
              <span className="row" style={{ flexWrap: "nowrap", minWidth: 0 }}><span className={`ic ${a.kind === "emergency" ? "red" : a.kind === "ai_flag" ? "violet" : ""}`}><Icon name={a.kind === "ai_flag" ? "sparkle" : a.kind === "emergency" ? "alert" : "clock"} size={16} /></span>
                <span style={{ minWidth: 0 }}><strong style={{ display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{a.title}</strong><span className="muted small">{a.detail}</span></span></span>
              <span className={`badge ${a.kind === "emergency" ? "red" : a.kind === "overdue" ? "amber" : "violet"}`}>{a.kind === "ai_flag" ? "AI flag" : label(a.kind)}</span></Link>))}</div>}
        </Panel>
        <Panel title="Maintenance request status" icon="layers">
          <Donut ariaLabel="Requests by status" centerLabel="requests" items={Object.entries(d.by_status as Record<string, number>).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ key: k, value: v, to: `/requests?status=${k}` }))} />
        </Panel>
      </div>

      <div className="grid cols-3">
        <Panel title="Work order pipeline" icon="wrench">
          <div className="stack tight">
            {[["Awaiting review", t.awaiting_review, "/requests?status=new,under_review", "under_review"], ["Approvals pending", t.pending_approvals, "/approvals", "waiting_for_approval"], ["Active work orders", t.active_work_orders, "/work-orders", "in_progress"], ["Awaiting verification", t.awaiting_verification, "/work-orders?status=completed", "completed"], ["Resolved in period", t.resolved_in_period, undefined, "verified"]].map(([l, v, to, k]) => (
              <div key={l as string} className="row between" style={{ padding: ".45rem 0", borderBottom: "1px solid var(--line)" }}>
                <span className="row" style={{ gap: ".55rem" }}><span style={{ width: 8, height: 8, borderRadius: 2, background: STATUS_COLOR[k as string] }} />{to ? <Link to={to as string}>{l}</Link> : l}</span><strong>{v as number}</strong></div>))}
            <div className="small muted" style={{ marginTop: ".3rem" }}>Average time to resolve: <strong style={{ color: "var(--text)" }}>{t.avg_resolution_hours == null ? "not enough data" : `${t.avg_resolution_hours} h`}</strong></div>
          </div>
        </Panel>
        <Panel title="Open by priority" icon="alert"><BarList data={d.by_priority} to={(k) => k === "unassigned" ? "/requests?status=new,under_review" : `/requests?priority=${k}`} /></Panel>
        <Panel title="Open by category" icon="list"><BarList data={d.by_category} gold /></Panel>
      </div>

      <div className="grid wide-left">
        <Panel title="New requests per day" icon="trend" actions={<span className="hint-text">{t.created_in_period} in the last {days} days</span>}>
          <ColumnChart points={d.trend} ariaLabel={`New requests per day over the last ${days} days`} />
        </Panel>
        <Panel title="Unit occupancy" icon="building">
          {occ.total ? <div className="stack tight"><Meter items={(["occupied", "vacant", "unavailable"] as const).map((k) => ({ key: k, value: occ[k] }))} />
            <ul className="legend" style={{ marginTop: ".6rem" }}>{(["occupied", "vacant", "unavailable"] as const).map((k) => <li key={k}><span className="sw" style={{ background: STATUS_COLOR[k] }} />{label(k)}<span className="v">{occ[k]}</span></li>)}</ul></div>
            : <Empty title="No units yet" icon="building" />}
        </Panel>
      </div>

      <div className="grid cols-2">
        <Panel title="Vendor activity" icon="truck" bodyless actions={<Link to="/vendors" className="small">All vendors</Link>}>
          {d.vendor_activity.length ? <div>{d.vendor_activity.map((v: R) => <div key={v.id} className="vendor-row"><Avatar name={v.name} tone="gold" />
            <div className="grow"><Link to={`/vendors/${v.id}`} className="title" style={{ fontWeight: 650, color: "var(--text)" }}>{v.name}</Link><div className="xs muted">{v.active} active · {v.completed} completed in period</div></div>
            {v.active > 0 && <span className="badge blue">{v.active} active</span>}</div>)}</div> : <Empty title="No vendor work yet" icon="truck" />}
        </Panel>
        <Panel title="Recent activity" icon="activity">
          {d.recent_activity.length ? <ul className="timeline">{d.recent_activity.map((a: R) => <li key={a.id} className="status"><div className="small" style={{ fontWeight: 600 }}>{a.summary}</div><div className="xs muted">{a.actor_name} · {ago(a.created_at)}</div></li>)}</ul> : <Empty title="No activity yet" icon="activity" />}
        </Panel>
      </div>
      <p className="xs faint" style={{ textAlign: "center" }}>Every figure on this page is calculated from records in this workspace. Nothing is estimated or sampled.</p>
    </div>)}
  </>);
}
