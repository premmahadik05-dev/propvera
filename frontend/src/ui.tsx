import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";

// ---------------- formatting ----------------
export const label = (s: string | null | undefined) =>
  s ? s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase()) : "—";
export const money = (cents: number | null | undefined) =>
  cents === null || cents === undefined ? "—" : `$${(cents / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
export const dateTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" }) : "—";
export const date = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "—";
export function timeAgo(iso: string) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}
export const dollarsToCents = (v: string) => Math.round(parseFloat(v || "0") * 100);

// ---------------- data loading ----------------
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  // Always call the latest fn so a reload triggered from an older render uses the current filters.
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const reload = useCallback(() => {
    const id = ++seq.current;
    setLoading(true);
    setError(null);
    fnRef.current()
      .then((d) => id === seq.current && setData(d))
      .catch((e) => id === seq.current && setError(e.message || "Something went wrong"))
      .finally(() => id === seq.current && setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    reload();
  }, [reload]);
  return { data, error, loading, reload, setData };
}

export function useDebounced<T>(value: T, ms = 300) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

// ---------------- toasts ----------------
type Toast = { id: number; kind: "success" | "error" | "info"; text: string };
const ToastCtx = createContext<(kind: Toast["kind"], text: string) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const push = useCallback((kind: Toast["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "error" ? 7000 : 4000);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.kind}`} data-testid={`toast-${t.kind}`}>
            <span>{t.text}</span>
            <button className="toast-x" aria-label="Dismiss" onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))}>×</button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

// ---------------- primitives ----------------
export const Spinner = ({ small }: { small?: boolean }) => <span className={small ? "spinner spinner-sm" : "spinner"} aria-label="Loading" />;

export function Loading({ text = "Loading…" }: { text?: string }) {
  return <div className="loading"><Spinner /> <span>{text}</span></div>;
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="alert alert-error" role="alert">
      <span>{message}</span>
      {onRetry && <button className="btn btn-sm" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><strong>{title}</strong>{children && <div className="muted">{children}</div>}</div>;
}

const STATUS_TONE: Record<string, string> = {
  needs_review: "amber", approved: "blue", rejected: "gray", completed: "green", open: "blue",
  pending_approval: "amber", assigned: "indigo", scheduled: "indigo", in_progress: "teal", on_hold: "gray",
  cancelled: "gray", pending: "amber", active: "green", former: "gray", succeeded: "green", failed: "red", not_run: "gray",
};
const PRIORITY_TONE: Record<string, string> = { emergency: "red", high: "orange", normal: "blue", low: "gray" };

export const StatusBadge = ({ status }: { status: string }) => (
  <span className={`badge badge-${STATUS_TONE[status] || "gray"}`}>{label(status)}</span>
);
export const PriorityBadge = ({ priority }: { priority: string | null | undefined }) =>
  priority ? <span className={`badge badge-${PRIORITY_TONE[priority] || "gray"}`}>{label(priority)}</span> : <span className="muted">—</span>;

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" aria-label="Close" onClick={onClose}>×</button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

/** Confirmation step used before destructive or sensitive actions. */
export function ConfirmDialog({ title, message, confirmText = "Confirm", danger, onConfirm, onClose }: {
  title: string; message: ReactNode; confirmText?: string; danger?: boolean; onConfirm: () => Promise<void>; onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <Modal title={title} onClose={() => !busy && onClose()}>
      <div className="stack">
        <div>{message}</div>
        {err && <ErrorBox message={err} />}
        <div className="row-end">
          <button className="btn" onClick={onClose} disabled={busy}>Cancel</button>
          <button
            className={`btn ${danger ? "btn-danger" : "btn-primary"}`}
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setErr(null);
              try {
                await onConfirm();
                onClose();
              } catch (e: any) {
                setErr(e.message);
                setBusy(false);
              }
            }}
          >
            {busy && <Spinner small />} {confirmText}
          </button>
        </div>
      </div>
    </Modal>
  );
}

export function Field({ label: l, children, hint, htmlFor }: { label: string; children: ReactNode; hint?: string; htmlFor?: string }) {
  return (
    <label className="field" htmlFor={htmlFor}>
      <span className="field-label">{l}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function SubmitButton({ busy, children, className = "btn-primary" }: { busy: boolean; children: ReactNode; className?: string }) {
  return (
    <button type="submit" className={`btn ${className}`} disabled={busy}>
      {busy && <Spinner small />} {children}
    </button>
  );
}

export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total <= pageSize) return <div className="muted small">{total} result{total === 1 ? "" : "s"}</div>;
  return (
    <div className="pager">
      <span className="muted small">{total} results · page {page} of {pages}</span>
      <button className="btn btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
      <button className="btn btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
    </div>
  );
}
