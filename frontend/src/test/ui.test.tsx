import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { Confirm, ErrorBoundary, ErrorState, Field, Modal, Pager, PriorityBadge, StatusBadge, useLoad } from "../components/ui";
import RequestTable from "../components/RequestTable";
import AIPanel from "../components/AIPanel";

describe("ui kit", () => {
  it("badges show readable labels", () => {
    render(<><StatusBadge status="waiting_for_parts" /><PriorityBadge priority="emergency" /><PriorityBadge /></>);
    expect(screen.getByText("Waiting for parts")).toBeInTheDocument(); expect(screen.getByText("Emergency")).toHaveClass("red"); expect(screen.getByText("Not set")).toBeInTheDocument();
  });
  it("Field connects its label to the input and shows errors accessibly", () => {
    render(<Field label="Email" error="Enter a valid email"><input /></Field>);
    const input = screen.getByLabelText("Email"); expect(input).toHaveAttribute("aria-invalid", "true"); expect(screen.getByRole("alert")).toHaveTextContent("Enter a valid email");
  });
  it("Pager disables edges and reports page changes", async () => {
    const onPage = vi.fn(); render(<Pager page={1} pageSize={10} total={35} onPage={onPage} />);
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled(); await userEvent.click(screen.getByRole("button", { name: "Next" })); expect(onPage).toHaveBeenCalledWith(2);
    expect(screen.getByText("Page 1 of 4")).toBeInTheDocument();
  });
  it("Modal is a labelled dialog that closes on Escape", () => {
    const onClose = vi.fn(); render(<Modal title="Edit thing" onClose={onClose}>body</Modal>);
    expect(screen.getByRole("dialog", { name: "Edit thing" })).toBeInTheDocument(); fireEvent.keyDown(document, { key: "Escape" }); expect(onClose).toHaveBeenCalled();
  });
  it("Confirm calls back only on confirm", async () => {
    const ok = vi.fn(), close = vi.fn(); render(<Confirm title="Sure?" onConfirm={ok} onClose={close} confirmLabel="Yes">text</Confirm>);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" })); expect(ok).not.toHaveBeenCalled(); await userEvent.click(screen.getByRole("button", { name: "Yes" })); expect(ok).toHaveBeenCalled();
  });
  it("ErrorBoundary shows a friendly fallback instead of a blank page", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const Boom = () => { throw new Error("kaboom"); };
    render(<ErrorBoundary><Boom /></ErrorBoundary>);
    expect(screen.getByText(/something went wrong on this page/i)).toBeInTheDocument(); expect(screen.queryByText("kaboom")).not.toBeInTheDocument(); spy.mockRestore();
  });
  it("ErrorState offers retry", async () => {
    const retry = vi.fn(); render(<ErrorState error={new Error("Server down")} retry={retry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Server down"); await userEvent.click(screen.getByRole("button", { name: "Try again" })); expect(retry).toHaveBeenCalled();
  });
  it("useLoad exposes loading, data and error and ignores stale responses", async () => {
    function T({ id }: { id: number }) { const { data, loading, error } = useLoad(() => id === 1 ? new Promise<string>((r) => setTimeout(() => r("old"), 60)) : Promise.resolve("new"), [id]); return <div>{loading ? "loading" : error ? "error" : data}</div>; }
    const { rerender } = render(<T id={1} />); expect(screen.getByText("loading")).toBeInTheDocument(); rerender(<T id={2} />);
    await waitFor(() => expect(screen.getByText("new")).toBeInTheDocument()); await new Promise((r) => setTimeout(r, 120)); expect(screen.getByText("new")).toBeInTheDocument();
  });
});

describe("RequestTable", () => {
  const rows = [{ id: 7, title: "Leaking tap", status: "new", priority: null, category: null, due_date: null, property_name: "Oak", unit_number: "3B", is_overdue: true, ai_flagged: true }];
  it("renders status, overdue flag and an AI flag note", () => {
    render(<MemoryRouter><RequestTable rows={rows} /></MemoryRouter>);
    expect(screen.getByText("Leaking tap")).toBeInTheDocument(); expect(screen.getByText("Overdue")).toBeInTheDocument(); expect(screen.getByText(/AI flagged/)).toBeInTheDocument(); expect(screen.getByText("Not set")).toBeInTheDocument();
  });
  it("shows an empty state", () => { render(<MemoryRouter><RequestTable rows={[]} /></MemoryRouter>); expect(screen.getByText("No requests found")).toBeInTheDocument(); });
});

describe("AIPanel", () => {
  const base = { id: 1, ai_status: "not_run", ai_result: null, ai_provider: null };
  it("says AI is not configured and disables the run button; never invents a result", () => {
    render(<AIPanel req={base} aiConfigured={false} aiMessage="Add ANTHROPIC_API_KEY" canRun busy={false} onRun={() => {}} />);
    expect(screen.getByText("AI is not configured.")).toBeInTheDocument(); expect(screen.getByRole("button", { name: "Classify with AI" })).toBeDisabled(); expect(screen.queryByText(/Summary:/)).not.toBeInTheDocument();
  });
  it("labels the test stub and flags safety concerns", () => {
    const req = { ...base, ai_status: "succeeded", ai_provider: "stub", ai_model: "stub", ai_result: { summary: "Gas smell", category: "plumbing", category_confidence: "high", suggested_priority: "emergency", priority_reasoning: "gas", recommended_trade: "plumber", safety_concern: true, safety_notes: "Possible gas leak", flagged: true, flag_explanation: "", facts: [{ field: "location", value: "kitchen", basis: "inferred" }], missing_information: [], follow_up_questions: ["Is the smell strong?"], uncertain_classifications: [], confidence: "high" } };
    const use = vi.fn(); render(<AIPanel req={req} aiConfigured canRun busy={false} onRun={() => {}} onUse={use} />);
    expect(screen.getByText(/TEST STUB, not real AI/)).toBeInTheDocument(); expect(screen.getByText(/Flagged for careful review/)).toBeInTheDocument(); expect(screen.getByText(/Location: kitchen · inferred/)).toBeInTheDocument();
    expect(screen.getByText(/not a professional inspection/i)).toBeInTheDocument(); fireEvent.click(screen.getByRole("button", { name: /Use these suggestions/ })); expect(use).toHaveBeenCalled();
  });
  it("shows a failed run honestly", () => {
    render(<AIPanel req={{ ...base, ai_status: "failed", ai_error: "The model declined" }} aiConfigured canRun busy={false} onRun={() => {}} />);
    expect(screen.getByText(/last AI run failed/)).toBeInTheDocument(); expect(screen.getByText(/The model declined/)).toBeInTheDocument();
  });
});
