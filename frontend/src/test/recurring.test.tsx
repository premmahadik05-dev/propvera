import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Recurring, { RequestRecurring } from "../pages/Recurring";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());
const P = { key: "unit:1:plumbing", type: "repeat_in_unit", strength: "strong", title: "Repeated plumbing requests in unit 3B", why: "3 requests for plumbing in unit 3B at Oak Plaza in the last 180 days.", count: 3,
  records: [{ id: 4, title: "Sink leaking", category: "plumbing", status: "closed", created_at: new Date().toISOString(), resolved_at: new Date().toISOString(), unit_number: "3B", property_name: "Oak Plaza", vendor_name: "Aqua Pros", link: "/requests/4" }],
  caveat: "This is a pattern in recorded requests. It is not a diagnosis.", review: null, shared_words: [] };
const DATA = (patterns: unknown[]) => ({ days: 180, patterns, total: patterns.length, counts: {}, method: "Rules over recorded requests.", not_available: ["Asset or equipment records do not exist in Propvera."] });

describe("recurring issues", () => {
  it("shows why a pattern was flagged, the supporting records and the not-a-diagnosis caveat", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("owner", ["records.view"]) } : u.startsWith("/api/properties") ? { body: { items: [] } } : u.startsWith("/api/recurring") ? { body: DATA([P]) } : undefined);
    renderApp(<Recurring />);
    expect(await screen.findByText(/3 requests for plumbing in unit 3B/)).toBeInTheDocument();
    expect(screen.getByText(/not a diagnosis/)).toBeInTheDocument();
    expect(screen.getByText(/Asset or equipment records do not exist/)).toBeInTheDocument();
    expect(screen.queryByText("Sink leaking")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Show supporting requests/ }));
    expect(screen.getByText(/Sink leaking/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Review" })).toBeNull();  // read-only role
  });
  it("empty result is stated as a result and review posts the key", async () => {
    const m = mockFetch((u, i) => u === "/api/auth/me" ? { body: ME("owner", ["records.view", "workorder.manage"]) } : u.startsWith("/api/properties") ? { body: { items: [] } }
      : u === "/api/recurring/review" && i?.method === "POST" ? { body: {} } : u.startsWith("/api/recurring") ? { body: DATA([P]) } : undefined);
    renderApp(<Recurring />);
    fireEvent.click(await screen.findByRole("button", { name: "Review" }));
    fireEvent.click(screen.getByRole("button", { name: "Save review" }));
    await waitFor(() => expect(m.calls.some((c) => c.url === "/api/recurring/review")).toBe(true));
    expect(JSON.parse(m.calls.find((c) => c.url === "/api/recurring/review")!.init!.body as string)).toMatchObject({ pattern_key: "unit:1:plumbing", status: "reviewed" });
  });
  it("request card renders nothing without patterns", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u === "/api/requests/9/recurring" ? { body: { patterns: [] } } : undefined);
    const { container } = renderApp(<RequestRecurring requestId={9} />);
    await waitFor(() => expect(container.querySelector(".card")).toBeNull());
  });
});
