import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, dollars, label, qs, toCents, get, onUnauthorized } from "../api";
import { mockFetch } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("sends the web client header and same-origin credentials, never an Authorization header", async () => {
    const { calls } = mockFetch(() => ({ body: { ok: 1 } }));
    await get("/api/x");
    const init = calls[0].init as RequestInit;
    expect((init.headers as Record<string, string>)["X-Propvera-Client"]).toBe("web");
    expect((init.headers as Record<string, string>).Authorization).toBeUndefined();
    expect(init.credentials).toBe("same-origin");
  });
  it("maps 422 field errors", async () => {
    mockFetch(() => ({ status: 422, body: { detail: "title: required", errors: [{ field: "title", message: "required" }] } }));
    const e = await api("POST", "/api/x", {}).catch((x) => x);
    expect(e).toBeInstanceOf(ApiError);
    expect(e.status).toBe(422); expect(e.fields.title).toBe("required"); expect(e.message).toBe("title: required");
  });
  it("hides server error details for 5xx", async () => {
    mockFetch(() => ({ status: 500, body: { detail: "Traceback secret" } }));
    const e = await get("/api/x").catch((x) => x);
    expect(e.message).not.toContain("secret"); expect(e.message).toMatch(/something went wrong/i);
  });
  it("explains rate limiting", async () => {
    mockFetch(() => ({ status: 429, body: { detail: "x" } }));
    expect((await get("/api/x").catch((x) => x)).message).toMatch(/too many requests/i);
  });
  it("retries a GET once on a network failure", async () => {
    let n = 0;
    vi.stubGlobal("fetch", vi.fn(async () => { n++; if (n === 1) throw new TypeError("network"); return new Response("{}", { status: 200, headers: { "content-type": "application/json" } }); }));
    await get("/api/x"); expect(n).toBe(2);
  });
  it("does not retry a POST and reports an unreachable server", async () => {
    const f = vi.fn(async () => { throw new TypeError("network"); }); vi.stubGlobal("fetch", f);
    const e = await api("POST", "/api/x", {}).catch((x) => x);
    expect(f).toHaveBeenCalledTimes(1); expect(e.status).toBe(0); expect(e.message).toMatch(/cannot reach/i);
  });
  it("notifies when a session is no longer valid, but not for a failed login", async () => {
    const seen = vi.fn(); const off = onUnauthorized(seen);
    mockFetch(() => ({ status: 401, body: { detail: "Not signed in" } }));
    await get("/api/auth/me").catch(() => {}); expect(seen).toHaveBeenCalledTimes(1);
    await api("POST", "/api/auth/login", {}).catch(() => {}); expect(seen).toHaveBeenCalledTimes(1);
    off();
  });
  it("returns undefined for 204", async () => { mockFetch(() => ({ status: 204 })); expect(await api("DELETE", "/api/x")).toBeUndefined(); });
});

describe("helpers", () => {
  it("builds query strings without empty values", () => { expect(qs({ a: 1, b: "", c: undefined, d: false, e: "x y" })).toBe("?a=1&e=x+y"); expect(qs({})).toBe(""); });
  it("formats money and parses dollars to cents", () => { expect(dollars(12345)).toBe("$123.45"); expect(dollars(null)).toBe("-"); expect(toCents("720")).toBe(72000); expect(toCents("1.005")).toBeGreaterThan(99); expect(Number.isNaN(toCents("abc"))).toBe(true); });
  it("labels snake_case", () => { expect(label("waiting_for_parts")).toBe("Waiting for parts"); expect(label(null)).toBe("-"); });
});
