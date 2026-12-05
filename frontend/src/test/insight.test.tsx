import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Analytics from "../pages/Analytics";
import { Health, HealthDetail } from "../pages/Health";
import { ME, mockFetch, renderApp } from "./helpers";
import { Route, Routes } from "react-router-dom";

afterEach(() => vi.unstubAllGlobals());

const AN = { range: { granularity: "week" }, volume: [{ bucket: "2026-11-02", created: 3, resolved: 1 }, { bucket: "2026-11-09", created: 2, resolved: 2 }],
  totals: { created: 5, resolved: 3, open_now: 4, overdue_now: 1 }, backlog_age: { "0-2 days": 1, "3-7 days": 3 }, resolution: { overall: { n: 2, median: null, mean: null }, by_category: { plumbing: { n: 2, median: null, mean: null } }, by_priority: {} },
  sla_compliance: { met: 2, missed: 0, no_due_date: 1, measured: 2, rate_percent: null, note: "Fewer than 5 resolved requests with a due date, so no rate is shown." },
  categories: [{ category: "plumbing", count: 5, share_percent: 100, previous_period: 2 }], vendors: [], verification: { awaiting: 1, information_requested: 0, verified_in_period: 2, sent_back_in_period: 0, reopened_in_period: 0, hours_completed_to_verified: { n: 0, median: null, mean: null } },
  properties: [], cost: { completed_jobs: 3, jobs_with_actual_cost: 1, total_actual_cents: 12000, estimate_vs_actual: { n: 0 }, note: "Only completed work orders with a recorded actual cost are included." },
  data_quality: { requests_in_view: 5, no_category: 1, no_due_date: 1, completed_without_cost: 2, truncated_at_row_cap: false }, method: "Counts, sums, medians and means of recorded values." };

describe("analytics", () => {
  it("withholds small-sample statistics and states cost coverage", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("owner", ["reports.view", "records.view"]) } : u === "/api/meta" ? { body: { categories: ["plumbing"] } } : u.startsWith("/api/properties") || u.startsWith("/api/vendors") ? { body: { items: [] } } : u.startsWith("/api/analytics") ? { body: AN } : undefined);
    renderApp(<Analytics />);
    expect(await screen.findByText("Requests received")).toBeInTheDocument();
    expect(screen.getByText("Not enough data")).toBeInTheDocument();       // on-time rate withheld
    expect(screen.getAllByText("n=2").length).toBeGreaterThan(0);           // medians withheld, sample size shown
    expect(screen.getByText(/Actual cost recorded on 1 of 3 completed jobs/)).toBeInTheDocument();
    expect(screen.getByText(/2 completed jobs without a cost/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Export/ })).toBeNull();      // no reports.export capability
  });
});

const H = { property_id: 1, property_name: "Oak Plaza", city: "Austin", units: 4, attention_level: "watch", assessed: 7, not_assessed: ["Inspection records"], disclaimer: "A summary of rule results over recorded work. It is not a score.",
  recommended_actions: [{ factor: "Overdue work", status: "watch", action: "Open Operational attention." }],
  factors: [{ key: "overdue", label: "Overdue work", status: "watch", measure: "1 overdue, 0 critically overdue.", rule: "Action if any request is critically overdue.", records: [{ id: 3, title: "Leak", link: "/requests/3", unit_number: "3B", detail: "due Nov 02" }], values: {}, actions: [] },
    { key: "inspections", label: "Inspection records", status: "no_data", measure: "Not assessed: Propvera does not store inspection records.", rule: "x", records: [], values: {}, actions: [] }] };

describe("property health", () => {
  it("detail shows measure, rule, records and what was not assessed, with no score", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u === "/api/properties/1/health" ? { body: H } : undefined);
    renderApp(<Routes><Route path="/property-health/:id" element={<HealthDetail />} /></Routes>, "/property-health/1");
    expect(await screen.findByText("1 overdue, 0 critically overdue.")).toBeInTheDocument();
    expect(screen.getByText(/Action if any request is critically overdue/)).toBeInTheDocument();
    expect(screen.getByText(/Not assessed: Inspection records/)).toBeInTheDocument();
    expect(screen.getByText(/It is not a score/)).toBeInTheDocument();
    expect(screen.queryByText(/\d+\s*\/\s*100/)).toBeNull();
  });
  it("overview lists concerns per property", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u === "/api/property-health" ? { body: { truncated: false, properties: [{ property_id: 1, property_name: "Oak Plaza", city: "Austin", units: 4, attention_level: "action_needed", assessed: 7, concerns: [{ key: "backlog", label: "Maintenance backlog", status: "action", measure: "3 open requests; the oldest is 40 days old." }] }] } } : undefined);
    renderApp(<Health />);
    expect(await screen.findByText("Action needed")).toBeInTheDocument();
    expect(screen.getByText(/the oldest is 40 days old/)).toBeInTheDocument();
  });
});
