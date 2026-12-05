import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth";
import { HeroVisual, Logo } from "../components/brand";
import { Icon } from "../components/ui";
import { SITE } from "../site";
import { PHOTOS_AVAILABLE } from "../photoManifest";
import { Showcase } from "../components/Showcase";
import { ProductTabs, type Screen } from "../components/ProductTabs";
import { AIDemo } from "../components/AIDemo";
import { DeviceShot } from "../components/DeviceShot";
import { DemoForm } from "../components/DemoForm";
import { useParallax, useReveal } from "../motion";

const HEADLINE = [["Intelligent", "Operations."], ["Exceptional", "Property", "Experiences."]];
const NAV = [["#platform", "Product"], ["#ai", "AI"], ["#solutions", "How it works"], ["#security", "Security"], ["#faq", "FAQ"]] as const;

const INTRO = [
  ["layers", "What it does", "One platform for residential property operations: maintenance requests, work orders, vendor coordination and operational visibility, kept in a single shared record."],
  ["flag", "What it fixes", "Requests scattered across calls, texts and email. No clear record of who approved what. Vendors and job status tracked in spreadsheets. No proof of how a job ended."],
  ["users", "Who benefits", "Managers and coordinators get one queue, enforced approvals and a full audit trail. Residents benefit indirectly: reports are triaged consistently and updates sent to them are reviewed drafts. There is no resident portal yet."],
  ["sparkle", "What is different", "AI suggests, people decide, and the app enforces it: spend needs a second person, and lowering an AI safety flag needs a written reason."],
] as const;

const FAQ = [
  ["What is Propvera?", "An AI-assisted platform for residential property operations: maintenance requests, work orders, vendor coordination, approvals, reporting and an audit trail in one shared record."],
  ["Is AI required?", "No. Every step works by hand. AI is optional, needs your own Anthropic API key, and when it is not configured the app says so and you classify requests yourself."],
  ["What does the AI see, and what can it do?", "It sees the request text and the property and unit label. Tenant names, phone numbers and emails are not sent to it. It can only suggest. It cannot approve spend, assign a vendor, send a message or close a request."],
  ["Which AI features exist today?", "Classification of a request, message drafts, and maintenance-history summaries. Vendor recommendation, a copilot, and maintenance intelligence or prediction are planned and not built."],
  ["Has the AI been tested on the real service?", "No. It is tested against a local fake of the Anthropic API, covering success and failure cases. It has not been run against the live service, so real-world quality is unverified."],
  ["Is there a resident portal?", "Not yet. Your team logs requests on a resident's behalf, from any channel."],
  ["Does it connect to my existing property management software?", "No integrations are built yet. You can export reports as CSV."],
  ["Is it ready for production?", "It is a demonstration build with fictional data. It has automated tests but no independent security audit or penetration test, so do not enter real tenant information yet."],
  ["Where does my data live?", "On the computer or server that runs Propvera: SQLite by default, or PostgreSQL. This build has no cloud hosting."],
  ["How do I try it?", "Choose Get Started to create an organization, or sign in with demo logins if your administrator seeded them. Pricing has not been published."],
] as const;

// Every screen below is a screenshot of the running application (fictional demo data), captured with frontend/../e2e tooling; see docs/IMAGES.md.
const SCREENS: Screen[] = [
  { id: "dashboard", label: "Dashboard", title: "Dashboard overview", points: ["Properties, occupancy, open requests, active work orders, overdue requests and pending approvals at a glance.", "A needs-attention list, request status breakdown, work-order pipeline, and open requests by priority and category.", "Everything is calculated from your own records."] },
  { id: "requests", label: "Requests", title: "Maintenance request management", points: ["One inbox for every request, with quick filters for needs review, emergency, in progress, waiting for approval, completed and overdue.", "Search and filter by status, priority, category and property, and sort by newest.", "AI suggestions are labelled and always need a person's approval."] },
  { id: "workorder", label: "Work orders", title: "Work order lifecycle", points: ["A seven-stage tracker: created, spend approval, vendor assigned, scheduled, in progress, completed, verified.", "Estimated and actual cost against your approval threshold, with the assigned vendor.", "Completion notes and evidence, then a manager's verification before the request can close."] },
  { id: "vendors", label: "Vendors", title: "Vendor management and assignment", points: ["A directory of contractors and service companies with trades, contacts and service area.", "Search by company, contact or area, filter by trade and status, and switch between cards and a table.", "A vendor is assigned to each work order from this directory."] },
  { id: "ai", label: "AI assistant", title: "AI suggestion and human approval", points: ["A \"suggestion only\" panel with a standing reminder that nothing changes until a person approves.", "A review form where a person sets the final category and priority.", "If AI is unavailable, the app says so and you classify by hand."],
    note: "Shown in its real unconfigured state, as in this demo build: no API key is set, so the Classify with AI button is disabled. With a key it returns a labelled suggestion. Live AI output has not been verified, so none is shown here." },
  { id: "reports", label: "Reports", title: "Reports and analytics", points: ["Choose a report, a property and a date range.", "Status and priority breakdowns calculated straight from your records.", "Export any report as CSV."] },
];

const AI_CAPS = [
  { state: "on", icon: "sparkle", title: "AI-assisted maintenance classification", body: "Suggests a category, priority, trade and safety flag, lists missing information and questions to ask, and marks each detail as stated or inferred. A person approves it." },
  { state: "on", icon: "mail", title: "AI message drafts", body: "Drafts a courteous message to a tenant or vendor from the facts on the request. It is a draft: a person edits and approves it, and nothing is sent automatically." },
  { state: "on", icon: "clock", title: "Maintenance history summaries", body: "Summarises the recorded history of a property or unit and says when the history is too short to show a pattern." },
  { state: "plan", icon: "truck", title: "AI vendor recommendation", body: "Not built. It would need vendor availability and performance data that Propvera does not collect yet." },
  { state: "plan", icon: "compass", title: "Property manager copilot", body: "Not built. A natural-language assistant answering from your own authorised records is planned." },
  { state: "plan", icon: "trend", title: "Maintenance intelligence and prediction", body: "Not built. Pattern detection and predictive maintenance are future work, and would only be offered once there is enough validated data." },
] as const;

// Matches the AI Assistant screenshot honesty: implemented and tested against a local fake of the Anthropic API; not run against the live service.

const STEPS = [
  { title: "Resident Request", body: "A resident's report is logged by your team against the property, unit and tenant, with how it was reported and whether entry is allowed. There is no resident-facing portal yet.", img: "requests", screen: "Requests",
    caption: "The requests inbox: every report with its status, priority and due date." },
  { title: "AI Assistance", body: "When AI is configured, it suggests a category, priority and follow-up questions. When it is not, you classify by hand.", img: "ai", screen: "AI suggestion",
    caption: "The AI suggestion panel. This demo build has no API key configured, so it shows the \"AI is not configured\" state; with a key it offers a labelled suggestion that a person must approve." },
  { title: "Human Approval", body: "A person chooses the final category and priority. Setting a lower priority than an AI emergency or safety flag requires a written reason.", img: "review", screen: "Review and approve",
    caption: "The review form where a person sets the final category and priority. Approving is what moves the request forward." },
  { title: "Work Order", body: "The approved request becomes a work order with instructions and an estimate. Spend at or above your threshold waits for a different authorised person.", img: "workorder", screen: "Work order",
    caption: "A work order whose estimate is above the spend threshold, so it waits for a second authorised person." },
  { title: "Vendor Assignment", body: "The vendor is assigned and scheduled, progress is recorded, and tenants and vendors get reviewed updates.", img: "vendors", screen: "Vendors",
    caption: "The vendor directory: trades, service areas and contacts, from which a vendor is assigned to each work order." },
  { title: "Completion Verification", body: "A manager reviews the completed work and evidence before the request is closed. The timeline keeps every step.", img: "verify", screen: "Work order",
    caption: "A completed work order awaiting verification: a manager checks the work before the request can close." },
];

const COMPARE = [
  ["Intake", "Requests arrive by phone, text, email and in person, and end up in different places.", "Every request is logged once, against a property and unit, with status, priority and a due date."],
  ["Triage", "Urgency is judged from memory, one case at a time.", "AI can suggest a category and priority with questions to ask. A person approves it, and lowering a safety flag needs a written reason."],
  ["Vendors", "Contacts live in spreadsheets and phone books.", "One directory of trades, contacts and service areas, with the vendor assigned on the work order."],
  ["Approvals", "Spend is agreed in side conversations.", "Spend at or above your threshold waits for a second authorised person. Nobody approves their own request."],
  ["Status", "Finding where a job stands means asking around.", "A dashboard and a timeline on every request show what is new, overdue, awaiting approval or awaiting verification."],
  ["Closing", "A job is closed when someone says it is done.", "A manager verifies completed work and evidence before a request closes, and an audit log records who did what."],
] as const;

const CAPS = [
  ["inbox", "Maintenance management", "Log, filter, review and track every request from first report to closed, with priorities and due dates."],
  ["truck", "Vendor coordination", "A directory of trades and contacts, with a vendor assigned to each work order."],
  ["calendar", "Scheduling", "Work orders carry a status and a scheduled date. A calendar view is not built yet."],
  ["eye", "Operational visibility", "A dashboard and per-request timeline show what is overdue, awaiting approval or awaiting verification."],
  ["chart", "Reporting", "Reports from your own records, filtered by property and date, with CSV export."],
  ["sparkle", "AI assistance", "Classification suggestions, message drafts and history summaries. It needs your own Anthropic API key."],
] as const;

const SECURITY = [
  ["lock", "Protected sign-in", "Passwords are stored as salted PBKDF2-SHA256 hashes. Sessions use HttpOnly, SameSite=Strict cookies, and repeated failed sign-ins are rate-limited."],
  ["shield", "Request-forgery defence", "Changes made from the browser must carry a custom client header that other websites cannot add."],
  ["users", "Role-based access", "Five roles enforced on the server for every action. Staff are read-only and cannot see tenant contact details."],
  ["building", "Organization isolation", "Every record belongs to an organization and every query is scoped to it. Other organizations' records are simply not found, and this is tested across every resource."],
  ["activity", "Audit trail", "An audit log records who did what, and every request keeps its own timeline."],
  ["sparkle", "AI privacy", "The API key stays on the server and never reaches the browser. Tenant names, phone numbers and emails are not sent to the AI, which an automated test checks."],
  ["clip", "Checked uploads", "Files are validated by their content, not only their name, and capped at 10 MB."],
  ["layers", "Browser hardening", "Content-Security-Policy, frame blocking and no-sniff headers on every response, plus HSTS in production mode."],
] as const;

/** Fine vertical architectural lines that draw down the side of a dark section. Decorative. */
function ArchLines() { return <div className="arch-lines" aria-hidden="true" data-reveal><i /><i /><i /><i /></div>; }

/** Animated divider: two gold hairlines draw outward from a small diamond when it scrolls into view. Decorative. */
function Rule() { return <div className="rule" aria-hidden="true"><i /><b /></div>; }

export default function Landing() {
  const { me } = useAuth();
  const [scrolled, setScrolled] = useState(false);
  const [menu, setMenu] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  useReveal(root); useParallax(root);
  useEffect(() => { const on = () => setScrolled(window.scrollY > 24); on(); window.addEventListener("scroll", on, { passive: true }); return () => window.removeEventListener("scroll", on); }, []);
  useEffect(() => { document.title = "Propvera | AI-Powered Real Estate Operations Platform"; return () => { document.title = "Propvera"; }; }, []);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false); document.addEventListener("keydown", k); return () => document.removeEventListener("keydown", k); }, []);
  const year = new Date().getFullYear();
  const photosOn = Object.keys(PHOTOS_AVAILABLE).length > 0;
  const signInTo = me ? "/" : "/login";
  const signInLabel = me ? "Open dashboard" : "Sign In";
  const startTo = me ? "/" : "/login?mode=signup";
  return (<div className="lp" ref={root}>
    <a href="#main-content" className="skip-link">Skip to content</a>
    <header className={`lp-nav ${scrolled ? "scrolled" : ""} ${menu ? "menu-open" : ""}`}>
      <div className="lp-container lp-nav-inner">
        <Logo to={me ? "/welcome" : "/"} size={40} />
        <nav className="lp-links" aria-label="Website">{NAV.map(([h, l]) => <a key={h} href={h}>{l}</a>)}</nav>
        <div className="lp-actions"><Link to={signInTo} className="signin">{signInLabel}</Link><a href="#demo" className="btn gold">Request a Demo</a></div>
        <button className="btn ghost icon lp-burger" aria-label={menu ? "Close menu" : "Open menu"} aria-expanded={menu} aria-controls="lp-mobile-menu" onClick={() => setMenu(!menu)}><span key={menu ? "x" : "m"} className="burger-ic"><Icon name={menu ? "x" : "menu"} /></span></button>
      </div>
      <div id="lp-mobile-menu" className={`lp-mobile ${menu ? "open" : ""}`} onClick={() => setMenu(false)} aria-hidden={!menu}>{NAV.map(([h, l]) => <a key={h} href={h}>{l}</a>)}
        <Link to={signInTo}>{signInLabel}</Link><a href="#demo" className="btn gold">Request a Demo</a></div>
    </header>

    <main id="main-content">
      {/* 1. CINEMATIC HERO */}
      <section className="lp-hero" aria-labelledby="hero-title">
        <div className="art" data-parallax="0.06" data-scale="1.12"><HeroVisual slot="hero" variant="hero" id="hero" eager sizes="(max-width: 900px) 300vw, 125vw" /></div>
        <div className="lp-container lp-hero-grid">
          <div className="lp-hero-inner">
            <div className="tagline hero-in" style={{ animationDelay: ".05s" }}>AI-Powered Real Estate Operations Platform</div>
            <h1 id="hero-title">{HEADLINE.map((line, li) => <span className="h-line" key={li}>{line.map((w, i) => <span key={i}><span className="w"><span className="wi" style={{ animationDelay: `${0.18 + (li * 2 + i) * 0.09}s` }}>{w}</span></span>{" "}</span>)}</span>)}</h1>
            <p className="lead hero-in" style={{ animationDelay: ".75s" }}>One intelligent platform to manage residential property operations, maintenance workflows, vendor coordination and operational visibility.</p>
            <div className="ctas hero-in" style={{ animationDelay: ".95s" }}><a href="#platform" className="btn gold lg">Explore Platform<Icon name="arrowRight" size={17} /></a><Link to={startTo} className="btn outline-light lg">{me ? "Open dashboard" : "Get Started"}</Link></div>
            <p className="trust hero-in" style={{ animationDelay: "1.1s" }}><span className="diamond" aria-hidden="true" />Built for modern residential property operations.</p>
          </div>
        </div>
        <span className="hero-light" aria-hidden="true" />
        <div className="lp-hero-foot"><div className="lp-container"><span>Maintenance. Vendors. Approvals. Reporting.</span><a href="#platform" className="scroll-cue">See the product<Icon name="arrowRight" size={14} /></a></div></div>
      </section>

      {/* 3. PLATFORM INTRODUCTION */}
      <section id="intro" className="lp-section" aria-labelledby="intro-title">
        <div className="lp-container">
          <div className="lp-head center" data-reveal><Rule /><div className="eyebrow">The platform</div><h2 id="intro-title" className="display">Property operations, finally in one place.</h2>
            <p className="lp-lead">Propvera is in early development and is being shaped with property management teams. We would rather show you exactly what it does today than promise what it might do later.</p></div>
          <ul className="intro-grid" data-stagger>{INTRO.map(([ic, t, d]) => <li key={t}><span className="cap-ic"><Icon name={ic} size={20} /></span><h3>{t}</h3><p>{d}</p></li>)}</ul>
        </div>
      </section>

      {/* 4. ACTUAL PRODUCT DASHBOARD */}
      <section id="platform" className="lp-section product" aria-labelledby="platform-title">
        <div className="lp-container">
          <div className="lp-head center" data-reveal>
            <Rule /><div className="eyebrow">The real product</div><h2 id="platform-title" className="display">A working platform, shown exactly as it runs.</h2>
            <p className="lp-lead">Every screen on this page is a screenshot of the running Propvera application, captured with fictional demo data. Nothing is mocked up. Enlarge any screen to read the detail.</p>
          </div>
          <div data-reveal className="laptop-reveal"><DeviceShot name="dashboard" label="Dashboard" alt="Screenshot of the Propvera dashboard with open requests, work orders, approvals and charts, using fictional demo data" eager /></div>
          <ul className="callouts" data-stagger>
            <li><strong>At a glance</strong>Properties, occupancy, open requests, active work orders, overdue requests and pending approvals.</li>
            <li><strong>Needs attention</strong>Overdue and flagged items rise to the top of the list.</li>
            <li><strong>Always from your records</strong>Status, pipeline, priority and category breakdowns are calculated from your own data.</li>
          </ul>
        </div>
      </section>

      {/* 3. AI INTELLIGENCE */}
      <section id="ai" className="lp-section navy" aria-labelledby="ai-title">
        <ArchLines />
        <div className="lp-container">
          <div className="lp-head" data-reveal><Rule /><div className="eyebrow on-dark">AI intelligence</div><h2 id="ai-title" className="display">AI that suggests. People who decide.</h2>
            <p className="lp-lead">Propvera uses AI where it helps most, at the start of a request, and keeps a person in control of every decision that matters. Here is exactly what exists today, and what does not.</p></div>
          <ul className="ai-caps" data-stagger>{AI_CAPS.map((c) => <li key={c.title} className={c.state}>
            <span className="ai-ic"><Icon name={c.icon} size={18} /></span>
            <span className={`ai-chip ${c.state}`}>{c.state === "on" ? "Implemented" : "Planned, not built"}</span>
            <h3>{c.title}</h3><p>{c.body}</p></li>)}</ul>
          <p className="ai-honest" data-reveal><strong>What is verified.</strong> The implemented features need your own Anthropic API key and were tested against a local fake of the Anthropic API (success, refusal, bad key, rate limit, malformed output, timeout, and what is sent). They have <strong>not</strong> been run against the live service, so real-world output quality is unverified.</p>
          <div data-reveal><AIDemo /></div>
        </div>
      </section>

      {/* 6-9. REQUESTS, WORK ORDERS, VENDORS, OPERATIONS */}
      <section id="requests" className="lp-section" aria-labelledby="requests-title"><div className="lp-container frow">
        <div className="frow-copy" data-reveal><Rule /><div className="eyebrow">Maintenance requests</div><h2 id="requests-title" className="display">Every request in one accountable inbox.</h2>
          <p className="lp-lead">Requests from phone, email, staff or walk-ins are logged once, against a property and unit, with a status, a priority and a due date.</p>
          <ul className="res-points"><li>Quick filters: needs review, emergency, in progress, waiting for approval, completed, overdue</li><li>Search and filter by status, priority, category and property</li><li>AI suggestions are labelled, and a person approves every one</li></ul></div>
        <div data-reveal className="laptop-reveal frow-shot"><DeviceShot name="requests" label="Requests" alt="Screenshot of the Propvera maintenance requests inbox with filters, using fictional demo data" /></div>
      </div></section>

      <section id="workorders" className="lp-section white" aria-labelledby="workorders-title"><div className="lp-container frow flip">
        <div className="frow-copy" data-reveal><Rule /><div className="eyebrow">Work-order lifecycle</div><h2 id="workorders-title" className="display">From approval to verified completion, tracked.</h2>
          <p className="lp-lead">Each work order moves through created, spend approval, vendor assigned, scheduled, in progress, completed and verified, and the tracker shows exactly where it stands.</p>
          <ul className="res-points"><li>Estimated and actual cost against your approval threshold</li><li>A scheduled date and a status for every job</li><li>Completion notes and evidence, then a manager's verification</li></ul></div>
        <div data-reveal className="laptop-reveal frow-shot"><DeviceShot name="workorder" label="Work order" alt="Screenshot of a Propvera work order with its seven-stage lifecycle tracker, using fictional demo data" />
          <DeviceShot name="worklist" label="Work orders" className="second" alt="Screenshot of the Propvera work orders list showing vendors, statuses, estimates and scheduled dates, using fictional demo data" /></div>
      </div></section>

      <section id="vendors" className="lp-section" aria-labelledby="vendors-title"><div className="lp-container frow">
        <div className="frow-copy" data-reveal><Rule /><div className="eyebrow">Vendor coordination</div><h2 id="vendors-title" className="display">The right trade, assigned and on record.</h2>
          <p className="lp-lead">Keep contractors and service companies in one directory, with their trades, contacts and service areas, and assign a vendor to each work order.</p>
          <ul className="res-points"><li>Search by company, contact or area; filter by trade and status</li><li>Cards or a table, whichever you prefer</li><li>Vendor recommendation is planned, not built</li></ul></div>
        <div data-reveal className="laptop-reveal frow-shot"><DeviceShot name="vendors" label="Vendors" alt="Screenshot of the Propvera vendor directory with trades and contacts, using fictional demo data" /></div>
      </div></section>

      <section id="operations" className="lp-section white" aria-labelledby="operations-title"><div className="lp-container frow flip">
        <div className="frow-copy" data-reveal><Rule /><div className="eyebrow">Property operations and reporting</div><h2 id="operations-title" className="display">See the portfolio, and report from your own records.</h2>
          <p className="lp-lead">Properties and units with occupancy and open maintenance, plus reports you can filter by property and date range and export as CSV.</p>
          <ul className="res-points"><li>Portfolio view with units and open requests per property</li><li>Status and priority breakdowns calculated from your records</li><li>CSV export of any report</li></ul></div>
        <div data-reveal className="laptop-reveal frow-shot"><DeviceShot name="properties" label="Properties" alt="Screenshot of the Propvera properties portfolio, using fictional demo data" />
          <DeviceShot name="reports" label="Reports" className="second" alt="Screenshot of the Propvera reports and analytics screen, using fictional demo data" /></div>
      </div></section>

      {/* 4. HOW PROPVERA WORKS */}
      <section id="solutions" className="lp-section" aria-labelledby="solutions-title">
        <div className="lp-container">
          <div className="lp-head" data-reveal><Rule /><div className="eyebrow">How Propvera works</div><h2 id="solutions-title" className="display">From resident request to verified completion.</h2>
            <p className="lp-lead">Six clear stages, the same way every time, each shown on a real screen. Select a stage to see it.</p></div>
          <div data-reveal className="light-showcase"><Showcase steps={STEPS} /></div>
        </div>
      </section>

      {/* 5. BEFORE VS AFTER */}
      <section id="compare" className="lp-section white" aria-labelledby="compare-title">
        <div className="lp-container">
          <div className="lp-head" data-reveal><Rule /><div className="eyebrow">Before and after</div><h2 id="compare-title" className="display">From scattered follow-ups to one shared record.</h2>
            <p className="lp-lead">A qualitative comparison of how the same work is handled. We make no claims about time saved or cost reduced, because we have no measured data to back them.</p></div>
          <div className="compare" role="table" aria-label="Manual operations compared with Propvera">
            <div className="cmp-head" role="row"><span role="columnheader" className="sr-only">Topic</span><span role="columnheader">Manual today</span><span role="columnheader">With Propvera</span></div>
            <div data-stagger className="cmp-rows">{COMPARE.map(([t, a, b]) => <div className="cmp-row" role="row" key={t}>
              <strong role="rowheader">{t}</strong><p role="cell" className="before"><span className="cmp-tag">Manual</span>{a}</p><p role="cell" className="after"><span className="cmp-tag">Propvera</span>{b}</p></div>)}</div>
          </div>
        </div>
      </section>

      {/* RESIDENTIAL PORTFOLIO (Dubai photography) */}
      <section className="lp-section" aria-labelledby="residential-title">
        <div className="lp-container residential">
          <div className="res-copy" data-reveal>
            <Rule /><div className="eyebrow">Residential portfolios</div>
            <h2 id="residential-title" className="display">Run every residence with the care it was built with.</h2>
            <p className="lp-lead">Towers, villas and waterfront homes all ask the same of the team behind them: a fast response, the right trade, and a clear record. Propvera keeps properties, units, tenants and every job linked in one place.</p>
            <ul className="res-points" data-stagger><li>Properties and units with occupancy status</li><li>Tenants and their request history</li><li>Documents and photos attached to the job</li></ul>
            <figure className="photo-card thumb" data-reveal><HeroVisual slot="downtown" variant="compact" id="dt" sizes="340px" /></figure>
          </div>
          <figure className="photo-card" data-reveal data-parallax="0.05" data-scale="1.14"><HeroVisual slot="residence" variant="compact" id="res" sizes="(max-width: 960px) 100vw, 46vw" /></figure>
        </div>
        {photosOn && <p className="lp-container photo-note">Dubai photography on this site is illustrative scenery supplied by the project owner. It is not Propvera product imagery, and the product screenshots use fictional demo data.</p>}
      </section>

      {/* 6. PLATFORM CAPABILITIES */}
      <section id="features" className="lp-section white" aria-labelledby="features-title">
        <div className="lp-container">
          <div className="cap-head" data-reveal>
            <div className="lp-head"><Rule /><div className="eyebrow">Platform capabilities</div><h2 id="features-title" className="display">Six capabilities. One accountable workflow.</h2>
              <p className="lp-lead">Designed around the daily work of residential property teams, with clear roles for owners, administrators, property managers, coordinators and staff.</p></div>
            <figure className="photo-card wide" data-parallax="0.05" data-scale="1.14"><HeroVisual slot="capabilities" variant="compact" id="villa" sizes="(max-width: 960px) 100vw, 40vw" /></figure></div>
          <ul className="cap-grid" data-stagger>{CAPS.map(([ic, t, d]) => <li key={t}><span className="cap-ic"><Icon name={ic} size={20} /></span><h3>{t}</h3><p>{d}</p></li>)}</ul>
        </div>
      </section>

      {/* 7. TRUST AND SECURITY (Dubai photography as the background) */}
      <section id="security" className="lp-section navy sec-photo" aria-labelledby="security-title">
        <div className="sec-art" aria-hidden="true"><HeroVisual slot="why" variant="panel" id="sec" sizes="(max-width: 900px) 600vw, 150vw" /></div>
        <div className="lp-container">
          <div className="lp-head" data-reveal><Rule /><div className="eyebrow on-dark">Trust and security</div><h2 id="security-title" className="display">Security you can check, not slogans.</h2>
            <p className="lp-lead">Each item below is implemented in this build and exercised by its automated tests.</p></div>
          <ul className="sec-grid" data-stagger>{SECURITY.map(([ic, t, d]) => <li key={t}><span className="sec-ic"><Icon name={ic} size={18} /></span><h3>{t}</h3><p>{d}</p></li>)}</ul>
          <p className="ai-honest" data-reveal><strong>What this is not.</strong> Propvera has not had an independent security audit or penetration test and holds no security certification. It is a demonstration build, so do not enter real tenant information yet.</p>
        </div>
      </section>

      {/* 14. PRODUCT DEMONSTRATION */}
      <section id="tour" className="lp-section product" aria-labelledby="tour-title">
        <div className="lp-container">
          <div className="lp-head center" data-reveal><Rule /><div className="eyebrow">Product demonstration</div><h2 id="tour-title" className="display">Take the product tour.</h2>
            <p className="lp-lead">Step through the six main screens of the running application. Use the tabs or the arrow keys, and enlarge any screen.</p></div>
          <div data-reveal><ProductTabs screens={SCREENS} /></div>
        </div>
      </section>

      {/* 15. FAQ */}
      <section id="faq" className="lp-section white" aria-labelledby="faq-title">
        <div className="lp-container faq-wrap">
          <div className="lp-head" data-reveal><Rule /><div className="eyebrow">Frequently asked questions</div><h2 id="faq-title" className="display">Straight answers.</h2>
            <p className="lp-lead">Including the ones that are less flattering to us.</p></div>
          <div className="faq" data-stagger>{FAQ.map(([q, a]) => <details key={q}><summary>{q}<span className="faq-ic" aria-hidden="true" /></summary><p>{a}</p></details>)}</div>
        </div>
      </section>

      {/* 8. FINAL CTA */}
      <section id="contact" className="lp-cta-wrap" aria-labelledby="cta-title">
        <ArchLines />
        <div className="art"><HeroVisual slot="cta" variant="band" id="cta" sizes="(max-width: 900px) 300vw, 200vw" /></div>
        <div className="lp-container lp-cta lp-cta-split">
          <div className="cta-copy" data-stagger>
          <div className="eyebrow on-dark">Get started</div>
          <h2 id="cta-title">Bring Intelligence to Every Property Operation.</h2>
          <p>Bring maintenance workflows, vendor coordination, and property operations into one intelligent workspace.</p>
          <div className="ctas"><Link to={startTo} className="btn gold lg">{me ? "Open your workspace" : "Get Started with Propvera"}<Icon name="arrowRight" size={17} /></Link><a href="#platform" className="btn outline-light lg">See the product</a></div>
            <figure className="photo-card cta-thumb" data-reveal><HeroVisual slot="ctaphoto" variant="compact" id="ctaph" sizes="300px" /></figure>
          </div>
          <div className="demo-card" id="demo" data-reveal><div className="eyebrow on-dark">Request a demo</div><h3>Talk to the team</h3><p className="demo-sub">Tell us about your portfolio and what you would like to see. A person will reply by email.</p><DemoForm /></div>
        </div>
      </section>
    </main>

    <footer className="lp-footer"><div className="lp-container">
      <div className="lp-footer-grid" data-stagger>
        <div><Logo to="#main-content" label="Back to top" /><p className="f-tag">Intelligent Operations.<br />Exceptional Property Experiences.</p></div>
        <div><h4>Platform</h4><ul><li><a href="#platform">The product</a></li><li><a href="#ai">AI intelligence</a></li><li><a href="#solutions">How it works</a></li><li><a href="#security">Security</a></li><li><a href="#tour">Product tour</a></li></ul></div>
        <div><h4>Company</h4><ul><li><a href="#intro">About the platform</a></li><li><a href="#faq">FAQ</a></li><li><Link to="/login">Sign In</Link></li><li><Link to="/login?mode=signup">Create an organization</Link></li></ul></div>
        <div><h4>Contact</h4><ul><li><a href="#demo">Request a demo</a></li></ul></div>
      </div>
      {SITE.imageCredits.length > 0 && <div className="credits">Photography: {SITE.imageCredits.map((c, i) => <span key={i}>{i > 0 && "; "}<a href={c.url} rel="noreferrer" target="_blank">{c.text}</a> ({c.license})</span>)}</div>}
      <div className="legal"><span>© {year} Propvera. All rights reserved.</span><span>Demonstration build. Not for real tenant data.</span></div>
    </div></footer>
  </div>);
}
