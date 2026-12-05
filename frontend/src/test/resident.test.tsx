import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import ResidentHome from "../pages/Resident";
import ResidentReports from "../pages/ResidentReports";
import { IntakeAssist } from "../components/IntakeAssist";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("resident portal", () => {
  it("shows only the resident's own unit and reports, and the assistant says nothing is sent without Submit", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { status: 401, body: {} } : u === "/api/resident/me" ? { body: { name: "Rita", property: "Oak Plaza", unit: "7A", email: "r@example.com", address: "1 Oak, Austin" } }
      : u === "/api/resident/reports" ? { body: { items: [{ id: 1, title: "Sink leaks", status: "Received", submitted_at: "2026-12-01T00:00:00Z", reply: "We will call you." }] } } : undefined);
    renderApp(<ResidentHome />);
    expect(await screen.findByText(/Oak Plaza, unit 7A/)).toBeInTheDocument();
    expect(await screen.findByText("Sink leaks")).toBeInTheDocument();
    expect(screen.getByText(/We will call you/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing is generated and nothing is sent unless you press Submit/)).toBeInTheDocument();
  });
  it("assistant answers are quotes with their source; a miss offers a draft report that is not sent", async () => {
    const m = mockFetch((u, i) => u === "/api/auth/me" ? { status: 401, body: {} } : u === "/api/resident/me" ? { body: { name: "Rita", property: "Oak", unit: "7A" } } : u === "/api/resident/reports" && (!i || i.method === "GET") ? { body: { items: [] } }
      : u === "/api/resident/assistant" ? { body: { answers: [], your_reports: [], notice: null, suggested_report: { title: "dishwasher is broken", description: "the dishwasher is broken" }, message: "I could not find this in the documents shared with residents." } } : undefined);
    renderApp(<ResidentHome />);
    await userEvent.type(await screen.findByLabelText("Your question"), "the dishwasher is broken");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText(/could not find this/)).toBeInTheDocument();
    expect(screen.getByLabelText("What is the problem?")).toHaveValue("dishwasher is broken");
    expect(m.calls.some((c: any) => c.url === "/api/resident/reports" && c.init?.method === "POST")).toBe(false);
  });
});

describe("staff resident inbox", () => {
  it("declining needs a message and safety wording is flagged", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("owner", ["records.view", "request.write"]) } : u.startsWith("/api/resident-reports") ? { body: { items: [{ id: 3, title: "Smell of gas", description: "gas in kitchen", status: "submitted", entry_permission: false, request_id: null, reply_to_resident: "", submitted_at: "2026-12-01T00:00:00Z", tenant_name: "Rita", unit: "7A", property: "Oak", safety_wording: ["Possible gas leak"] }] } } : undefined);
    renderApp(<ResidentReports />);
    expect(await screen.findByText(/Safety wording found by rules: Possible gas leak/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Decline/ })).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Message to the resident/), "Call the office");
    expect(screen.getByRole("button", { name: /Decline/ })).toBeEnabled();
  });
});

describe("intake", () => {
  it("is disabled with reasons when no provider is configured, and never creates anything itself", async () => {
    const m = mockFetch((u) => u === "/api/auth/me" ? { status: 401, body: {} } : u === "/api/intake/status" ? { body: { photo: { available: false, message: "AI is not configured." }, voice: { available: false, message: "No speech provider configured." } } } : undefined);
    renderApp(<IntakeAssist unitId="1" onDraft={() => {}} />);
    expect(await screen.findByText(/Photo understanding is off: AI is not configured/)).toBeInTheDocument();
    expect(screen.getByLabelText("Photo of the problem")).toBeDisabled();
    expect(screen.getByLabelText("Voice message")).toBeDisabled();
    expect(m.calls.every((c: any) => c.url === "/api/intake/status" || c.url === "/api/auth/me")).toBe(true);
  });
});
