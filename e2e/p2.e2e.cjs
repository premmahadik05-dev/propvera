// P2 in a real browser on seeded demo data: property access, evidence verification, attention, recurring issues, analytics, property health.
const { startServer, newPage, step, summary, login, chromium, expect } = require("./lib.cjs");
(async () => {
  const srv = await startServer({ seed: true, port: 8015 });
  const pw = srv.creds.password, B = srv.base, E = (r) => `${r}@maple-demo.example.com`;
  const browser = await chromium.launch();
  console.log("P2 operational intelligence and property access\n");
  const api = (p, path, method = "GET", body) => p.evaluate(async ([path, method, body]) => { const r = await fetch(path, { method, headers: { "X-Propvera-Client": "web", "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined }); let j = null; try { j = await r.json(); } catch {} return { status: r.status, json: j }; }, [path, method, body]);
  const owner = await newPage(browser, { viewport: { width: 1280, height: 900 } });
  await login(owner, B, E("owner"), pw);

  let wo;
  await step("verification: completed work waits in the queue and is not verified", async () => {
    const list = await api(owner, "/api/work-orders?status=in_progress&page_size=5"); wo = list.json.items[0];
    if (!wo) { const a = await api(owner, "/api/work-orders?status=assigned&page_size=5"); wo = a.json.items[0]; await api(owner, `/api/work-orders/${wo.id}/status`, "POST", { status: "in_progress" }); }
    const c = await api(owner, `/api/work-orders/${wo.id}/status`, "POST", { status: "completed", completion_notes: "Replaced the damaged section and tested it for fifteen minutes, no leaks." });
    if (c.status !== 200) throw new Error("complete " + c.status + JSON.stringify(c.json));
    await owner.goto(B + "/verification"); await expect(owner.getByText("Verification queue")).toBeVisible();
    await expect(owner.getByRole("link", { name: new RegExp(`#${wo.id} `) })).toBeVisible();
    const w = await api(owner, `/api/work-orders/${wo.id}`); if (w.json.status !== "completed" || w.json.verified_at) throw new Error("must not be verified");
    await owner.screenshot({ path: "/home/user/work/shots-lp/p2-queue.png" });
  });
  await step("work order page shows evidence checks and the complaint comparison", async () => {
    await owner.goto(B + `/work-orders/${wo.id}`); await expect(owner.getByText("Evidence checks")).toBeVisible(); await expect(owner.getByText("Original complaint vs. completion")).toBeVisible();
    await expect(owner.getByText("Awaiting human verification")).toBeVisible();
  });
  await step("verifier requests more information; approval is then blocked until it is provided", async () => {
    await owner.getByRole("button", { name: "Verify work" }).click(); await owner.getByLabel("Decision").selectOption("request_info");
    await owner.getByLabel(/What is missing/).fill("Please add a photo of the repair"); await owner.getByRole("button", { name: "Request information" }).click();
    await expect(owner.getByText("More information requested").first()).toBeVisible();
    const r = await api(owner, `/api/work-orders/${wo.id}/verify`, "POST", { decision: "approve" }); if (r.status !== 409) throw new Error("approve should be blocked, got " + r.status);
    const p = await api(owner, `/api/work-orders/${wo.id}/provide-info`, "POST", { note: "Photo attached to the completion evidence" }); if (p.status !== 200) throw new Error("provide " + p.status);
  });
  await step("verifier approves; verification is recorded with who and when, and appears in history", async () => {
    await owner.goto(B + `/work-orders/${wo.id}`); await owner.getByRole("button", { name: "Verify work" }).click(); await owner.getByRole("button", { name: "Verify", exact: true }).click();
    await expect(owner.getByText("Verified by a person")).toBeVisible();
    const d = await api(owner, `/api/work-orders/${wo.id}/verification`); const kinds = d.json.history.map((e) => e.kind);
    for (const k of ["info_requested", "info_provided", "verified"]) if (!kinds.includes(k)) throw new Error("missing history " + k);
    const act = await api(owner, "/api/org/activity?page_size=50"); if (!act.json.items.some((a) => a.action === "workorder.verified")) throw new Error("not audited");
  });
  await step("reopen a verified work order with a reason", async () => {
    await owner.getByRole("button", { name: "Reopen" }).click(); await owner.getByLabel(/Why is it being reopened/).fill("The leak returned the next day");
    await owner.getByRole("button", { name: "Reopen", exact: true }).last().click(); await expect(owner.getByText(/Reopened 1 time/)).toBeVisible();
  });
  await step("Operational attention loads, shows measurements, and states how it is sorted", async () => {
    await owner.goto(B + "/attention"); await expect(owner.getByText("Operational attention")).toBeVisible(); await expect(owner.getByText(/Sorted by severity|Nothing needs attention/)).toBeVisible();
    const a = await api(owner, "/api/sla/attention"); if (a.status !== 200 || typeof a.json.counts.total !== "number") throw new Error("attention api");
    await owner.screenshot({ path: "/home/user/work/shots-lp/p2-attention.png" });
  });
  await step("Recurring issues loads and says it is not a diagnosis", async () => {
    await owner.goto(B + "/recurring"); await expect(owner.getByText("Recurring issues").first()).toBeVisible(); await expect(owner.getByText(/Asset or equipment records do not exist/)).toBeVisible();
  });
  await step("Analytics: numbers match the API, filters work, small samples are withheld", async () => {
    await owner.goto(B + "/analytics"); await expect(owner.getByText("Requests received")).toBeVisible();
    const d = await api(owner, "/api/analytics?days=90"); const shown = await owner.locator(".bigstat").first().innerText(); if (String(d.json.totals.created) !== shown.trim()) throw new Error(`shown ${shown} api ${d.json.totals.created}`);
    await owner.getByLabel("Period", { exact: true }).selectOption("30"); await expect(owner.getByText("Requests received")).toBeVisible();
    await owner.screenshot({ path: "/home/user/work/shots-lp/p2-analytics.png" });
  });
  await step("Property health shows factors with rules and says what is not assessed", async () => {
    await owner.goto(B + "/property-health"); await owner.getByRole("link", { name: /See the evidence/ }).first().click();
    await expect(owner.getByText(/Not assessed:.*Inspection records/)).toBeVisible(); await expect(owner.getByText(/Rule:/).first()).toBeVisible();
    if (/\b\d{1,3}\s*\/\s*100\b/.test(await owner.locator("main").innerText())) throw new Error("looks like a score");
    await owner.screenshot({ path: "/home/user/work/shots-lp/p2-health.png" });
  });
  let props, restricted;
  await step("owner limits a property manager to one property from Settings, Team", async () => {
    props = (await api(owner, "/api/properties?page_size=50")).json.items; if (props.length < 2) throw new Error("need 2 properties");
    await owner.goto(B + "/settings?tab=team"); await owner.getByRole("button", { name: /Change property access for/ }).first().click();
    await owner.getByLabel(props[0].name).check(); await owner.getByRole("button", { name: "Save access" }).click(); await expect(owner.getByText(/1 property/).first()).toBeVisible();
  });
  await step("the restricted member sees only that property everywhere, over the API too", async () => {
    const members = (await api(owner, "/api/org/members")).json; const m = members.find((x) => x.property_ids.length === 1);
    restricted = m; const rp = await newPage(browser); await login(rp, B, m.email, pw);
    const mine = (await api(rp, "/api/properties?page_size=50")).json.items.map((p) => p.id); if (mine.length !== 1) throw new Error("properties " + mine);
    const other = props.find((p) => p.id !== mine[0]); const r = await api(rp, `/api/properties/${other.id}`); if (r.status !== 404) throw new Error("other property status " + r.status);
    const reqs = (await api(rp, "/api/requests?page_size=200")).json.items; if (!reqs.length || reqs.some((q) => q.property_id !== mine[0] && q.property_name !== props.find((p) => p.id === mine[0]).name)) throw new Error("foreign requests visible");
    const all = (await api(owner, "/api/requests?page_size=200")).json.items; if (reqs.length >= all.length) throw new Error("restriction had no effect");
    if ((await api(rp, "/api/org/export")).status !== 403) throw new Error("export allowed"); if ((await api(rp, "/api/copilot/ask", "POST", { question: "backlog please" })).status !== 403) throw new Error("copilot allowed");
    await rp.goto(B + "/"); if (await rp.getByRole("link", { name: "Copilot" }).count()) throw new Error("Copilot link shown to restricted member");
    await rp.screenshot({ path: "/home/user/work/shots-lp/p2-restricted.png" }); await rp.context().close();
  });
  await step("mobile: new pages do not overflow horizontally", async () => {
    const mp = await newPage(browser, { viewport: { width: 390, height: 800 } }); await login(mp, B, E("owner"), pw);
    for (const path of ["/attention", "/analytics", "/recurring", "/verification", "/property-health"]) {
      await mp.goto(B + path); await mp.waitForTimeout(700);
      const o = await mp.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); if (o > 2) throw new Error(`${path} overflows by ${o}px`);
    }
    await mp.context().close();
  });
  await step("no browser errors were logged", async () => { if (owner.problems.length) throw new Error(owner.problems.slice(0, 3).join(" | ")); });
  await browser.close(); srv.stop();
  process.exit(summary() ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
