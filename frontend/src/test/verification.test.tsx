import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Verification from "../pages/Verification";
import { VerifyModal } from "../components/Verification";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const DETAIL = { checks: { items: [
  { key: "photo", label: "At least one completion photo", met: false, required: true, detail: "No photo is attached as completion evidence." },
  { key: "cost", label: "Actual cost recorded", met: true, required: false, detail: "Recorded" }] } };

describe("verification", () => {
  it("modal lists checks, asks for an override reason when the server requires evidence, and never self-approves", async () => {
    let n = 0;
    const m = mockFetch((u, i) => u === "/api/auth/me" ? { body: ME("owner", ["workorder.verify"]) }
      : u === "/api/work-orders/5/verify" && i?.method === "POST" ? (n++ === 0 ? { status: 409, body: { detail: "Required evidence is missing: photo.", code: "evidence_required", message: "x" } } : { body: {} }) : undefined);
    const done = vi.fn(); const close = vi.fn();
    renderApp(<VerifyModal wo={{ id: 5 }} detail={DETAIL} onClose={close} onDone={done} />);
    expect(screen.getByText("At least one completion photo")).toBeInTheDocument();
    expect(screen.getByText(/required by policy/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Verify" }));
    expect(await screen.findByText(/Required evidence is missing/, { selector: "strong" })).toBeInTheDocument();
    expect(done).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText(/Override reason/), { target: { value: "Invoice arrives next week" } });
    fireEvent.click(screen.getByRole("button", { name: "Approve with override" }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    const body = JSON.parse(m.calls.filter((c) => c.url.endsWith("/verify"))[1].init!.body as string);
    expect(body).toMatchObject({ decision: "approve", override_reason: "Invoice arrives next week" });
  });
  it("send back and request information need a note", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("owner", ["workorder.verify"]) } : undefined);
    renderApp(<VerifyModal wo={{ id: 5 }} detail={DETAIL} onClose={() => {}} onDone={() => {}} />);
    fireEvent.change(screen.getByLabelText("Decision"), { target: { value: "reject" } });
    expect(screen.getByRole("button", { name: "Send back" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Decision"), { target: { value: "request_info" } });
    expect(screen.getByRole("button", { name: "Request information" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/What is missing/), { target: { value: "Please add a photo" } });
    expect(screen.getByRole("button", { name: "Request information" })).toBeEnabled();
  });
  it("queue page states the policy honestly and shows an empty state", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("owner", ["workorder.verify", "records.view"]) }
      : u.startsWith("/api/properties") ? { body: { items: [] } }
      : u.startsWith("/api/verification/queue") ? { body: { items: [], total: 0, page: 1, page_size: 15, counts: { awaiting: 0, info_requested: 0 }, policy: { require_photo: false, require_cost: true } } } : undefined);
    renderApp(<Verification />);
    expect(await screen.findByText("Nothing is waiting for verification")).toBeInTheDocument();
    expect(screen.getByText(/requires:/)).toHaveTextContent("cost");
    expect(screen.getByText(/not AI/)).toBeInTheDocument();
  });
});
