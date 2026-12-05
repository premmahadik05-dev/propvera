import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AICenter from "../pages/AICenter";
import Copilot from "../pages/Copilot";
import { RequestIntel } from "../components/RequestIntel";
import { VendorMatches } from "../components/VendorMatches";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const CC = (over: Record<string, unknown> = {}) => ({
  provider: { name: "anthropic", model: "m", configured: false, message: "AI is not configured. Add ANTHROPIC_API_KEY to the .env file.", is_test_stub: false }, live_check: null, live_summary: "AI not configured",
  features: [
    { key: "rule_triage", name: "Rule-based triage", description: "d", needs_ai: false, implemented: true, enabled: true, configured: true, integration_tests: "passed (deterministic, no provider)", live: "not_applicable", status_label: "Implemented. Integration tests passed. Works without AI.", can_switch: null },
    { key: "ai_classification", name: "AI request classification", description: "d", needs_ai: true, implemented: true, enabled: true, configured: false, integration_tests: "passed against a local fake provider", live: "not_tested", status_label: "Not configured (no API key)", can_switch: "classification" }],
  not_built: [{ key: "multimodal", name: "Photo and audio understanding", description: "Not read by any model", status_label: "Not built" }], switches: {}, usage_last_30_days: { ai_classifications_succeeded: 0, ai_classifications_failed: 0 }, disclaimer: "Integration tests use a local fake provider.", can_manage: true, ...over });

describe("AI Control Center", () => {
  it("shows honest not-configured status, not-built items, and never says live-tested", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("owner", ["org.manage", "records.view"]) } : u === "/api/ai/control-center" ? { body: CC() } : undefined);
    renderApp(<AICenter />);
    expect(await screen.findByTestId("live-summary")).toHaveTextContent("AI not configured");
    expect(screen.getByText("Not configured (no API key)")).toBeInTheDocument();
    expect(screen.getByText(/Works without AI/)).toBeInTheDocument();
    expect(screen.getByText("Photo and audio understanding")).toBeInTheDocument();
    expect(screen.queryByText(/tested successfully/i)).toBeNull();
    expect(screen.getByRole("button", { name: "Run live check" })).toBeDisabled();
  });
  it("switch calls the server and a read-only role cannot toggle", async () => {
    const m = mockFetch((u, i) => u === "/api/auth/me" ? { body: ME("staff", ["records.view"]) } : u === "/api/ai/control-center" ? { body: CC({ can_manage: false }) } : i?.method === "PUT" ? { body: CC() } : undefined);
    renderApp(<AICenter />);
    const box = await screen.findByLabelText("AI request classification on or off");
    expect(box).toBeDisabled(); expect(screen.queryByRole("button", { name: "Run live check" })).toBeNull();
    expect(m.calls.some((c) => c.init?.method === "PUT")).toBe(false);
  });
  it("live check result is shown as tested only when the server says so", async () => {
    let done = false;
    mockFetch((u, i) => u === "/api/auth/me" ? { body: ME("owner", ["org.manage", "records.view"]) } : u === "/api/ai/live-check" && i?.method === "POST" ? (done = true, { body: {} }) : u === "/api/ai/control-center"
      ? { body: done ? CC({ provider: { name: "anthropic", model: "m", configured: true, message: "ok", is_test_stub: false }, live_summary: "Live AI tested successfully", live_check: { ok: true, model: "m", when: new Date().toISOString(), error_code: "" } }) : CC({ provider: { name: "anthropic", model: "m", configured: true, message: "ok", is_test_stub: false }, live_summary: "Live AI not yet tested" }) } : undefined);
    renderApp(<AICenter />);
    expect(await screen.findByTestId("live-summary")).toHaveTextContent("Live AI not yet tested");
    fireEvent.click(screen.getByRole("button", { name: "Run live check" }));
    await waitFor(() => expect(screen.getByTestId("live-summary")).toHaveTextContent("Live AI tested successfully"));
  });
});

describe("Copilot page", () => {
  it("asks once, shows the answer with links, data used and limits; blocks double submit", async () => {
    const m = mockFetch((u, i) => u === "/api/auth/me" ? { body: ME() } : u === "/api/copilot/suggestions" ? { body: { suggestions: ["Show the current maintenance backlog."], intents: {} } }
      : u === "/api/copilot/ask" && i?.method === "POST" ? { body: { intent: "backlog", intent_label: "Current backlog", routed_by: "keyword rules", answer: "There are 3 open requests.", columns: ["Status", "Requests"], rows: [{ Status: "new", Requests: 3, link: "/requests" }], data_used: ["3 requests"], limitations: ["Organization only"] } } : undefined);
    renderApp(<Copilot />);
    fireEvent.change(await screen.findByLabelText("Your question"), { target: { value: "backlog please" } });
    const b = screen.getByRole("button", { name: "Ask" }); fireEvent.click(b); fireEvent.click(b);
    expect(await screen.findByText("There are 3 open requests.")).toBeInTheDocument();
    expect(screen.getByText("3 requests")).toBeInTheDocument(); expect(screen.getByText("Organization only")).toBeInTheDocument(); expect(screen.getByRole("link", { name: "new" })).toHaveAttribute("href", "/requests");
    expect(m.calls.filter((c) => c.url === "/api/copilot/ask").length).toBe(1);
  });
  it("shows an error state when the server refuses", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u === "/api/copilot/suggestions" ? { body: { suggestions: [], intents: {} } } : u === "/api/copilot/ask" ? { status: 403, body: { detail: "Your role cannot do this" } } : undefined);
    renderApp(<Copilot />);
    fireEvent.change(await screen.findByLabelText("Your question"), { target: { value: "backlog please" } }); fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText(/cannot do this/)).toBeInTheDocument();
  });
});

describe("Triage and vendor panels", () => {
  it("shows rule signals with explanations, missing info and duplicates, labelled as no AI", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u === "/api/requests/5/intelligence" ? { body: { triage: { method: "m", suggested_priority: "emergency", safety_concern: true, signals: [{ id: "gas", label: "Possible gas leak", priority: "emergency", safety: true, explanation: "Gas can leak." }], areas: ["kitchen"], components: [], missing_information: ["Which room?"], next_action: "Escalate now", requires_human_review: true, note: "Keyword rules suggest only." }, duplicates: [{ id: 2, title: "Same leak", link: "/requests/2", reason: "Same unit" }], duplicate_note: "Not AI." } } : undefined);
    renderApp(<RequestIntel requestId={5} />);
    expect(await screen.findByText("Possible gas leak")).toBeInTheDocument();
    expect(screen.getByText("Rule-based, no AI")).toBeInTheDocument(); expect(screen.getByText("Gas can leak.")).toBeInTheDocument(); expect(screen.getByText("Which room?")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Same leak/ })).toHaveAttribute("href", "/requests/2"); expect(screen.getByText("Escalate now")).toBeInTheDocument();
  });
  it("vendor matches explain themselves and only select, never assign", async () => {
    const m = mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u === "/api/requests/5/vendor-matches" ? { body: { recommended: [{ vendor_id: 9, name: "Aqua", score: 70, points: { Trade: 40 }, why: ["Lists the right trade"], scheduling: [], availability_note: null }], alternatives: [], notes: [], basis: { approval: "Nothing is assigned here.", does_not_use: ["ratings"] } } } : undefined);
    const chosen: number[] = [];
    renderApp(<VendorMatches requestId={5} chosen="" onChoose={(id) => chosen.push(id)} />);
    expect(await screen.findByText(/Best match: Aqua/)).toBeInTheDocument(); expect(screen.getByText("Lists the right trade")).toBeInTheDocument(); expect(screen.getByText(/not AI/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Select Aqua" })); expect(chosen).toEqual([9]);
    expect(m.calls.every((c) => !c.init?.method || c.init.method === "GET")).toBe(true);
  });
  it("says why when there are no matches", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u.endsWith("/vendor-matches") ? { body: { recommended: [], alternatives: [], notes: ["No active vendor in your directory lists a matching trade."], basis: { approval: "x", does_not_use: [] } } } : undefined);
    renderApp(<VendorMatches requestId={5} chosen="" onChoose={() => {}} />);
    expect(await screen.findByText(/No active vendor/)).toBeInTheDocument();
  });
});
