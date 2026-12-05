import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import Landing from "../pages/Landing";
import Login from "../pages/Login";
import Dashboard from "../pages/Dashboard";
import { Field, PasswordInput, Stepper } from "../components/ui";
import { Donut } from "../components/charts";
import { SITE } from "../site";
import { PHOTOS_AVAILABLE } from "../photoManifest";
import { HeroVisual } from "../components/brand";
import { fireEvent } from "@testing-library/react";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("Landing page", () => {
  it("shows the agreed copy, CTAs and no invented contact details", async () => {
    mockFetch((url) => url === "/api/auth/me" ? { status: 401, body: {} } : undefined);
    renderApp(<Landing />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Intelligent Operations. Exceptional Property Experiences.");
    expect(screen.getAllByRole("link", { name: /Explore Platform/ }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: "Sign In" })[0]).toHaveAttribute("href", "/login");
    expect(screen.getAllByRole("link", { name: "Request a Demo" })[0]).toHaveAttribute("href", "#demo");
    expect(screen.queryByText("Get a Demo")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Get Started with Propvera" })).toHaveAttribute("href", "/login?mode=signup");
    expect(screen.getByRole("link", { name: "Get Started" })).toHaveAttribute("href", "/login?mode=signup");
    expect(screen.getByText("Built for modern residential property operations.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Bring Intelligence to Every Property Operation." })).toBeInTheDocument();
    for (const c of ["Maintenance management", "Vendor coordination", "Scheduling", "Operational visibility", "Reporting", "AI assistance"]) expect(screen.getAllByRole("heading", { name: c }).length).toBeGreaterThan(0);
    for (const t of ["Resident Request", "AI Assistance", "Human Approval", "Work Order", "Vendor Assignment", "Completion Verification"]) expect(screen.getAllByRole("heading", { name: t }).length).toBeGreaterThan(0);
    expect(document.body.textContent).not.toMatch(/Privacy|Terms of/);
    expect(screen.queryByText(/placeholder/i)).toBeNull(); expect(screen.getByRole("button", { name: "Request a Demo" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/@[a-z0-9-]+\.(com|io|ai)\b/i);
  });
});

describe("Photo slots", () => {
  it("shows the SVG skyline when empty, a responsive picture when set, and falls back when the file fails", () => {
    const saved = PHOTOS_AVAILABLE["sheikh-zayed-road"]; delete PHOTOS_AVAILABLE["sheikh-zayed-road"];
    const { container, unmount } = render(<HeroVisual slot="hero" variant="hero" id="t1" />);
    expect(container.querySelector("svg")).toBeTruthy(); expect(container.querySelector("picture")).toBeNull(); unmount();
    PHOTOS_AVAILABLE["sheikh-zayed-road"] = [800, 2880];
    const r = render(<HeroVisual slot="hero" variant="hero" id="t2" />);
    expect(r.container.querySelector('source[type="image/webp"]')?.getAttribute("srcset")).toContain("/images/dubai/sheikh-zayed-road-2880.webp 2880w");
    expect(r.container.querySelector('source[type="image/avif"]')).toBeTruthy();
    const img = screen.getByAltText(SITE.photos.hero.alt); expect(img).toHaveAttribute("src", "/images/dubai/sheikh-zayed-road-2880.webp");
    fireEvent.error(img); expect(r.container.querySelector("svg")).toBeTruthy(); expect(r.container.querySelector("picture")).toBeNull();
    if (saved) PHOTOS_AVAILABLE["sheikh-zayed-road"] = saved; else delete PHOTOS_AVAILABLE["sheikh-zayed-road"];
  });
  it("hero supporting text matches the brief", async () => {
    mockFetch((url) => url === "/api/auth/me" ? { status: 401, body: {} } : undefined);
    renderApp(<Landing />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Intelligent Operations. Exceptional Property Experiences.");
    expect(screen.getByText(/One intelligent platform to manage residential property operations/)).toBeInTheDocument();
  });
});

describe("Sign-in page", () => {
  it("has the welcome headline, password show/hide, and no reset/SSO/remember-me", async () => {
    mockFetch((url) => url === "/api/auth/me" ? { status: 401, body: {} } : { body: { demo_mode: false } });
    renderApp(<Login />, "/login");
    expect(await screen.findByRole("heading", { name: "Welcome Back" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email Address")).toHaveAttribute("type", "email");
    expect(screen.getByRole("button", { name: "Sign In" })).toBeInTheDocument();
    const pw = screen.getByLabelText("Password"); expect(pw).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByRole("button", { name: "Show" })); expect(pw).toHaveAttribute("type", "text");
    await userEvent.click(screen.getByRole("button", { name: "Hide" })); expect(pw).toHaveAttribute("type", "password");
    expect(screen.queryByText(/forgot/i)).not.toBeInTheDocument(); expect(screen.queryByText(/remember me/i)).not.toBeInTheDocument(); expect(screen.queryByText(/single sign-on|SSO|Google/i)).not.toBeInTheDocument();
  });
});

describe("Redesign components", () => {
  it("PasswordInput keeps the Field label connection", () => {
    render(<Field label="Secret"><PasswordInput /></Field>);
    expect(screen.getByLabelText("Secret")).toHaveAttribute("type", "password");
  });
  it("Stepper marks done, current and stopped steps", () => {
    const { container } = render(<Stepper label="Flow" steps={[{ label: "A" }, { label: "B" }, { label: "C" }]} current={1} stopped />);
    const li = container.querySelectorAll("li"); expect(li[0]).toHaveClass("done"); expect(li[1]).toHaveClass("stopped"); expect(li[1]).toHaveAttribute("aria-current", "step");
  });
  it("Donut shows an empty state instead of an invented chart", () => {
    render(<MemoryRouter><Donut items={[]} centerLabel="x" ariaLabel="y" /></MemoryRouter>);
    expect(screen.getByText("Nothing to show yet")).toBeInTheDocument();
  });
});

describe("Dashboard", () => {
  it("renders KPIs from the API values only", async () => {
    const dash = { period_days: 30, totals: { open_requests: 7, awaiting_review: 2, overdue: 1, emergencies: 0, pending_approvals: 3, active_work_orders: 4, awaiting_verification: 1, created_in_period: 9, resolved_in_period: 5, avg_resolution_hours: null },
      by_status: { new: 2, approved: 5 }, by_priority: { high: 2 }, by_category: { plumbing: 3 }, occupancy: { occupied: 3, vacant: 1, unavailable: 0, total: 4 }, vendor_activity: [], trend: [{ date: "2026-12-01", count: 1 }], alerts: [], recent_activity: [] };
    mockFetch((url) => url === "/api/auth/me" ? { body: ME() } : url.startsWith("/api/properties") ? { body: { items: [{ id: 1, name: "Oak" }], total: 1 } } : url.startsWith("/api/dashboard") ? { body: dash } : undefined);
    renderApp(<Dashboard />);
    expect(await screen.findByText("75%")).toBeInTheDocument();
    expect(screen.getByText("Open requests").parentElement).toHaveTextContent("7");
    expect(screen.getByRole("link", { name: /Approvals pending.*3/ })).toHaveAttribute("href", "/approvals");
    expect(screen.getByText("not enough data")).toBeInTheDocument();
    expect(screen.getByText("Nothing urgent right now")).toBeInTheDocument();
  });
});
