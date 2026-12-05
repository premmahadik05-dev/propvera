import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Route, Routes } from "react-router-dom";
import Login from "../pages/Login";
import RequestDetail from "../pages/RequestDetail";
import Approvals from "../pages/Approvals";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("Login", () => {
  it("signs in with the cookie flow (no token stored in the page) and shows server errors", async () => {
    let attempts = 0;
    const { calls } = mockFetch((url) => {
      if (url === "/api/auth/me") return { status: 401, body: { detail: "Not signed in" } };
      if (url === "/api/public/config") return { body: { demo_mode: false } };
      if (url === "/api/auth/login") { attempts++; return { status: 401, body: { detail: "Email or password is incorrect" } }; }
    });
    renderApp(<Login />);
    await userEvent.type(await screen.findByLabelText("Email Address"), "a@b.example.com"); await userEvent.type(screen.getByLabelText("Password"), "wrong-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign In" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect");
    expect(attempts).toBe(1); expect(JSON.parse(calls.find((c) => c.url === "/api/auth/login")!.init!.body as string)).toEqual({ email: "a@b.example.com", password: "wrong-password" });
    expect(localStorage.length).toBe(0); expect(sessionStorage.length).toBe(0);
  });
  it("switches to the sign-up form and explains the password rule", async () => {
    mockFetch((url) => url === "/api/auth/me" ? { status: 401, body: {} } : { body: { demo_mode: true } });
    renderApp(<Login />);
    await userEvent.click(await screen.findByRole("button", { name: "Create an organization" }));
    expect(screen.getByLabelText("Organization name")).toBeInTheDocument(); expect(screen.getByText(/At least 10 characters/)).toBeInTheDocument();
  });
});

const REQUEST = (over: object = {}) => ({ id: 5, title: "Smell of gas", description: "Gas near the stove", status: "under_review", priority: null, category: null, source: "phone", entry_permission: false, due_date: null, is_overdue: false,
  unit_id: 1, unit_number: "3B", property_id: 1, property_name: "Oak", tenant_id: null, tenant_name: null, work_orders: [], timeline: [], created_at: new Date().toISOString(),
  ai_status: "succeeded", ai_provider: "stub", ai_model: "stub", ai_error: null, ai_ran_at: new Date().toISOString(), ai_overridden: null,
  ai_result: { summary: "Gas smell", category: "plumbing", category_confidence: "high", suggested_priority: "emergency", priority_reasoning: "gas", recommended_trade: "plumber", safety_concern: true, safety_notes: "Possible gas leak", flagged: true, flag_explanation: "", facts: [], missing_information: [], follow_up_questions: [], uncertain_classifications: [], confidence: "high" }, ...over });

function requestRoutes(req = REQUEST()) {
  return (url: string, init?: RequestInit) => {
    if (url === "/api/auth/me") return { body: ME() };
    if (url === "/api/meta") return { body: { ai: { configured: true }, categories: ["plumbing", "electrical"], priorities: ["emergency", "high", "normal", "low"], trades: [] } };
    if (url === "/api/requests/5" && (!init?.method || init.method === "GET")) return { body: req };
    if (url.startsWith("/api/communications")) return { body: { items: [] } };
    if (url.startsWith("/api/attachments")) return { body: [] };
  };
}
const detail = () => renderApp(<Routes><Route path="/requests/:id" element={<RequestDetail />} /></Routes>, "/requests/5");

describe("RequestDetail review form", () => {
  it("does not apply AI output until a person approves; approve is disabled until both fields are chosen", async () => {
    mockFetch(requestRoutes()); detail();
    expect(await screen.findByRole("heading", { level: 1, name: "Smell of gas" })).toBeInTheDocument();
    expect(screen.getAllByText("Not set").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "Approve request" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /Use these suggestions/ }));
    expect(screen.getByLabelText("Category")).toHaveValue("plumbing"); expect(screen.getByLabelText("Priority")).toHaveValue("emergency");
    expect(screen.getByRole("button", { name: "Approve request" })).toBeEnabled();
  });
  it("asks for a written reason when choosing a lower priority than the AI urgent flag", async () => {
    mockFetch(requestRoutes()); detail(); await screen.findByRole("heading", { level: 1, name: "Smell of gas" });
    await userEvent.selectOptions(screen.getByLabelText("Category"), "plumbing"); await userEvent.selectOptions(screen.getByLabelText("Priority"), "normal");
    expect(screen.getByText(/Reason for the lower priority \(required\)/)).toBeInTheDocument();
  });
  it("posts the human decision to the review endpoint", async () => {
    let posted: any = null;
    mockFetch((url, init) => { if (url === "/api/requests/5/review") { posted = JSON.parse(init!.body as string); return { body: REQUEST({ status: "approved", category: "plumbing", priority: "emergency" }) }; } return requestRoutes()(url, init); });
    detail(); await screen.findByRole("heading", { level: 1, name: "Smell of gas" });
    await userEvent.click(screen.getByRole("button", { name: /Use these suggestions/ })); await userEvent.click(screen.getByRole("button", { name: "Approve request" }));
    await waitFor(() => expect(posted).toEqual({ category: "plumbing", priority: "emergency", note: "" }));
  });
  it("hides review and cancel controls from a read-only role", async () => {
    mockFetch((url, init) => url === "/api/auth/me" ? { body: ME("staff", ["records.view"]) } : requestRoutes()(url, init)); detail();
    await screen.findByRole("heading", { level: 1, name: "Smell of gas" });
    expect(screen.queryByRole("button", { name: "Approve request" })).not.toBeInTheDocument(); expect(screen.queryByRole("button", { name: "Cancel request" })).not.toBeInTheDocument(); expect(screen.queryByRole("button", { name: "Classify with AI" })).not.toBeInTheDocument();
  });
  it("shows a retry state when the request cannot be loaded", async () => {
    mockFetch((url, init) => url === "/api/requests/5" ? { status: 404, body: { detail: "Request not found" } } : requestRoutes()(url, init)); detail();
    expect(await screen.findByText(/Request not found/)).toBeInTheDocument(); expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

describe("Approvals", () => {
  const item = (over: object = {}) => ({ id: 1, status: "pending", reason: "Over threshold", payload: { vendor_name: "Aqua Pros", estimated_cost_cents: 72000, note: "" }, work_order_id: 9, request_title: "Leak", property_name: "Oak", unit_number: "3B", requested_by_id: 1, requested_by_name: "Me", created_at: new Date().toISOString(), ...over });
  it("blocks approving your own request but allows rejecting", async () => {
    mockFetch((url) => url === "/api/auth/me" ? { body: ME("property_manager", ["records.view", "spend.approve"]) } : url.startsWith("/api/approvals") ? { body: { items: [item()], total: 1, page: 1, page_size: 15 } } : undefined);
    renderApp(<Approvals />);
    expect(await screen.findByText(/someone else must approve it/)).toBeInTheDocument(); expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled(); expect(screen.getByRole("button", { name: "Reject" })).toBeEnabled();
  });
  it("explains to roles without spend authority", async () => {
    mockFetch((url) => url === "/api/auth/me" ? { body: ME("maintenance_coordinator") } : url.startsWith("/api/approvals") ? { body: { items: [item({ requested_by_id: 2 })], total: 1, page: 1, page_size: 15 } } : undefined);
    renderApp(<Approvals />);
    expect(await screen.findByText(/Only a property manager, administrator or owner/)).toBeInTheDocument(); expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });
  it("requires a reason to reject", async () => {
    mockFetch((url) => url === "/api/auth/me" ? { body: ME("owner", ["records.view", "spend.approve"]) } : url.startsWith("/api/approvals") ? { body: { items: [item({ requested_by_id: 2 })], total: 1, page: 1, page_size: 15 } } : undefined);
    renderApp(<Approvals />); await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
    const dialog = screen.getByRole("dialog"); expect(dialog.querySelector("button[form=decide]")).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Reason \(required\)/), "Too expensive"); expect(dialog.querySelector("button[form=decide]")).toBeEnabled();
  });
});
