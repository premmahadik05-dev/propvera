import { useEffect, useState, type ReactNode } from "react";
import { BrowserRouter, Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { ago, get, post, type R } from "./api";
import { AuthProvider, useAuth } from "./auth";
import { Avatar, Icon, ErrorBoundary, ToastProvider, Empty, PageHead, useLoad } from "./components/ui";
import { BrandLoader, Logo } from "./components/brand";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import AcceptInvite from "./pages/AcceptInvite";
import Dashboard from "./pages/Dashboard";
import Requests from "./pages/Requests";
import RequestDetail from "./pages/RequestDetail";
import { WorkOrders, WorkOrderDetail } from "./pages/WorkOrders";
import Approvals from "./pages/Approvals";
import { Properties, PropertyDetail, UnitDetail } from "./pages/Properties";
import { Tenants, TenantDetail } from "./pages/Tenants";
import { Vendors, VendorDetail } from "./pages/Vendors";
import Communications from "./pages/Communications";
import Reports from "./pages/Reports";
import Settings from "./pages/Settings";
import { LeadDetail, Leads } from "./pages/Leads";
import Recurring from "./pages/Recurring";
import Risks from "./pages/History";
import Knowledge from "./pages/Knowledge";
import ResidentHome, { ResidentAccept, ResidentLogin } from "./pages/Resident";
import ResidentReports from "./pages/ResidentReports";
import { Health, HealthDetail } from "./pages/Health";
import Analytics from "./pages/Analytics";
import Attention from "./pages/Attention";
import Verification from "./pages/Verification";
import Copilot from "./pages/Copilot";
import AICenter from "./pages/AICenter";

const NAV: { to: string; label: string; icon: string; cap?: string; group?: string }[] = [
  { to: "/", label: "Dashboard", icon: "home", group: "Operations" },
  { to: "/requests", label: "Requests", icon: "inbox" },
  { to: "/work-orders", label: "Work orders", icon: "wrench" },
  { to: "/attention", label: "Attention", icon: "alert" },
  { to: "/recurring", label: "Recurring issues", icon: "chart" },
  { to: "/risks", label: "Potential risks", icon: "alert" },
  { to: "/knowledge", label: "Knowledge", icon: "inbox" },
  { to: "/resident-reports", label: "Resident reports", icon: "mail", cap: "request.write" },
  { to: "/approvals", label: "Approvals", icon: "shield" },
  { to: "/verification", label: "Verification", icon: "checkCircle", cap: "workorder.verify" },
  { to: "/communications", label: "Communications", icon: "mail", cap: "comms.draft" },
  { to: "/copilot", label: "Copilot", icon: "sparkle", cap: "copilot.use" },
  { to: "/ai-center", label: "AI Control Center", icon: "shield" },
  { to: "/properties", label: "Properties", icon: "building", group: "Records" },
  { to: "/tenants", label: "Tenants", icon: "users" },
  { to: "/vendors", label: "Vendors", icon: "truck" },
  { to: "/reports", label: "Reports", icon: "chart", group: "Insight" },
  { to: "/analytics", label: "Analytics", icon: "chart" },
  { to: "/property-health", label: "Property health", icon: "building" },
  { to: "/settings", label: "Settings", icon: "gear" },
];

function Bell() {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const { data, reload } = useLoad(() => get<R>("/api/notifications"), []);
  useEffect(() => { const t = setInterval(() => reload(true), 60000); return () => clearInterval(t); }, [reload]);
  const unread = data?.unread ?? 0;
  return (<div className="rel">
    <button className="btn ghost icon" style={{ position: "relative" }} aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`} onClick={() => { setOpen(!open); if (!open) reload(true); }}>
      <Icon name="bell" />{unread > 0 && <span className="badge-count" style={{ position: "absolute", top: 0, right: 0 }}>{unread}</span>}</button>
    {open && <div className="menu" style={{ width: 340, maxHeight: 420, overflow: "auto" }}>
      <div className="row between" style={{ padding: ".6rem .9rem", borderBottom: "1px solid var(--line)" }}><strong>Notifications</strong>
        {unread > 0 && <button className="btn sm ghost" onClick={async () => { await post("/api/notifications/read-all"); reload(true); }}>Mark all read</button>}</div>
      {!data?.items.length && <Empty title="You are all caught up" icon="bell" />}
      {data?.items.map((n: R) => (<a key={n.id} href={n.link || "#"} className={`notif ${n.read ? "" : "unread"}`}
        onClick={async (e) => { e.preventDefault(); setOpen(false); await post(`/api/notifications/${n.id}/read`); reload(true); if (n.link) nav(n.link); }}>
        <div><strong>{n.title}</strong></div><div className="small muted">{n.body}</div><div className="small faint">{ago(n.created_at)}</div></a>))}
    </div>}</div>);
}

function UserMenu() {
  const { me, logout, switchOrg } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  if (!me) return null;
  return (<div className="rel">
    <button className="btn ghost" aria-haspopup="menu" aria-expanded={open} aria-label={me.user.name} onClick={() => setOpen(!open)} style={{ paddingLeft: ".35rem" }}><Avatar name={me.user.name} /><span className="small user-name" style={{ maxWidth: 150, overflow: "hidden", textOverflow: "ellipsis", textAlign: "left", lineHeight: 1.25 }}><strong style={{ display: "block" }}>{me.user.name}</strong><span className="muted xs">{me.role_label}</span></span><Icon name="chevron" size={13} /></button>
    {open && <div className="menu" role="menu" onClick={() => setOpen(false)}>
      <div className="menu-head"><Avatar name={me.user.name} size="lg" /><div style={{ minWidth: 0 }}><strong>{me.user.name}</strong><div className="small muted" style={{ overflowWrap: "anywhere" }}>{me.user.email}</div><div className="small muted">{me.role_label} at {me.org.name}</div></div></div>
      {me.memberships.length > 1 && <div className="sep">{me.memberships.map((m: R) => (<button key={m.org_id} className="item" role="menuitem" disabled={m.org_id === me.org.id}
        onClick={async () => { await switchOrg(m.org_id); nav("/"); }}>{m.org_id === me.org.id ? "Current: " : "Switch to "}{m.org_name} ({m.role_label})</button>))}</div>}
      <div className="sep"><button className="item" role="menuitem" onClick={() => nav("/settings?tab=profile")}><Icon name="user" size={16} />Profile and security</button>
        <button className="item" role="menuitem" onClick={() => nav("/welcome")}><Icon name="compass" size={16} />Propvera website</button>
        <button className="item" role="menuitem" onClick={async () => { await logout(); nav("/login"); }}><Icon name="logout" size={16} />Sign out</button></div></div>}
  </div>);
}

function Shell({ children }: { children: ReactNode }) {
  const { me, can } = useAuth();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => setOpen(false), [loc.pathname]);
  const { data: pub } = useLoad(() => get<R>("/api/public/config"), []);
  const { data: leadAccess } = useLoad(() => get<R>("/api/leads/access").catch(() => ({ allowed: false })), [me?.org.id]);
  const { data: approvals } = useLoad(() => get<R>("/api/approvals?status=pending&page_size=1"), [loc.pathname]);
  let lastGroup = "";
  return (<>
    {pub?.demo_mode && <div className="demo-banner">DEMO MODE: fictional data for demonstrations only. Do not enter real tenant information.</div>}
    <a href="#main" className="skip-link">Skip to content</a>
    <div className="shell">
      <aside className={`sidebar ${open ? "open" : ""}`} aria-label="Main">
        <Logo to="/" label="Propvera dashboard" size={36} />
        <nav aria-label="Primary" className="stack tight">
          {[...NAV, ...(leadAccess?.allowed ? [{ to: "/leads", label: "Demo requests", icon: "mail", group: "Platform" }] : [])].filter((n: { cap?: string }) => !n.cap || can(n.cap)).map((n) => { const g = n.group && n.group !== lastGroup ? n.group : ""; if (n.group) lastGroup = n.group;
            return (<div key={n.to}>{g && <div className="nav-group">{g}</div>}
              <NavLink to={n.to} end={n.to === "/"} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}><Icon name={n.icon} />{n.label}
                {n.to === "/approvals" && (approvals?.total ?? 0) > 0 && <span className="badge-count">{approvals?.total}</span>}</NavLink></div>); })}
        </nav>
        <div className="sidebar-foot"><span style={{ color: "#c3cddb", fontWeight: 650 }}>{me?.org.name}</span><span>Propvera v2.1 · local build</span></div>
      </aside>
      {open && <div className="scrim" onClick={() => setOpen(false)} />}
      <div className="main">
        <header className="topbar">
          <button className="btn ghost icon menu-btn" aria-label="Open menu" onClick={() => setOpen(true)}><Icon name="menu" /></button>
          <div className="grow org"><strong>{me?.org.name}</strong><span className="badge gold plain role-badge">{me?.role_label}</span></div>
          <Bell /><UserMenu />
        </header>
        <main className="content" id="main" tabIndex={-1}><ErrorBoundary>{children}</ErrorBoundary></main>
      </div>
    </div></>);
}

function Protected({ children }: { children: ReactNode }) {
  const { me, ready } = useAuth();
  const loc = useLocation();
  if (!ready) return <BrandLoader />;
  if (!me) return loc.pathname === "/" ? <Landing /> : <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />;
  return <Shell>{children}</Shell>;
}

function NotFound() {
  return <><PageHead title="Page not found" /><Empty title="Nothing here" icon="compass" action={<Link className="btn primary" to="/">Back to dashboard</Link>}>That page does not exist or you may not have access to it.</Empty></>;
}

export default function App() {
  return (<BrowserRouter><ToastProvider><AuthProvider><Routes>
    <Route path="/welcome" element={<Landing />} />
    <Route path="/login" element={<Login />} />
    <Route path="/resident/login" element={<ResidentLogin />} /><Route path="/resident/accept/:token" element={<ResidentAccept />} /><Route path="/resident" element={<ResidentHome />} />
    <Route path="/accept-invite/:token" element={<AcceptInvite />} />
    <Route path="/*" element={<Protected><Routes>
      <Route index element={<Dashboard />} />
      <Route path="requests" element={<Requests />} /><Route path="requests/:id" element={<RequestDetail />} />
      <Route path="work-orders" element={<WorkOrders />} /><Route path="work-orders/:id" element={<WorkOrderDetail />} />
      <Route path="approvals" element={<Approvals />} />
      <Route path="communications" element={<Communications />} />
      <Route path="properties" element={<Properties />} /><Route path="properties/:id" element={<PropertyDetail />} /><Route path="units/:id" element={<UnitDetail />} />
      <Route path="tenants" element={<Tenants />} /><Route path="tenants/:id" element={<TenantDetail />} />
      <Route path="vendors" element={<Vendors />} /><Route path="vendors/:id" element={<VendorDetail />} />
      <Route path="attention" element={<Attention />} /><Route path="analytics" element={<Analytics />} /><Route path="property-health" element={<Health />} /><Route path="property-health/:id" element={<HealthDetail />} /><Route path="recurring" element={<Recurring />} /><Route path="risks" element={<Risks />} /><Route path="resident-reports" element={<ResidentReports />} /><Route path="knowledge" element={<Knowledge />} /><Route path="verification" element={<Verification />} /><Route path="copilot" element={<Copilot />} /><Route path="ai-center" element={<AICenter />} /><Route path="leads" element={<Leads />} /><Route path="leads/:id" element={<LeadDetail />} />
      <Route path="reports" element={<Reports />} /><Route path="settings" element={<Settings />} />
      <Route path="*" element={<NotFound />} />
    </Routes></Protected>} />
  </Routes></AuthProvider></ToastProvider></BrowserRouter>);
}
