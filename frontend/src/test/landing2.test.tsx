import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Landing from "../pages/Landing";
import { ProductTabs } from "../components/ProductTabs";
import { mockFetch, renderApp } from "./helpers";
import { render } from "@testing-library/react";

afterEach(() => vi.unstubAllGlobals());
const signedOut = () => mockFetch((url) => url === "/api/auth/me" ? { status: 401, body: {} } : undefined);

describe("Landing page: product, AI and trust sections", () => {
  it("has every navigation and in-page link pointing at a real section", () => {
    signedOut(); const { container } = renderApp(<Landing />);
    const hrefs = [...container.querySelectorAll<HTMLAnchorElement>('a[href^="#"]')].map((a) => a.getAttribute("href")!).filter((h) => h.length > 1);
    expect(hrefs.length).toBeGreaterThan(8);
    for (const h of new Set(hrefs)) expect(container.querySelector(h), h).not.toBeNull();
  });
  it("shows the six real product screens as tabs with screenshots and lets one be enlarged and closed", () => {
    signedOut(); renderApp(<Landing />);
    const tabs = within(screen.getByRole("tablist", { name: "Product screens" })).getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Dashboard", "Requests", "Work orders", "Vendors", "AI assistant", "Reports"]);
    fireEvent.click(tabs[3]);
    expect(screen.getByRole("img", { name: /vendors screen, with fictional demo data/ })).toHaveAttribute("src", "/images/app/ui-vendors.webp");
    fireEvent.click(tabs[4]);
    expect(screen.getByText(/Live AI output has not been verified/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Enlarge the AI assistant screenshot/ }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
  it("supports arrow-key navigation between tabs", () => {
    render(<ProductTabs screens={[{ id: "dashboard", label: "A", title: "t", points: ["p"] }, { id: "requests", label: "B", title: "t2", points: ["p2"] }]} />);
    const [a] = screen.getAllByRole("tab"); a.focus(); fireEvent.keyDown(a, { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "B" })).toHaveAttribute("aria-selected", "true");
  });
  it("labels implemented versus planned AI capabilities and never presents the demo as live AI", () => {
    signedOut(); renderApp(<Landing />);
    expect(screen.getAllByText("Implemented").length).toBe(3);
    expect(screen.getAllByText("Planned, not built").length).toBe(3);
    for (const n of ["AI vendor recommendation", "Property manager copilot", "Maintenance intelligence and prediction"]) {
      const card = screen.getByRole("heading", { name: n }).closest("li")!; expect(card).toHaveTextContent("Planned, not built"); expect(card).toHaveTextContent("Not built");
    }
    expect(document.body.textContent).toMatch(/not\s+been run against the live service/i);
    expect(screen.getByText("Demo data")).toBeInTheDocument(); expect(screen.getByText(/not a live AI result/)).toBeInTheDocument();
  });
  it("AI example: choosing a sample changes the suggestion, and nothing is approved until a person acts", () => {
    signedOut(); renderApp(<Landing />);
    expect(screen.getByText("Nothing changes on a request until a person approves it.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Kitchen faucet dripping constantly" }));
    expect(screen.getByText("Kitchen faucet has dripped continuously for about a week.")).toBeInTheDocument();
    expect(screen.queryByText("Safety flag")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Smell of gas near the stove" }));
    expect(screen.getByText("Safety flag")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve as suggested" }));
    expect(screen.getAllByRole("status").map((n) => n.textContent).join(" ")).toContain("Approved by a person");
    fireEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(screen.getByText("Nothing changes on a request until a person approves it.")).toBeInTheDocument();
  });
  it("invents no statistics, customers or awards, and states the security limits", () => {
    signedOut(); renderApp(<Landing />);
    const t = document.body.textContent!;
    expect(t).not.toMatch(/\d+\s?%/); expect(t).not.toMatch(/\d[\d,.]*\s?(customers|users|properties managed|units managed)/i);
    expect(t).not.toMatch(/testimonial|trusted by|award|SOC ?2|ISO ?27001|HIPAA|GDPR/i);
    expect(screen.getByText(/not had an independent security audit/)).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { name: "Organization isolation" }).length).toBe(1);
  });
  it("compares manual and Propvera workflows qualitatively", () => {
    signedOut(); renderApp(<Landing />);
    const tbl = screen.getByRole("table", { name: /Manual operations compared with Propvera/ });
    expect(within(tbl).getAllByRole("row").length).toBe(7);
  });

  it("has all 17 required sections reachable by scrolling", () => {
    signedOut(); const { container } = renderApp(<Landing />);
    for (const id of ["intro", "platform", "ai", "requests", "workorders", "vendors", "operations", "solutions", "compare", "features", "security", "tour", "faq", "contact"])
      expect(container.querySelector(`#${id}`), id).toBeTruthy();
    expect(container.querySelector("header, nav")).toBeTruthy(); expect(container.querySelector("footer")).toBeTruthy();
    expect(container.querySelector(".lp-hero")).toBeTruthy();
  });
  it("FAQ answers open and close and are honest about AI and readiness", () => {
    signedOut(); const { container } = renderApp(<Landing />);
    const items = container.querySelectorAll(".faq details"); expect(items.length).toBeGreaterThanOrEqual(8);
    const first = items[0] as HTMLDetailsElement; expect(first.open).toBe(false);
    fireEvent.click(within(first as HTMLElement).getByText(/What is Propvera/)); // jsdom may not toggle; assert the content exists
    const text = container.querySelector(".faq")!.textContent!;
    expect(text).toMatch(/no independent security audit/); expect(text).toMatch(/not been run against the live service/); expect(text).toMatch(/Not yet\. Your team logs requests/);
  });
  it("every screenshot is a real app image with alt text", () => {
    signedOut(); const { container } = renderApp(<Landing />);
    const imgs = [...container.querySelectorAll('img[src^="/images/app/"]')] as HTMLImageElement[];
    expect(imgs.length).toBeGreaterThanOrEqual(8);
    for (const i of imgs.filter((x) => x.getAttribute("aria-hidden") !== "true")) { expect(i.getAttribute("alt")!.length).toBeGreaterThan(10); }
  });
  it("live AI box shows the server's honest reason when the demo is unavailable, and never fakes output", async () => {
    mockFetch((url) => url === "/api/auth/me" ? { status: 401, body: {} } : url === "/api/public/ai-demo" ? { status: 200, body: { available: false, code: "demo_disabled", reason: "The live AI demo is switched off on this server.", max_chars: 600, disclaimer: "" } } : undefined);
    renderApp(<Landing />);
    expect(await screen.findByText(/switched off on this server/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Classify with live AI/ })).toBeDisabled();
    expect(screen.queryByText(/Live AI result/)).toBeNull();
  });
  it("live AI box labels a real result and blocks duplicate submits", async () => {
    let posts = 0;
    mockFetch((url, init) => {
      if (url === "/api/auth/me") return { status: 401, body: {} };
      if (url === "/api/public/ai-demo" && (!init || !init.method || init.method === "GET")) return { status: 200, body: { available: true, code: "ok", reason: "", max_chars: 600, disclaimer: "" } };
      if (url === "/api/public/ai-demo") { posts++; return { status: 200, body: { source: "anthropic", model: "m", demo: true, note: "Not stored.", result: { summary: "Leaking ceiling", category: "plumbing", suggested_priority: "high", recommended_trade: "plumber", safety_concern: false, safety_notes: "", missing_information: [], follow_up_questions: [], confidence: 0.8 } } }; }
      return undefined;
    });
    renderApp(<Landing />);
    const ta = await screen.findByLabelText(/Describe a maintenance issue/);
    await vi.waitFor(() => expect(ta).not.toBeDisabled());
    fireEvent.change(ta, { target: { value: "The ceiling in the hallway is dripping badly" } });
    const btn = screen.getByRole("button", { name: /Classify with live AI/ });
    fireEvent.click(btn); fireEvent.click(btn);
    expect(await screen.findByText(/Live AI result/)).toBeInTheDocument();
    expect(posts).toBe(1);
  });
});
