import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DemoForm, validate } from "../components/DemoForm";
import Landing from "../pages/Landing";
import { Leads, LeadDetail } from "../pages/Leads";
import { Route, Routes } from "react-router-dom";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());
const FORM = "/api/public/demo-request/form"; const SUBMIT = "/api/public/demo-request";
const fill = (over: Record<string, string> = {}) => {
  const v = { "Full name": "Dana Rivers", "Business email": "dana@acme.example.com", "Company / organization": "Acme Homes", "Message / requirements": "We manage 40 homes and want a demo.", ...over };
  for (const [l, val] of Object.entries(v)) fireEvent.change(screen.getByLabelText(new RegExp(l)), { target: { value: val } });
};

describe("DemoForm", () => {
  it("validate() mirrors the server rules", () => {
    expect(Object.keys(validate({ name: "", email: "x", company: "", job_title: "", property_count: "0", message: "hi" })).sort()).toEqual(["company", "email", "message", "name", "property_count"]);
    expect(validate({ name: "Dan", email: "a@b.co", company: "Ac", job_title: "", property_count: "", message: "ten chars!!" })).toEqual({});
  });
  it("shows validation errors and sends nothing when the form is invalid", async () => {
    const m = mockFetch((u) => u === FORM ? { body: { token: "t".repeat(20) } } : undefined);
    renderApp(<DemoForm />);
    fireEvent.click(screen.getByRole("button", { name: "Request a Demo" }));
    expect(await screen.findByText(/enter your full name/)).toBeInTheDocument();
    expect(screen.getByText(/enter your business email/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Full name/)).toHaveAttribute("aria-invalid", "true");
    expect(m.calls.some((c) => c.url === SUBMIT)).toBe(false);
  });
  it("submits once (double click), then shows a confirmation", async () => {
    const m = mockFetch((u) => u === FORM ? { body: { token: "t".repeat(20) } } : u === SUBMIT ? { status: 201, body: { received: true } } : undefined);
    renderApp(<DemoForm />);
    fill();
    const btn = screen.getByRole("button", { name: "Request a Demo" });
    fireEvent.click(btn); fireEvent.click(btn);
    expect(await screen.findByText(/Your request is in/)).toBeInTheDocument();
    const posts = m.calls.filter((c) => c.url === SUBMIT);
    expect(posts.length).toBe(1);
    const body = JSON.parse(String(posts[0].init!.body));
    expect(body).toMatchObject({ name: "Dana Rivers", email: "dana@acme.example.com", company: "Acme Homes", property_count: null, website: "" });
  });
  it("shows server errors without losing what was typed", async () => {
    mockFetch((u) => u === FORM ? { body: { token: "t".repeat(20) } } : u === SUBMIT ? { status: 429, body: { code: "email_limit", message: "Already have several" } } : undefined);
    renderApp(<DemoForm />); fill();
    fireEvent.click(screen.getByRole("button", { name: "Request a Demo" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByLabelText(/Full name/)).toHaveValue("Dana Rivers");
    expect(screen.getByRole("button", { name: "Request a Demo" })).not.toBeDisabled();
  });
  it("maps server field errors onto the fields", async () => {
    mockFetch((u) => u === FORM ? { body: { token: "t".repeat(20) } } : u === SUBMIT ? { status: 422, body: { errors: [{ field: "email", message: "value is not a valid email address" }] } } : undefined);
    renderApp(<DemoForm />); fill();
    fireEvent.click(screen.getByRole("button", { name: "Request a Demo" }));
    expect(await screen.findByText(/not a valid email/)).toBeInTheDocument();
  });
  it("reports a network failure and can retry", async () => {
    let up = false;
    mockFetch((u) => { if (u === FORM) return { body: { token: "t".repeat(20) } }; if (u === SUBMIT) { if (!up) throw new Error("offline"); return { status: 201, body: {} }; } });
    renderApp(<DemoForm />); fill();
    fireEvent.click(screen.getByRole("button", { name: "Request a Demo" }));
    expect(await screen.findByText(/Cannot reach the Propvera server/)).toBeInTheDocument();
    up = true; fireEvent.click(screen.getByRole("button", { name: "Request a Demo" }));
    expect(await screen.findByText(/Your request is in/)).toBeInTheDocument();
  });
  it("sends the honeypot value so the server can drop it, and hides it from assistive tech", async () => {
    renderApp(<DemoForm />);
    const hp = document.querySelector('input[name="website"]')!;
    expect(hp.closest("[aria-hidden=true]")).toBeTruthy(); expect(hp).toHaveAttribute("tabindex", "-1");
  });
});

describe("Landing demo CTA", () => {
  it("has no placeholder contact text and every Request a Demo link reaches the real form", () => {
    mockFetch((u) => u === "/api/auth/me" ? { status: 401, body: {} } : u === FORM ? { body: { token: "t".repeat(20) } } : undefined);
    const { container } = renderApp(<Landing />);
    expect(container.textContent).not.toMatch(/placeholder/i);
    const links = [...container.querySelectorAll("a")].filter((a) => /Request a (D|d)emo/.test(a.textContent || ""));
    expect(links.length).toBeGreaterThanOrEqual(3);
    for (const a of links) { expect(a.getAttribute("href")).toBe("#demo"); }
    expect(container.querySelector("#contact form.demo-form")).toBeTruthy();
  });
});

describe("Lead admin screens", () => {
  const item = { id: 7, name: "Dana Rivers", email: "dana@acme.example.com", company: "Acme", job_title: "", property_count: 40, status: "new", created_at: new Date().toISOString(), updated_at: new Date().toISOString(), snippet: "hi" };
  it("lists leads, with status counts and a filter", async () => {
    const m = mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u.startsWith("/api/leads?") ? { body: { items: [item], total: 1, page: 1, per_page: 25, counts: { new: 1, contacted: 0, qualified: 0, closed: 0 } } } : undefined);
    renderApp(<Leads />);
    expect(await screen.findByText("Dana Rivers")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "contacted" } });
    await waitFor(() => expect(m.calls.some((c) => c.url.includes("status=contacted"))).toBe(true));
  });
  it("saves a status change and notes", async () => {
    const detail = { ...item, message: "Please call", internal_notes: "" };
    const m = mockFetch((u, i) => u === "/api/auth/me" ? { body: ME() } : u === "/api/leads/7" && i?.method === "PATCH" ? { body: { ...detail, status: "contacted" } } : u === "/api/leads/7" ? { body: detail } : undefined);
    renderApp(<Routes><Route path="/leads/:id" element={<LeadDetail />} /></Routes>, "/leads/7");
    expect(await screen.findByText("Please call")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "contacted" } });
    await waitFor(() => expect(m.calls.some((c) => c.init?.method === "PATCH" && String(c.init.body).includes("contacted"))).toBe(true));
    fireEvent.change(screen.getByLabelText(/Internal notes/), { target: { value: "Called" } });
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    await waitFor(() => expect(m.calls.some((c) => c.init?.method === "PATCH" && String(c.init.body).includes("Called"))).toBe(true));
  });
  it("shows an error state when the server refuses (not authorised)", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME() } : u.startsWith("/api/leads") ? { status: 403, body: { detail: "Only the platform administrator can view demo requests" } } : undefined);
    renderApp(<Leads />);
    expect(await screen.findByText(/Only the platform administrator/)).toBeInTheDocument();
  });
});
