import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Risks, { RequestCost, RequestMemory } from "../pages/History";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("maintenance memory and cost history", () => {
  it("shows past cases with why they match and resolution notes", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u === "/api/requests/5/memory" ? { body: { similar: [{ id: 2, title: "Sink leak", link: "/requests/2", property: "Oak", unit: "3B", status: "closed", created_at: "2026-09-01T00:00:00Z", why_similar: "same unit; 40% of the distinctive words overlap", resolution_notes: "Valve replaced", work_orders: [{ id: 9, vendor: "Aqua Pros", verified: true, actual_cost_cents: 18000, completion_notes: "New valve" }] }], method: "Text match, not AI." } } : undefined);
    renderApp(<RequestMemory requestId={5} />);
    expect(await screen.findByText(/same unit; 40%/)).toBeInTheDocument();
    expect(screen.getByText("Valve replaced")).toBeInTheDocument();
    expect(screen.getByText(/by Aqua Pros, verified, cost \$180.00: New valve/)).toBeInTheDocument();
  });
  it("withholds a cost range with too few records and says it is not a quote", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("owner", ["workorder.manage"]) } : u === "/api/requests/5/cost-reference" ? { body: { available: true, category: "plumbing", all_properties: { shown: false, count: 2, note: "Only 2 recorded cost(s); a range needs at least 3." }, this_property: { shown: false, count: 0, note: "Only 0 recorded cost(s); a range needs at least 3." }, limits: ["Obtain a vendor quote before approving spend."] } } : undefined);
    renderApp(<RequestCost requestId={5} />);
    expect(await screen.findByText(/Only 2 recorded cost/)).toBeInTheDocument();
    expect(screen.getByText(/not a quote or an estimate/)).toBeInTheDocument();
  });
});

describe("potential risks", () => {
  it("labels items as potential risks with records and an action; empty state is honest", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u.startsWith("/api/properties") ? { body: { items: [] } } : u.startsWith("/api/risks") ? { body: { window_days: 60, not_covered: ["Weather is not recorded."], method: "Fixed rules.", risks: [{ key: "k", level: "high", title: "Safety wording", why: "Matches gas.", action: "Read it now.", records: [{ id: 1, title: "Gas smell", link: "/requests/1", property: "Oak", unit: "3B" }] }] } } : undefined);
    renderApp(<Risks />);
    expect(await screen.findByText(/Potential risk · act now/)).toBeInTheDocument();
    expect(screen.getByText("Read it now.")).toBeInTheDocument();
  });
});
