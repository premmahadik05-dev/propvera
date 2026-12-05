// API client. Auth is an httpOnly cookie set by the server; JavaScript never sees a token or key.
export type R = Record<string, any>;
export type Page<T = R> = { items: T[]; total: number; page: number; page_size: number };

export class ApiError extends Error {
  status: number;
  code?: string;
  fields: Record<string, string>;
  constructor(status: number, message: string, code?: string, fields: Record<string, string> = {}) {
    super(message);
    this.status = status; this.code = code; this.fields = fields;
  }
}

const TIMEOUT_MS = 30000;
type Listener = () => void;
const unauthorized = new Set<Listener>();
export const onUnauthorized = (fn: Listener) => { unauthorized.add(fn); return () => { unauthorized.delete(fn); }; };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function once(method: string, path: string, body?: unknown, form?: FormData): Promise<Response> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const headers: Record<string, string> = { "X-Propvera-Client": "web" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    return await fetch(path, { method, headers, credentials: "same-origin", signal: ctl.signal,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined) });
  } finally { clearTimeout(timer); }
}

async function toError(res: Response): Promise<ApiError> {
  let data: R = {};
  try { data = await res.json(); } catch { /* not JSON */ }
  const detail = typeof data.detail === "string" ? data.detail : data.message || `Request failed (${res.status})`;
  const fields: Record<string, string> = {};
  for (const e of (data.errors as R[]) || []) if (e.field) fields[e.field] = e.message;
  if (res.status === 429) return new ApiError(429, "Too many requests. Please wait a moment and try again.");
  if (res.status >= 500) return new ApiError(res.status, "Something went wrong on the server. Please try again.", data.code);
  return new ApiError(res.status, detail, data.code, fields);
}

export async function api<T = R>(method: string, path: string, body?: unknown, form?: FormData): Promise<T> {
  let res: Response;
  try {
    res = await once(method, path, body, form);
  } catch (e) {
    // one automatic retry for reads that failed at the network level
    if (method === "GET") {
      await sleep(400);
      try { res = await once(method, path); } catch { throw new ApiError(0, "Cannot reach the Propvera server. Check that it is running."); }
    } else if ((e as Error).name === "AbortError") {
      throw new ApiError(0, "The request took too long. Check whether it went through before trying again.");
    } else {
      throw new ApiError(0, "Cannot reach the Propvera server. Check that it is running.");
    }
  }
  if (!res.ok) {
    const err = await toError(res);
    if (res.status === 401 && !path.startsWith("/api/auth/login") && !path.startsWith("/api/auth/signup")
      && !path.includes("/invitations/by-token")) unauthorized.forEach((f) => f());
    throw err;
  }
  if (res.status === 204) return undefined as T;
  const type = res.headers.get("content-type") || "";
  return (type.includes("json") ? await res.json() : await res.text()) as T;
}

export const get = <T = R>(p: string) => api<T>("GET", p);
export const post = <T = R>(p: string, b: unknown = {}) => api<T>("POST", p, b);
export const put = <T = R>(p: string, b: unknown) => api<T>("PUT", p, b);
export const patch = <T = R>(p: string, b: unknown) => api<T>("PATCH", p, b);
export const del = <T = R>(p: string) => api<T>("DELETE", p);
export const upload = <T = R>(p: string, form: FormData) => api<T>("POST", p, undefined, form);

export function qs(params: Record<string, unknown>): string {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "" && v !== false) u.set(k, String(v));
  const s = u.toString();
  return s ? `?${s}` : "";
}

export const dollars = (cents?: number | null) => cents == null ? "-" : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(cents / 100);
export const toCents = (v: string) => { const n = Math.round(parseFloat(v) * 100); return Number.isFinite(n) ? n : NaN; };
export const fmtDate = (v?: string | null) => v ? new Date(v).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "-";
export const fmtDateTime = (v?: string | null) => v ? new Date(v).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "-";
export const label = (s?: string | null) => s ? s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()) : "-";
export function ago(v?: string | null) {
  if (!v) return "-";
  const m = Math.round((Date.now() - new Date(v).getTime()) / 60000);
  if (m < 1) return "just now"; if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60); if (h < 48) return `${h} h ago`;
  return fmtDate(v);
}
