// Resident portal, PDF knowledge upload and intake availability in a real browser on seeded demo data.
const { startServer, newPage, step, summary, login, chromium, expect } = require("./lib.cjs");
const pdfBytes = (pages) => { const objs = ["<< /Type /Catalog /Pages 2 0 R >>", `<< /Type /Pages /Kids [${pages.map((_, i) => `${3 + i * 2} 0 R`).join(" ")}] /Count ${pages.length} >>`];
  const n = 3 + pages.length * 2; pages.forEach((t, i) => { objs.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents ${4 + i * 2} 0 R /Resources << /Font << /F1 ${n} 0 R >> >> >>`); const s = `BT /F1 12 Tf 72 700 Td (${t}) Tj ET`; objs.push(`<< /Length ${s.length} >>\nstream\n${s}\nendstream`); });
  objs.push("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"); let out = "%PDF-1.4\n"; const offs = []; objs.forEach((o, i) => { offs.push(out.length); out += `${i + 1} 0 obj\n${o}\nendobj\n`; });
  const x = out.length; out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n` + offs.map((o) => String(o).padStart(10, "0") + " 00000 n \n").join("") + `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${x}\n%%EOF`; return Buffer.from(out); };
(async () => {
  const srv = await startServer({ seed: true, port: 8020 });
  const pw = srv.creds.password, B = srv.base;
  const browser = await chromium.launch();
  console.log("Resident portal, PDF knowledge, intake\n");
  const api = (p, path, method = "GET", body) => p.evaluate(async ([path, method, body]) => { const r = await fetch(path, { method, headers: { "X-Propvera-Client": "web", "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined }); let j = null; try { j = await r.json(); } catch {} return { status: r.status, json: j }; }, [path, method, body]);
  const owner = await newPage(browser, { viewport: { width: 1280, height: 900 } });
  await login(owner, B, "owner@maple-demo.example.com", pw);
  let link;
  await step("PDF: upload in the browser, search, see the page number; scanned PDF is refused with a reason", async () => {
    await owner.goto(B + "/knowledge");
    await owner.getByLabel(/^File/).setInputFiles({ name: "rules.pdf", mimeType: "application/pdf", buffer: pdfBytes(["Parking rules for guests are posted here.", "The trash room key is held at the front desk for residents."]) });
    await owner.getByLabel(/Residents may see answers/).check(); await owner.getByRole("button", { name: "Add document" }).click(); await expect(owner.getByText("Document added")).toBeVisible();
    await owner.getByLabel("Ask your documents").fill("trash room key"); await owner.getByRole("button", { name: "Search", exact: true }).click();
    await expect(owner.getByText(/page 2, passage/)).toBeVisible();
    await owner.getByLabel(/^File/).setInputFiles({ name: "scan.pdf", mimeType: "application/pdf", buffer: pdfBytes([""]) }); await owner.getByRole("button", { name: "Add document" }).click();
    await expect(owner.getByText(/scanned or image-only PDF/)).toBeVisible();
    await owner.screenshot({ path: "/home/user/work/shots-lp/p5-pdf.png" });
  });
  await step("staff invite a tenant from the tenant page", async () => {
    const t = await api(owner, "/api/tenants?page_size=50"); const ten = t.json.items.find((x) => x.email && x.unit_id && x.status === "active"); if (!ten) throw new Error("no tenant with email");
    await owner.goto(B + `/tenants/${ten.id}`); await owner.getByRole("button", { name: /invitation link/ }).click();
    link = await owner.locator("code").innerText(); if (!link.includes("/resident/accept/")) throw new Error("no link " + link);
  });
  const res = await newPage(browser, { viewport: { width: 390, height: 800 } });
  await step("resident accepts the invitation and lands in the portal (mobile viewport)", async () => {
    await res.goto(link); await res.getByLabel("Choose a password").fill(pw); await res.getByRole("button", { name: "Create account" }).click();
    await expect(res.getByRole("heading", { name: "Resident portal" })).toBeVisible();
    const o = await res.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); if (o > 2) throw new Error("overflow " + o);
  });
  await step("assistant quotes the shared document and cites the page; nothing is submitted by asking", async () => {
    await res.getByLabel("Your question").fill("where is the trash room key"); await res.getByRole("button", { name: "Ask" }).click();
    await expect(res.getByText(/held at the front desk/)).toBeVisible(); await expect(res.getByText(/From: rules, page 2/)).toBeVisible();
    await expect(res.getByText("No reports yet")).toBeVisible();
  });
  await step("resident submits a report; staff see it, accept it, and the resident sees the status", async () => {
    await res.getByLabel("What is the problem?").fill("Kitchen faucet drips"); await res.getByLabel("Details").fill("The kitchen faucet drips constantly since yesterday."); await res.getByRole("button", { name: "Submit report" }).click();
    await expect(res.getByText(/Sent to your property manager/)).toBeVisible();
    await owner.goto(B + "/resident-reports"); await expect(owner.getByText("Kitchen faucet drips")).toBeVisible();
    await owner.getByRole("button", { name: "Accept and create request" }).click(); await expect(owner.getByText("Request created")).toBeVisible();
    await res.reload(); await expect(res.getByText("Received").first()).toBeVisible();
    await owner.screenshot({ path: "/home/user/work/shots-lp/p5-resident-reports.png" });
    await res.screenshot({ path: "/home/user/work/shots-lp/p5-resident-portal.png" });
  });
  await step("resident session cannot reach staff pages or the staff API", async () => {
    const r = await api(res, "/api/requests"); if (r.status !== 401) throw new Error("staff API answered " + r.status);
    const m = await api(res, "/api/resident/me"); if (m.status !== 200 || m.json.email === undefined) throw new Error("resident me failed");
    const keys = Object.keys(m.json).sort().join(","); if (keys !== "address,email,name,property,unit") throw new Error("unexpected fields " + keys);
  });
  await step("intake: photo and voice are shown as off, with reasons, when no providers are configured", async () => {
    await owner.goto(B + "/requests"); await owner.getByRole("button", { name: /Log request|New request|Log a request/ }).first().click();
    await expect(owner.getByText(/Photo understanding is off/)).toBeVisible(); await expect(owner.getByText(/Voice intake is off/)).toBeVisible();
  });
  await step("no browser errors were logged (staff and resident pages)", async () => { if (owner.problems.length || res.problems.length) throw new Error([...owner.problems, ...res.problems].slice(0, 3).join(" | ")); });
  await browser.close(); srv.stop();
  process.exit(summary() ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
