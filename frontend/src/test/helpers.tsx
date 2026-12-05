import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { ReactElement } from "react";
import { vi } from "vitest";
import { AuthProvider } from "../auth";
import { ToastProvider } from "../components/ui";

export type Route = (url: string, init?: RequestInit) => { status?: number; body?: unknown } | undefined;

/** Replace fetch with a router. Unmatched calls fail the test loudly. */
export function mockFetch(route: Route) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const r = route(url, init);
    if (!r) throw new Error(`Unmocked fetch: ${init?.method || "GET"} ${url}`);
    const status = r.status ?? 200;
    return new Response(status === 204 ? null : JSON.stringify(r.body ?? {}), { status, headers: { "content-type": "application/json" } });
  });
  vi.stubGlobal("fetch", fn);
  return { calls, fn };
}

export const ME = (role = "owner", caps: string[] = ["records.view", "request.write", "request.review", "workorder.manage", "comms.draft", "attachment.write"]) => ({
  user: { id: 1, name: "Test User", email: "t@example.com" }, org: { id: 1, name: "Test Org", approval_threshold_cents: 50000 }, role, role_label: role,
  capabilities: caps, memberships: [{ org_id: 1, org_name: "Test Org", role, role_label: role }], notification_prefs: {},
});

export function renderApp(ui: ReactElement, path = "/") {
  return render(<MemoryRouter initialEntries={[path]}><ToastProvider><AuthProvider>{ui}</AuthProvider></ToastProvider></MemoryRouter>);
}
