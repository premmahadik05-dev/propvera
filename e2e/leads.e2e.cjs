// Demo request form -> backend -> admin lead screens, in a real browser (desktop and mobile), on a throwaway database.
const { startServer, newPage, step, summary, login, chromium, expect } = require("./lib.cjs");
(async () => {
  const srv = await startServer({ seed: true, port: 8013 });
  const pw = srv.creds.password, B = srv.base;
  const browser = await chromium.launch();
  const leads = async () => { const p = await newPage(browser); await login(p, B, "owner@maple-demo.example.com", pw); const r = await p.evaluate(() => fetch("/api/leads?per_page=100", { headers: { "X-Propvera-Client": "web" } }).then((x) => x.json())); await p.context().close(); return r; };
  console.log("Demo request form and lead admin\n");
  for (const [name, vp] of [["desktop", { width: 1280, height: 860 }], ["mobile", { width: 390, height: 844 }]]) {
    const p = await newPage(browser, { viewport: vp, isMobile: name === "mobile", hasTouch: name === "mobile" });
    const tag = name === "desktop" ? "d" : "m";
    await step(`${name}: Request a Demo button in the header goes to the real form`, async () => {
      await p.goto(B + "/welcome"); await p.waitForTimeout(1500);
      if (name === "mobile") await p.getByRole("button", { name: /menu/i }).first().click();
      await p.getByRole("link", { name: "Request a Demo" }).first().click(); await p.waitForTimeout(1500);
      await expect(p.getByLabel(/Full name/)).toBeVisible();
      const r = await p.evaluate(() => ({ top: document.querySelector("#contact form").getBoundingClientRect().top, vh: window.innerHeight })); if (r.top > r.vh || r.top < -50) throw new Error("form not scrolled into view");
    });
    await step(`${name}: empty submit shows validation errors and sends nothing`, async () => {
      await p.getByRole("button", { name: "Request a Demo" }).last().click();
      await expect(p.getByText("Please enter your full name.")).toBeVisible(); await expect(p.getByText("Please enter your business email.")).toBeVisible();
      await expect(p.getByText(/at least 10 characters/)).toBeVisible();
    });
    await step(`${name}: bad email is caught, optional number validated`, async () => {
      await p.getByLabel(/Full name/).fill("Dana Rivers"); await p.getByLabel(/Business email/).fill("nope"); await p.getByLabel(/Company/).fill("Acme Homes"); await p.getByLabel(/Message/).fill("We manage forty homes.");
      await p.getByLabel(/Number of properties/).fill("0");
      await p.getByRole("button", { name: "Request a Demo" }).last().click();
      await expect(p.getByText(/does not look right/)).toBeVisible(); await expect(p.getByText(/whole number/)).toBeVisible();
    });
    await step(`${name}: valid submit, double click, one lead, confirmation`, async () => {
      await p.getByLabel(/Business email/).fill(`dana.${tag}@acme-homes.example.com`); await p.getByLabel(/Number of properties/).fill("40"); await p.getByLabel(/Job title/).fill("Operations Director");
      await p.waitForTimeout(3500); // the server rejects forms sent faster than a person could fill them
      const b = p.getByRole("button", { name: "Request a Demo" }).last(); await b.dblclick();
      await expect(p.getByText("Thank you. Your request is in.")).toBeVisible();
      await p.screenshot({ path: `/home/user/work/shots-lp/form-done-${name}.png` });
      const over = await p.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1); if (over) throw new Error("horizontal overflow");
    });
    await p.context().close();
  }
  await step("too-fast submission is refused by the server (token younger than 3 seconds)", async () => {
    const t = (await (await fetch(B + "/api/public/demo-request/form")).json()).token;
    const r = await fetch(B + "/api/public/demo-request", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: "Fast Bot", email: "fast@bots.example.com", company: "Bots", message: "buy cheap things now please", token: t }) });
    const j = await r.json(); if (r.status !== 400 || j.code !== "too_fast") throw new Error(r.status + " " + JSON.stringify(j));
  });
  await step("honeypot field filled: looks like success, stores nothing", async () => {
    const p = await newPage(browser); await p.goto(B + "/welcome"); await p.waitForTimeout(3500);
    await p.getByLabel(/Full name/).fill("Spam Bot"); await p.getByLabel(/Business email/).fill("spam@bots.example.com"); await p.getByLabel(/Company/).fill("Spam Co"); await p.getByLabel(/Message/).fill("visit my website for deals");
    await p.evaluate(() => { const i = document.querySelector('input[name="website"]'); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set; set.call(i, "http://spam.example"); i.dispatchEvent(new Event("input", { bubbles: true })); });
    await p.getByRole("button", { name: "Request a Demo" }).last().click();
    await expect(p.getByText("Thank you. Your request is in.")).toBeVisible(); await p.context().close();
  });
  await step("exactly the 2 real leads were stored (no duplicate, no spam)", async () => {
    const r = await leads(); const em = r.items.map((l) => l.email).sort();
    if (r.total !== 2 || em[0] !== "dana.d@acme-homes.example.com" || em[1] !== "dana.m@acme-homes.example.com") throw new Error("leads: " + JSON.stringify(em));
  });
  const admin = await newPage(browser, { viewport: { width: 1280, height: 860 } });
  await step("platform admin sees Demo requests in the sidebar and the list", async () => {
    await login(admin, B, "owner@maple-demo.example.com", pw); await admin.getByRole("link", { name: "Demo requests" }).click();
    await expect(admin.getByText("Dana Rivers").first()).toBeVisible(); await expect(admin.getByText("Acme Homes").first()).toBeVisible();
    await admin.screenshot({ path: "/home/user/work/shots-lp/leads-list.png" });
  });
  await step("search and filter work", async () => {
    await admin.getByPlaceholder(/Name, email/).fill("dana.m@"); await expect(admin.getByText("dana.m@acme-homes.example.com")).toBeVisible(); await expect(admin.getByText("dana.d@acme-homes.example.com")).toHaveCount(0);
    await admin.getByPlaceholder(/Name, email/).fill(""); await admin.getByLabel("Status").selectOption("closed"); await expect(admin.getByText("No matching demo requests")).toBeVisible(); await admin.getByLabel("Status").selectOption("");
  });
  await step("detail: change status and save internal notes, persisted after reload", async () => {
    await admin.getByText("dana.d@acme-homes.example.com").first().click(); await expect(admin.getByText("We manage forty homes.")).toBeVisible();
    await admin.getByLabel("Status").selectOption("qualified"); await expect(admin.getByText("Saved")).toBeVisible();
    await admin.getByLabel(/Internal notes/).fill("Called Tuesday. Wants pricing."); await admin.getByRole("button", { name: "Save notes" }).click();
    await admin.waitForTimeout(800); await admin.reload(); await expect(admin.getByText("Called Tuesday. Wants pricing.")).toBeVisible();
    if ((await admin.getByLabel("Status").inputValue()) !== "qualified") throw new Error("status not persisted");
    await admin.screenshot({ path: "/home/user/work/shots-lp/leads-detail.png" });
  });
  await step("another organization's owner has no Demo requests link and is refused by the server", async () => {
    const o = await newPage(browser); await login(o, B, "owner@harbor-demo.example.com", pw);
    await expect(o.getByRole("link", { name: "Demo requests" })).toHaveCount(0);
    await o.goto(B + "/leads"); await expect(o.getByText(/Only the platform administrator/)).toBeVisible();
    const st = await o.evaluate(() => fetch("/api/leads/1", { headers: { "X-Propvera-Client": "web" } }).then((r) => r.status)); if (st !== 403) throw new Error("status " + st);
  });
  await step("signed-out visitor cannot read leads", async () => {
    const r = await fetch(B + "/api/leads"); if (r.status !== 401) throw new Error("status " + r.status);
    const r2 = await fetch(B + "/api/public/demo-request"); if (r2.status === 200) throw new Error("public endpoint leaked on GET");
  });
  await browser.close(); srv.stop();
  process.exit(summary() ? 0 : 1);
})();
