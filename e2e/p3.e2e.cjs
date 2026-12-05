// P3 in a real browser on seeded demo data: knowledge upload and cited search, similar cases, cost history, potential risks, restricted member.
const { startServer, newPage, step, summary, login, chromium, expect } = require("./lib.cjs");
(async () => {
  const srv = await startServer({ seed: true, port: 8018 });
  const pw = srv.creds.password, B = srv.base, E = (r) => `${r}@maple-demo.example.com`;
  const browser = await chromium.launch();
  console.log("P3 memory, cost history, risks, knowledge\n");
  const owner = await newPage(browser, { viewport: { width: 1280, height: 900 } });
  await login(owner, B, E("owner"), pw);
  await step("upload a document in the browser and search it with a cited, quoted result", async () => {
    await owner.goto(B + "/knowledge"); await expect(owner.getByRole("heading", { name: "Knowledge" })).toBeVisible();
    await owner.getByLabel(/^File/).setInputFiles("/tmp/kb/handbook.txt"); await owner.getByRole("button", { name: "Add document" }).click();
    await expect(owner.getByText("Document added")).toBeVisible();
    await owner.getByLabel("Ask your documents").fill("where is the water shut-off valve"); await owner.getByRole("button", { name: "Search", exact: true }).click();
    await expect(owner.getByText(/basement boiler room behind the red door/)).toBeVisible(); await expect(owner.getByText(/passage 1 of 1/)).toBeVisible();
    await owner.screenshot({ path: "/home/user/work/shots-lp/p3-knowledge.png" });
  });
  await step("a question the documents cannot answer says so", async () => {
    await owner.getByLabel("Ask your documents").fill("swimming pool lifeguard"); await owner.getByRole("button", { name: "Search", exact: true }).click();
    await expect(owner.getByText("No matching passage")).toBeVisible();
  });
  await step("a bad file type is refused with a reason", async () => {
    await owner.getByLabel(/^File/).setInputFiles({ name: "x.exe", mimeType: "application/octet-stream", buffer: Buffer.from("MZ hello") });
    await owner.getByRole("button", { name: "Add document" }).click(); await expect(owner.getByText(/Supported types/)).toBeVisible();
  });
  await step("request page shows similar past cases and cost history sections", async () => {
    await owner.goto(B + "/requests"); await owner.locator("a[href^='/requests/']").first().click();
    await expect(owner.getByText("Similar past cases")).toBeVisible(); await expect(owner.getByText(/not a quote or an estimate/)).toBeVisible();
    await owner.screenshot({ path: "/home/user/work/shots-lp/p3-request.png" });
  });
  await step("potential risks page is labelled and honest", async () => {
    await owner.goto(B + "/risks"); await expect(owner.getByRole("heading", { name: "Potential risks" })).toBeVisible();
    await expect(owner.getByText(/not a prediction/).first()).toBeVisible();
  });
  await step("mobile: new pages do not overflow horizontally", async () => {
    const mp = await newPage(browser, { viewport: { width: 390, height: 800 } }); await login(mp, B, E("owner"), pw);
    for (const path of ["/knowledge", "/risks"]) { await mp.goto(B + path); await mp.waitForTimeout(700);
      const o = await mp.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); if (o > 2) throw new Error(`${path} overflows by ${o}px`); }
    await mp.context().close();
  });
  await step("no browser errors were logged", async () => { if (owner.problems.length) throw new Error(owner.problems.slice(0, 3).join(" | ")); });
  await browser.close(); srv.stop();
  process.exit(summary() ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
