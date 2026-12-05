import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, get, onUnauthorized, post, type R } from "./api";

type Me = R & { user: R; org: R; role: string; role_label: string; capabilities: string[]; memberships: R[] };
type Ctx = {
  me: Me | null; loading: boolean; ready: boolean; sessionExpired: boolean;
  can: (cap: string) => boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (v: R) => Promise<void>;
  logout: () => Promise<void>;
  switchOrg: (orgId: number) => Promise<void>;
  refresh: () => Promise<void>;
  setMe: (m: Me) => void;
};
const AuthCtx = createContext<Ctx>(null as unknown as Ctx);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const [sessionExpired, setExpired] = useState(false);

  const refresh = useCallback(async () => {
    try { setMe(await get<Me>("/api/auth/me")); }
    catch (e) { if (!(e instanceof ApiError) || e.status !== 401) console.error(e); setMe(null); }
    finally { setReady(true); }
  }, []);
  useEffect(() => { refresh(); }, [refresh]);
  useEffect(() => onUnauthorized(() => { setMe((cur) => { if (cur) setExpired(true); return null; }); }), []);

  const value = useMemo<Ctx>(() => ({
    me, loading: !ready, ready, sessionExpired,
    can: (cap) => !!me?.capabilities.includes(cap),
    login: async (email, password) => { const m = await post<Me>("/api/auth/login", { email, password }); setExpired(false); setMe(m); },
    signup: async (v) => { const m = await post<Me>("/api/auth/signup", v); setExpired(false); setMe(m); },
    logout: async () => { try { await post("/api/auth/logout"); } finally { setMe(null); setExpired(false); } },
    switchOrg: async (orgId) => { const m = await post<Me>("/api/auth/switch-org", { org_id: orgId }); setMe(m); },
    refresh, setMe,
  }), [me, ready, sessionExpired, refresh]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}
