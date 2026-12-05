// P4 sweep: every signed-in page at three widths: no horizontal overflow, no console errors, one h1, every control has an accessible name.
const { startServer, newPage, step, summary, login, chromium } = require("./lib.cjs");
const PAGES = ["/", "/requests", "/work-orders", "/attention", "/recurring", "/risks", "/knowledge", "/approvals", "/verification", "/communications", "/copilot", "/ai-center", "/properties", "/tenants", "/vendors", "/reports", "/analytics", "/property-health", "/settings", "/no-such-page"];
(async () => {
  const srv = await startServer({ seed: true, port: 8019 });
  const browser = await chromium.launch();
  console.log("P4 responsive and accessibility sweep\n");
  for (const w of [360, 768, 1280]) {
    const p = await newPage(browser, { viewport: { width: w, height: 800 } });
    await login(p, srv.base, "owner@maple-demo.example.com", srv.creds.password);
    await step(`width ${w}: ${PAGES.length} pages`, async () => {
      const bad = [];
      for (const path of PAGES) {
        const resp = await p.goto(srv.base + path); await p.waitForTimeout(500);
        const r = await p.evaluate(() => {
          const over = document.documentElement.scrollWidth - window.innerWidth;
          const h1 = document.querySelectorAll("h1").length;
          const unnamed = [...document.querySelectorAll("button, a[href], input:not([type=hidden]), select, textarea")].filter((e) => {
            const n = (e.getAttribute("aria-label") || e.getAttribute("aria-labelledby") || e.innerText || e.value || e.title || "").trim();
            const lab = e.labels && e.labels.length; return !n && !lab && !e.querySelector("img[alt],svg[aria-label]"); }).map((e) => e.outerHTML.slice(0, 80));
          return { over, h1, unnamed, text: document.body.innerText.slice(0, 200) };
        });
        if (r.over > 2) bad.push(`${path} overflow ${r.over}px`);
        if (r.h1 !== 1) bad.push(`${path} has ${r.h1} h1`);
        if (r.unnamed.length) bad.push(`${path} unnamed controls: ${r.unnamed.slice(0, 2).join(" ")}`);
        if (/Something went wrong|Unexpected Application Error/i.test(r.text)) bad.push(`${path} shows an error`);
      }
      if (bad.length) throw new Error(bad.slice(0, 6).join(" || "));
    });
    await step(`width ${w}: no browser errors`, async () => { if (p.problems.length) throw new Error(p.problems.slice(0, 3).join(" | ")); });
    await p.context().close();
  }
  await browser.close(); srv.stop();
  process.exit(summary() ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
