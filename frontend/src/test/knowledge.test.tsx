import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import Knowledge from "../pages/Knowledge";
import { ME, mockFetch, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("knowledge", () => {
  it("shows quoted passages with their source and hides upload without permission", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("staff", ["records.view"]) } : u.startsWith("/api/properties") ? { body: { items: [] } } : u === "/api/knowledge/documents" ? { body: { items: [] } } : u === "/api/knowledge/search" ? { body: { results: [{ document: "Oak handbook", filename: "oak.txt", passage_number: 2, of: 5, text: "Valve is behind the red door.", matched_words: ["valve"] }], note: "" } } : undefined);
    renderApp(<Knowledge />);
    await userEvent.type(await screen.findByLabelText("Ask your documents"), "water valve");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("Valve is behind the red door.")).toBeInTheDocument();
    expect(screen.getByText(/passage 2 of 5/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add document" })).toBeNull();
  });
  it("says so when nothing matches", async () => {
    mockFetch((u) => u === "/api/auth/me" ? { body: ME("owner", ["records.view", "knowledge.manage"]) } : u.startsWith("/api/properties") ? { body: { items: [] } } : u === "/api/knowledge/documents" ? { body: { items: [] } } : u === "/api/knowledge/search" ? { body: { results: [], note: "No passage contains those words." } } : undefined);
    renderApp(<Knowledge />);
    await userEvent.type(await screen.findByLabelText("Ask your documents"), "pool hours");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("No passage contains those words.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add document" })).toBeInTheDocument();
  });
});
