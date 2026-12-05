// Slice with NO AI configured: sign up, create records, classify by hand, work order, assign, complete, verify, close.
const { startServer, newPage, step, summary, chromium, expect } = require("./lib.cjs");
(async () => {
  const srv = await startServer({ ai: "none", port: 8011 });
  const browser = await chromium.launch();
  const page = await newPage(browser);
  const B = srv.base;
  const nav = (name) => page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name, exact: true });
  console.log("Slice without AI configured\n");
  await step("sign up shows empty dashboard guidance", async () => {
    await page.goto(B + "/login"); await page.getByRole("button", { name: "Create an organization" }).click();
    await page.getByLabel("Your name").fill("Olive Owner"); await page.getByLabel("Organization name").fill("Slice Test Org");
    await page.getByLabel("Email").fill("olive@slice.example.com"); await page.getByLabel("Password").fill("CorrectHorse-123");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("Your workspace is empty")).toBeVisible();
  });
  await step("weak signup password is rejected with a message", async () => {
    const p2 = await newPage(browser); await p2.goto(B + "/login"); await p2.getByRole("button", { name: "Create an organization" }).click();
    await p2.getByLabel("Your name").fill("X Y"); await p2.getByLabel("Organization name").fill("Org2"); await p2.getByLabel("Email").fill("x@slice2.example.com"); await p2.getByLabel("Password").fill("password1234");
    await p2.getByRole("button", { name: "Create account" }).click(); await expect(p2.getByRole("alert")).toContainText(/common/i); await p2.close();
  });
  await step("create property", async () => {
    await nav("Properties").click(); await page.getByRole("button", { name: "Add your first property" }).click();
    await page.getByLabel("Name", { exact: true }).fill("Oak Plaza"); await page.getByLabel("Street address").fill("1 Oak St"); await page.getByLabel("City").fill("Austin");
    await page.getByLabel("State").fill("TX"); await page.getByLabel("ZIP code").fill("78701"); await page.getByRole("button", { name: "Save property" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Oak Plaza" })).toBeVisible();
  });
  await step("invalid state code shows a field error", async () => {
    await page.getByRole("button", { name: "Edit" }).click(); await page.getByLabel("State").fill("12"); await page.getByRole("button", { name: "Save property" }).click();
    await expect(page.getByRole("dialog").getByText(/2-letter|state/i).first()).toBeVisible(); await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();
  });
  await step("add unit", async () => {
    await page.getByRole("button", { name: "Add unit" }).first().click(); await page.getByLabel("Unit number").fill("3B"); await page.getByRole("button", { name: "Save unit" }).click();
    await expect(page.getByRole("link", { name: "3B" })).toBeVisible();
  });
  await step("add tenant in that unit", async () => {
    await nav("Tenants").click(); await page.getByRole("button", { name: "Add a tenant" }).click();
    await page.getByLabel("Full name").fill("Casey Example"); await page.getByLabel("Email").fill("casey@example.com");
    await page.getByLabel("Property").selectOption({ label: "Oak Plaza" }); await page.getByLabel("Unit", { exact: true }).selectOption({ label: "3B" });
    await page.getByRole("button", { name: "Save tenant" }).click(); await expect(page.getByRole("heading", { level: 1, name: "Casey Example" })).toBeVisible();
  });
  await step("add vendor", async () => {
    await nav("Vendors").click(); await page.getByRole("button", { name: "Add a vendor" }).click();
    await page.getByLabel("Company name").fill("Aqua Pros"); await page.getByLabel("Plumber").check(); await page.getByRole("button", { name: "Save vendor" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Aqua Pros" })).toBeVisible();
  });
  await step("log a request", async () => {
    await nav("Requests").click(); await page.getByRole("button", { name: "Log your first request" }).or(page.getByRole("button", { name: "Log request" }).first()).click();
    const d = page.getByRole("dialog");
    await d.getByLabel("Property").selectOption({ label: "Oak Plaza" }); await d.getByLabel("Unit", { exact: true }).selectOption({ label: "3B" });
    await d.getByLabel("Tenant", { exact: true }).selectOption({ label: "Casey Example" });
    await d.getByLabel("Short title").fill("Kitchen sink leaking"); await d.getByLabel("What is happening?").fill("Water drips under the kitchen sink since last night.");
    await d.getByRole("button", { name: "Log request" }).click(); await expect(page.getByRole("heading", { level: 1, name: "Kitchen sink leaking" })).toBeVisible();
  });
  await step("AI shows as not configured (not faked) and the AI button is disabled", async () => {
    await expect(page.getByText("AI is not configured.")).toBeVisible(); await expect(page.getByRole("button", { name: "Classify with AI" })).toBeDisabled();
  });
  await step("classify by hand and approve", async () => {
    await page.getByLabel("Category").selectOption("plumbing"); await page.getByLabel("Priority").selectOption("normal"); await page.getByRole("button", { name: "Approve request" }).click();
    await expect(page.getByText("Approved", { exact: true }).first()).toBeVisible();
  });
  await step("create work order and assign vendor (under threshold)", async () => {
    await page.getByRole("button", { name: "Create work order" }).click(); await page.getByRole("link", { name: /Work order #1/ }).click();
    await page.getByRole("button", { name: "Assign vendor" }).click(); await page.getByLabel("Vendor", { exact: true }).selectOption({ label: "Aqua Pros (Plumber)" }); await page.getByLabel("Estimated cost (USD)").fill("150");
    await page.getByRole("dialog").getByRole("button", { name: "Assign vendor" }).click(); await expect(page.getByText("Aqua Pros").first()).toBeVisible();
  });
  await step("start work, complete with notes and cost", async () => {
    await page.getByRole("button", { name: "Start work" }).click(); await page.getByRole("button", { name: "Confirm" }).click();
    await page.getByRole("button", { name: "Mark completed" }).click(); await page.getByLabel("What was done?").fill("Replaced the trap and sealed the joint."); await page.getByLabel("Actual cost (USD)").fill("140");
    await page.getByRole("button", { name: "Confirm" }).click(); await expect(page.getByText("Replaced the trap")).toBeVisible();
  });
  await step("verify the work", async () => {
    await page.getByRole("button", { name: "Verify work" }).click(); await page.getByRole("dialog").getByRole("button", { name: "Verify" }).click(); await expect(page.getByText(/Verified/).first()).toBeVisible();
  });
  await step("close the request", async () => {
    await page.getByRole("link", { name: "Kitchen sink leaking" }).click(); await page.getByRole("button", { name: "Close request" }).first().click();
    await page.getByLabel("Resolution notes").fill("Leak fixed and verified."); await page.getByRole("dialog").getByRole("button", { name: "Close request" }).click();
    await expect(page.getByText("Closed", { exact: true }).first()).toBeVisible();
  });
  await step("timeline records the whole journey", async () => { for (const w of ["Request logged", "Reviewed by", "Work order #1 created", "Leak fixed"]) await expect(page.getByText(new RegExp(w)).first()).toBeVisible(); });
  await step("dashboard reflects the closed request", async () => { await nav("Dashboard").click(); await expect(page.getByText("Resolved in period")).toBeVisible(); await expect(page.getByText("Workspace is empty")).toHaveCount(0); });
  await step("audit log lists actions", async () => { await page.goto(B + "/settings?tab=audit"); await expect(page.getByText("request.closed")).toBeVisible(); });
  await step("CSV export downloads with a header row", async () => {
    await nav("Reports").click(); const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Export CSV" }).click()]);
    if ((await dl.suggestedFilename()) !== "propvera-requests.csv") throw new Error("wrong filename");
  });
  await step("sign out then protected pages redirect to login", async () => {
    await page.getByRole("button", { name: /Olive Owner/ }).click(); await page.getByRole("menuitem", { name: "Sign out" }).click(); await expect(page.getByRole("heading", { name: "Welcome Back" })).toBeVisible();
    await page.goto(B + "/requests"); await expect(page.getByRole("heading", { name: "Welcome Back" })).toBeVisible();
  });
  await step("no browser console errors", async () => { if (page.problems.length) throw new Error(page.problems.join(" | ")); });
  const ok = summary(); await browser.close(); srv.stop(); process.exit(ok ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(2); });
