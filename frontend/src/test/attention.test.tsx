import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Attention, { why } from "../pages/Attention";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const ITEM = { id: 7, kind: "overdue", kind_label: "Overdue", severity: "critical", peak_severity: "critical", request_id: 3, request_title: "No heat", priority: "emergency",
  property_name: "Oak Plaza", unit_number: "3B", vendor_name: "Aqua Pros", first_seen_at: new Date().toISOString(), acknowledged_at: null, link: "/requests/3",
  evidence: { hours_over: 12.5, due_date: new Date().toISOString(), priority: "emergency", escalate_to: "Property manager or owner, today" }, recommendation: "Call Aqua Pros now." };
const ATT = (items: unknown[] = [ITEM], rate: number | null = null) => ({ scanned_at: new Date().toISOString(), sort: "Sorted by severity (critical first), then request priority.",
  counts: { total: items.length, by_severity: { critical: items.length, warning: 0, notice: 0 }, by_kind: {} }, items, truncated: false, by_property: [], compliance_days: 30,
  delayed_vendors: [{ vendor_id: 1, vendor_name: "Aqua Pros", open_alerts: 1, kinds: ["Overdue"], late_share_percent: null, history_note: "Fewer than 3 completed jobs with a due date in 90 days, so no history rate is shown." }],
  compliance: { met: 0, missed: 0, no_due_date: 0, measured: 0, rate_percent: rate, note: "Fewer than 5 resolved requests with a due date in this period, so no rate is shown." }, policy: {} });

describe("attention", () => {
  it("explains each alert with its measurement and never invents a compliance rate", async () => {
    const m = mockFetch((u, i) => u === "/api/auth/me" ? { body: ME("owner", ["records.view", "workorder.manage"]) } : u.startsWith("/api/properties") ? { body: { items: [] } }
      : u.startsWith("/api/sla/attention") ? { body: ATT() } : u.includes("/acknowledge") && i?.method === "POST" ? { body: {} } : u.startsWith("/api/sla/alerts") ? { body: { items: [], total: 0 } } : undefined);
    renderApp(<Attention />);
    expect(await screen.findByText(/12.5 hours past the due date/)).toBeInTheDocument();
    expect(screen.getByText("Not enough data")).toBeInTheDocument();
    expect(screen.getByText(/Call Aqua Pros now/)).toBeInTheDocument();
    expect(screen.getByText(/no history rate is shown/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Acknowledge" }));
    await waitFor(() => expect(m.calls.some((c) => c.url === "/api/sla/alerts/7/acknowledge")).toBe(true));
  });
  it("read-only roles see no acknowledge button, and an empty list says so", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("staff", ["records.view"]) } : u.startsWith("/api/properties") ? { body: { items: [] } } : u.startsWith("/api/sla/attention") ? { body: ATT([]) } : undefined);
    renderApp(<Attention />);
    expect(await screen.findByText("Nothing needs attention")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Acknowledge" })).toBeNull();
  });
  it("why() words every kind from its evidence", () => {
    expect(why({ kind: "stalled", evidence: { hours_idle: 60, allowed_hours: 24 } })).toMatch(/60 hours/);
    expect(why({ kind: "vendor_not_started", evidence: { visit_time_passed: true } })).toMatch(/scheduled visit time has passed/);
    expect(why({ kind: "due_soon", evidence: { window_used_percent: 90, warn_percent: 75, hours_left: 4 } })).toMatch(/90%/);
  });
});
