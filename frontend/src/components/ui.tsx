import { Component, createContext, useCallback, useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ApiError, label } from "../api";

/* ---------- icons (inline SVG, no external requests) ---------- */
const PATHS: Record<string, string> = {
  home: "M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10",
  inbox: "M4 4h16v10h-5l-1 3h-4l-1-3H4zM4 14v6h16v-6",
  wrench: "M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z",
  check: "M5 12l5 5 9-10", shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z M9 12l2 2 4-4",
  building: "M5 21V4h9v17M14 9h5v12M8 8h3M8 12h3M8 16h3", users: "M16 20v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1M9.5 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M21 20v-1a4 4 0 0 0-3-3.9M16 4.1a3.5 3.5 0 0 1 0 6.8",
  truck: "M2 6h12v10H2zM14 9h4l3 3v4h-7M6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4M17 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4",
  mail: "M3 6h18v12H3zM3 7l9 7 9-7", chart: "M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3", gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6M19 12l2-1-2-4-2 .5-1.5-1.2L15 4h-4l-.5 2.3L9 7.5 7 7 5 11l2 1v1l-2 1 2 4 2-.5 1.5 1.2L11 20h4l.5-2.3 1.5-1.2 2 .5 2-4-2-1z",
  bell: "M6 17V11a6 6 0 0 1 12 0v6l2 2H4zM10 21h4", plus: "M12 5v14M5 12h14", search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14M21 21l-5-5",
  x: "M6 6l12 12M18 6L6 18", menu: "M4 6h16M4 12h16M4 18h16", alert: "M12 3l10 18H2zM12 10v5M12 18v.5", sparkle: "M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z",
  clip: "M20 11l-8 8a5 5 0 0 1-7-7l9-9a3.5 3.5 0 0 1 5 5l-9 9a2 2 0 0 1-3-3l8-8", download: "M12 4v11M7 11l5 5 5-5M5 20h14",
  chevron: "M9 6l6 6-6 6", logout: "M9 4H4v16h5M16 8l4 4-4 4M20 12H9", clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M12 7v5l3 2",
  list: "M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5", user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M4 21a8 8 0 0 1 16 0",
  arrowRight: "M5 12h14M13 6l6 6-6 6", arrowLeft: "M19 12H5M11 6l-6 6 6 6", lock: "M6 11h12v10H6zM8.5 11V7.5a3.5 3.5 0 0 1 7 0V11",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", table: "M3 5h18v14H3zM3 10h18M3 15h18M9 5v14",
  phone: "M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2", pin: "M12 21s7-6.2 7-11.5a7 7 0 1 0-14 0C5 14.8 12 21 12 21M12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5",
  calendar: "M4 6h16v15H4zM4 10h16M8 3v4M16 3v4", trend: "M3 17l6-6 4 4 8-8M15 7h6v6", checkCircle: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M8 12l3 3 5-6",
  dollar: "M12 3v18M16.5 7.5c0-1.9-2-3-4.5-3s-4.5 1.2-4.5 3.2c0 4.6 9 2.3 9 7 0 2-2 3.3-4.5 3.3S7.5 15.9 7.5 14", layers: "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
  eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6", activity: "M3 12h4l3-8 4 16 3-8h4",
  flag: "M5 21V4M5 4h11l-2 4 2 4H5", compass: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M15.5 8.5l-2 5-5 2 2-5z", eyeOff: "M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6C3.7 8.4 2 12 2 12s3.5 7 10 7a9.6 9.6 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2",
};
export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return (<svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name] || PATHS.list} pathLength={1} /></svg>);
}

/* ---------- badges ---------- */
const STATUS_TONE: Record<string, string> = {
  new: "blue", under_review: "violet", approved: "navy", waiting_for_approval: "amber", assigned: "navy", scheduled: "navy",
  in_progress: "blue", waiting_for_parts: "amber", completed: "green", verified: "green", closed: "", cancelled: "red",
  open: "blue", pending_approval: "amber", pending: "amber", rejected: "red", draft: "amber", sent: "green", copied: "green",
  failed: "red", active: "green", former: "", archived: "red", occupied: "green", vacant: "amber", unavailable: "",
};
export const StatusBadge = ({ status }: { status?: string | null }) => <span className={`badge ${STATUS_TONE[status || ""] ?? ""}`}>{label(status)}</span>;
const PRIO: Record<string, string> = { emergency: "red", high: "amber", normal: "blue", low: "" };
export const PriorityBadge = ({ priority }: { priority?: string | null }) => priority ? <span className={`badge ${PRIO[priority] ?? ""}`}>{label(priority)}</span> : <span className="badge">Not set</span>;

/* ---------- layout bits ---------- */
export function Crumbs({ items }: { items: { to?: string; label: string }[] }) {
  return (<nav className="crumbs" aria-label="Breadcrumb">{items.map((c, i) => (<span key={i} className="row" style={{ gap: ".4rem" }}>
    {i > 0 && <Icon name="chevron" size={12} />}{c.to ? <Link to={c.to}>{c.label}</Link> : <span aria-current="page">{c.label}</span>}</span>))}</nav>);
}
export function PageHead({ title, sub, crumbs, actions }: { title: ReactNode; sub?: ReactNode; crumbs?: { to?: string; label: string }[]; actions?: ReactNode }) {
  return (<div className="page-head"><div>{crumbs && <Crumbs items={crumbs} />}<h1>{title}</h1>{sub && <div className="sub">{sub}</div>}</div>{actions && <div className="row">{actions}</div>}</div>);
}
export const Spinner = () => <span className="spinner" role="status" aria-label="Loading" />;
export function Skeleton({ rows = 4 }: { rows?: number }) {
  return (<div className="card-body stack" aria-busy="true" aria-label="Loading">{Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton" style={{ width: `${95 - i * 9}%` }} />)}</div>);
}
export function Empty({ title, children, action, icon }: { title: string; children?: ReactNode; action?: ReactNode; icon?: string }) {
  return <div className="empty">{icon && <div className="empty-icon"><Icon name={icon} size={22} /></div>}<div className="big">{title}</div>{children && <p>{children}</p>}{action}</div>;
}
export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const msg = error instanceof Error ? error.message : "Something went wrong";
  return (<div className="card-body"><div className="alert error" role="alert"><Icon name="alert" /><div className="grow"><strong>Could not load this.</strong> {msg}</div>{retry && <button className="btn sm" onClick={retry}>Try again</button>}</div></div>);
}
export const Alert = ({ kind = "info", children }: { kind?: "info" | "warn" | "error" | "ok"; children: ReactNode }) => <div className={`alert ${kind}`} role={kind === "error" ? "alert" : "status"}>{children}</div>;
export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total <= pageSize) return total ? <div className="pager muted small">{total} result{total === 1 ? "" : "s"}</div> : null;
  return (<div className="pager"><span className="muted small">{(page - 1) * pageSize + 1}-{Math.min(total, page * pageSize)} of {total}</span>
    <div className="row"><button className="btn sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button><span className="small">Page {page} of {pages}</span>
      <button className="btn sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button></div></div>);
}

/* ---------- data loading ---------- */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const ref = useRef(fn); ref.current = fn;
  const [state, set] = useState<{ data?: T; error?: unknown; loading: boolean }>({ loading: true });
  const seq = useRef(0);
  const reload = useCallback(async (quiet = false) => {
    const id = ++seq.current;
    if (!quiet) set((s) => ({ ...s, loading: true, error: undefined }));
    try { const data = await ref.current(); if (id === seq.current) set({ data, loading: false }); }
    catch (error) { if (id === seq.current) set((s) => ({ data: s.data, error, loading: false })); }
  }, []);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { reload(); }, deps);
  return { ...state, reload };
}
export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

/* ---------- toasts ---------- */
type Toast = { id: number; kind: "ok" | "error" | "info"; text: string };
const ToastCtx = createContext<(kind: Toast["kind"], text: string) => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((kind: Toast["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, kind, text }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), kind === "error" ? 8000 : 4500);
  }, []);
  return (<ToastCtx.Provider value={push}>{children}
    <div className="toasts" aria-live="polite">{items.map((t) => <div key={t.id} className={`toast ${t.kind}`} role={t.kind === "error" ? "alert" : "status"}>{t.text}</div>)}</div></ToastCtx.Provider>);
}

/* ---------- modal + confirm ---------- */
export function Modal({ title, onClose, children, footer, narrow }: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; narrow?: boolean }) {
  const id = useId();
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && onClose(); document.addEventListener("keydown", k); return () => document.removeEventListener("keydown", k); }, [onClose]);
  return (<div className="modal-scrim" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
    <div className={`modal ${narrow ? "narrow" : ""}`} role="dialog" aria-modal="true" aria-labelledby={id}>
      <div className="modal-head"><h2 id={id}>{title}</h2><button className="btn ghost icon" aria-label="Close" onClick={onClose}><Icon name="x" /></button></div>
      <div className="modal-body">{children}</div>{footer && <div className="modal-foot">{footer}</div>}</div></div>);
}

/* ---------- forms ---------- */
export function Field({ label: l, hint, error, children, className = "" }: { label: string; hint?: string; error?: string; children: ReactNode; className?: string }) {
  const id = useId();
  const child = (children as any)?.props ? { ...(children as any), props: { ...(children as any).props, id, "aria-invalid": !!error } } : children;
  return (<div className={`field ${className}`}><label htmlFor={id}>{l}</label>{child as ReactNode}{hint && !error && <span className="hint">{hint}</span>}{error && <span className="err" role="alert">{error}</span>}</div>);
}
export function useForm<T extends Record<string, any>>(initial: T) {
  const [v, setV] = useState<T>(initial);
  const [error, setError] = useState<string>("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const set = (k: keyof T) => (e: { target: { value: string; type?: string; checked?: boolean } }) => setV((p) => ({ ...p, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));
  async function run<R>(fn: () => Promise<R>): Promise<R | undefined> {
    setBusy(true); setError(""); setFields({});
    try { return await fn(); }
    catch (e) { if (e instanceof ApiError) { setError(e.message); setFields(e.fields); } else setError("Unexpected error"); }
    finally { setBusy(false); }
  }
  return { v, setV, set, error, setError, fields, busy, run };
}
export const FormError = ({ message }: { message?: string }) => message ? <Alert kind="error">{message}</Alert> : null;

/* ---------- error boundary ---------- */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error?: Error }> {
  state: { error?: Error } = {};
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error) { console.error("UI error:", error); }
  render() {
    if (!this.state.error) return this.props.children;
    return (<div className="content"><div className="card card-body stack"><h2>Something went wrong on this page</h2>
      <p className="muted">The page hit an unexpected error. Your data is safe. Reload to try again.</p>
      <div className="row"><button className="btn primary" onClick={() => location.reload()}>Reload</button><a className="btn" href="/">Go to dashboard</a></div></div></div>);
  }
}

/* ---------- confirm helper ---------- */
export function Confirm({ title, children, confirmLabel = "Confirm", danger, onConfirm, onClose, busy }: { title: string; children: ReactNode; confirmLabel?: string; danger?: boolean; onConfirm: () => void; onClose: () => void; busy?: boolean }) {
  return (<Modal title={title} onClose={onClose} narrow footer={<><button className="btn" onClick={onClose}>Cancel</button><button className={`btn ${danger ? "danger" : "primary"}`} disabled={busy} onClick={onConfirm}>{busy ? "Working..." : confirmLabel}</button></>}>{children}</Modal>);
}

/* ---------- premium building blocks (redesign) ---------- */
export function initials(name?: string | null) {
  const parts = (name || "?").trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] || "?") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}
export const Avatar = ({ name, size, tone }: { name?: string | null; size?: "lg"; tone?: "gold" }) =>
  <span className={`avatar ${size || ""} ${tone || ""}`} aria-hidden="true">{initials(name)}</span>;

/** KPI tile. Renders as a link when `to` is given. Values always come from the API, never placeholders. */
export function StatCard({ label: l, value, icon, to, tone, meta }: { label: string; value: ReactNode; icon?: string; to?: string; tone?: "warn" | "good" | "gold"; meta?: ReactNode }) {
  const body = (<><span className="lbl">{l}</span><span className="num">{value}</span>{meta != null && <span className="meta">{meta}</span>}{icon && <span className="stat-icon" aria-hidden="true"><Icon name={icon} size={17} /></span>}</>);
  return to ? <Link to={to} className={`card stat ${tone || ""}`}>{body}</Link> : <div className={`card stat ${tone || ""}`}>{body}</div>;
}

/** Card with a standard header. */
export function Panel({ title, icon, actions, children, className = "", bodyless }: { title: ReactNode; icon?: string; actions?: ReactNode; children: ReactNode; className?: string; bodyless?: boolean }) {
  return (<section className={`card ${className}`}><div className="card-head"><h2>{icon && <Icon name={icon} size={16} />}{title}</h2>{actions}</div>{bodyless ? children : <div className="card-body">{children}</div>}</section>);
}

/** Password input with show/hide. Accepts the id/aria props that <Field> injects. */
export function PasswordInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  const [show, setShow] = useState(false);
  return (<div className="pw-wrap"><input {...props} type={show ? "text" : "password"} />
    <button type="button" className="pw-toggle" aria-controls={props.id} title={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)}>{show ? "Hide" : "Show"}</button></div>);
}

/** Search box with an icon. Accepts the id/aria props that <Field> injects. */
export function SearchInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <div className="search-input"><Icon name="search" size={15} /><input type="search" {...props} /></div>;
}

/** Workflow stepper. `current` is the index of the active step; `stopped` marks a cancelled/rejected flow. */
export function Stepper({ steps, current, stopped, label: aria }: { steps: { label: string; skipped?: boolean }[]; current: number; stopped?: boolean; label: string }) {
  return (<ol className="stepper" aria-label={aria}>{steps.map((s, i) => {
    const state = s.skipped ? "skipped" : i < current ? "done" : i === current ? (stopped ? "stopped" : "current") : "";
    return (<li key={s.label} className={state} aria-current={i === current ? "step" : undefined}>
      <span className="dot">{state === "done" ? <Icon name="check" size={14} /> : state === "stopped" ? <Icon name="x" size={13} /> : <span className="xs">{i + 1}</span>}</span>{s.label}</li>);
  })}</ol>);
}
