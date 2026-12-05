// Seeded demo data, stub AI (clearly labelled test stub): AI review, approvals, roles, isolation, mobile layout.
const { startServer, newPage, step, summary, login, chromium, expect } = require("./lib.cjs");
(async () => {
  const srv = await startServer({ ai: "stub", seed: true, port: 8012 });
  const pw = srv.creds.password, B = srv.base;
  const browser = await chromium.launch();
  const E = (r) => `${r}@maple-demo.example.com`;
  console.log("Seeded demo, roles, approvals\n");
  const coord = await newPage(browser), mgr = await newPage(browser), staff = await newPage(browser), other = await newPage(browser);
  await step("demo banner is shown on the login/app in demo mode", async () => { await login(coord, B, E("maintenance-coordinator"), pw); await expect(coord.getByText(/DEMO MODE/)).toBeVisible(); });
  await step("coordinator dashboard shows seeded counts", async () => { await expect(coord.getByText("Approvals pending")).toBeVisible(); await expect(coord.getByText("Needs attention")).toBeVisible(); });
  await step("AI classification of the gas-smell request is flagged and labelled as a test stub", async () => {
    await coord.goto(B + "/requests?status=new"); await coord.getByText("Smell of gas near the stove").click();
    await coord.getByRole("button", { name: "Classify with AI" }).click(); await expect(coord.getByText("Flagged for careful review.")).toBeVisible(); await expect(coord.getByText(/TEST STUB/).first()).toBeVisible();
  });
  await step("AI did not set the priority by itself", async () => { await expect(coord.getByRole("button", { name: "Approve request" })).toBeDisabled(); });
  await step("choosing a lower priority than the AI flag demands a written reason", async () => {
    await coord.getByLabel("Category").selectOption("plumbing"); await coord.getByLabel("Priority").selectOption("normal");
    await expect(coord.getByText(/Reason for the lower priority \(required\)/)).toBeVisible(); await coord.getByRole("button", { name: "Approve request" }).click();
    await expect(coord.getByText(/Explain in the review note/)).toBeVisible();
  });
  await step("accepting the AI emergency suggestion approves it", async () => {
    await coord.getByRole("button", { name: "Use these suggestions in the review form" }).click(); await coord.getByRole("button", { name: "Approve request" }).click(); await expect(coord.getByText("Emergency").first()).toBeVisible();
  });
  await step("coordinator creates a work order and requests a $720 assignment, which needs approval", async () => {
    await coord.getByRole("button", { name: "Create work order" }).click(); await coord.getByRole("link", { name: /Work order #/ }).click();
    await coord.getByRole("button", { name: "Assign vendor" }).click(); await coord.getByLabel("Vendor", { exact: true }).selectOption({ label: "Aqua Pros Plumbing (Plumber)" }); await coord.getByLabel("Estimated cost (USD)").fill("720");
    await expect(coord.getByText("Approval required.")).toBeVisible(); await coord.getByRole("button", { name: "Request approval" }).click(); await expect(coord.getByText("Waiting for spend approval.")).toBeVisible();
  });
  await step("coordinator cannot decide approvals", async () => { await coord.goto(B + "/approvals"); await expect(coord.getByText("Only a property manager, administrator or owner can decide this.").first()).toBeVisible(); await expect(coord.getByRole("button", { name: "Approve" })).toHaveCount(0); });
  await step("manager approves the coordinator\'s $720 spend request", async () => {
    await login(mgr, B, E("property-manager"), pw); await mgr.goto(B + "/approvals"); await mgr.getByRole("button", { name: "Approve" }).first().click();
    await mgr.getByRole("dialog").getByRole("button", { name: "Approve" }).click(); await expect(mgr.getByText(/Approved\. The vendor is now assigned/)).toBeVisible();
  });
  await step("the other pending approval (seeded dishwasher) is still waiting, and the approved work order is now assigned", async () => { await mgr.goto(B + "/approvals"); await expect(mgr.getByText("Dependable Handyman").first()).toBeVisible(); await mgr.goto(B + "/work-orders?status=assigned"); await expect(mgr.getByText("Aqua Pros Plumbing").first()).toBeVisible(); });
  await step("staff role is read-only: no create buttons, contact details hidden", async () => {
    await login(staff, B, E("staff"), pw); await staff.goto(B + "/requests"); await expect(staff.getByRole("button", { name: "Log request" })).toHaveCount(0);
    await staff.goto(B + "/tenants"); await expect(staff.getByText("Hidden for your role").first()).toBeVisible(); await expect(staff.getByRole("button", { name: /Add tenant/ })).toHaveCount(0);
  });
  await step("staff cannot see settings tabs for admins and gets 403 from the API", async () => {
    await staff.goto(B + "/settings"); await expect(staff.getByRole("tab", { name: "Audit log" })).toHaveCount(0);
    const code = await staff.evaluate(async () => (await fetch("/api/org/activity")).status); if (code !== 403) throw new Error("expected 403 got " + code);
  });
  await step("a user from another organization sees none of this data", async () => {
    await login(other, B, "owner@harbor-demo.example.com", pw); await other.goto(B + "/requests"); await expect(other.getByText("No requests yet")).toBeVisible();
    const code = await other.evaluate(async () => (await fetch("/api/requests/1")).status); if (code !== 404) throw new Error("expected 404 got " + code);
  });
  await step("mobile layout: menu opens, no horizontal scroll", async () => {
    const m = await newPage(browser, { viewport: { width: 390, height: 800 }, isMobile: true });
    await m.goto(B + "/login"); await m.getByLabel("Email").fill(E("owner")); await m.getByLabel("Password").fill(pw); await m.getByRole("button", { name: "Sign in" }).click();
    await m.getByRole("button", { name: "Open menu" }).click(); const navReq = m.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Requests", exact: true }); await expect(navReq).toBeVisible(); await navReq.click();
    await expect(m.getByRole("heading", { level: 1, name: "Requests" })).toBeVisible();
    const bad = [];
    for (const path of ["/", "/welcome", "/requests", "/requests/1", "/work-orders", "/work-orders/1", "/approvals", "/properties", "/properties/1", "/tenants", "/vendors", "/vendors/1", "/communications", "/reports", "/settings?tab=team"]) {
      await m.goto(B + path); await m.waitForLoadState("networkidle"); await m.waitForTimeout(250);
      if (await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)) bad.push(path);
    }
    await m.goto(B + "/login").catch(() => {});
    if (bad.length) throw new Error("horizontal overflow on mobile at: " + bad.join(", ")); await m.close();
  });
  await step("public landing page at / for signed-out visitors, sign-in link works, no overflow on a phone", async () => {
    for (const vp of [{ width: 1440, height: 900 }, { width: 390, height: 800 }]) {
      const v = await newPage(browser, { viewport: vp });
      await v.goto(B + "/"); await expect(v.getByRole("heading", { level: 1, name: "Intelligent Operations. Exceptional Property Experiences." })).toBeVisible();
      if (await v.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)) throw new Error("landing overflows at " + vp.width);
      await v.goto(B + "/login"); await expect(v.getByRole("heading", { name: "Welcome Back" })).toBeVisible();
      if (await v.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)) throw new Error("login overflows at " + vp.width);
      await v.getByRole("link", { name: "Back to website" }).click(); await expect(v.getByRole("heading", { level: 1, name: /Intelligent Operations/ })).toBeVisible();
      await v.goto(B + "/work-orders"); await expect(v.getByRole("heading", { name: "Welcome Back" })).toBeVisible();
      if (v.problems.length) throw new Error(v.problems.join(" | ")); await v.close();
    }
  });
  await step("password show/hide toggles the field type", async () => {
    const v = await newPage(browser); await v.goto(B + "/login"); const pw = v.getByLabel("Password", { exact: true }); await pw.fill("abc");
    await v.getByRole("button", { name: "Show" }).click(); if ((await pw.getAttribute("type")) !== "text") throw new Error("not shown");
    await v.getByRole("button", { name: "Hide" }).click(); if ((await pw.getAttribute("type")) !== "password") throw new Error("not hidden"); await v.close();
  });
  await step("notification bell shows the approval notification", async () => { await mgr.goto(B + "/"); await mgr.getByRole("button", { name: /Notifications/ }).click(); await expect(mgr.getByText("Approval needed").first()).toBeVisible(); });
  await step("no browser console errors on any page", async () => { const all = [coord, mgr, staff, other].flatMap((p) => p.problems); if (all.length) throw new Error(all.join(" | ")); });
  const ok = summary(); await browser.close(); srv.stop(); process.exit(ok ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(2); });
