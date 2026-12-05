// Shared helpers for the Chromium end-to-end tests. Starts a real Propvera server on a throwaway data folder.
const { spawn, spawnSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path");
const { chromium } = require("playwright");
const ROOT = path.resolve(__dirname, "..");
const PY = path.join(ROOT, ".venv", "bin", "python");

async function startServer({ ai = "none", seed = false, port = 8011 } = {}) {
  const data = fs.mkdtempSync(path.join(os.tmpdir(), "pv-e2e-"));
  const env = { ...process.env, PROPVERA_DATA_DIR: data, ANTHROPIC_API_KEY: "", PROPVERA_AI_PROVIDER: ai === "stub" ? "stub" : "",
    PROPVERA_DEMO_MODE: "true", SMTP_HOST: "", RATE_LIMIT_PER_MINUTE: "100000", AUTH_RATE_LIMIT_PER_15MIN: "1000", AI_RATE_LIMIT_PER_MINUTE: "1000" };
  let creds = null;
  if (seed) {
    const r = spawnSync(PY, ["-m", "app.seed"], { cwd: path.join(ROOT, "backend"), env, encoding: "utf8" });
    if (r.status !== 0) throw new Error("seed failed: " + r.stderr);
    creds = { password: /Password for every demo user: (\S+)/.exec(r.stdout)[1] };
  }
  const proc = spawn(PY, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(port)], { cwd: path.join(ROOT, "backend"), env, stdio: ["ignore", "pipe", "pipe"] });
  let log = ""; proc.stdout.on("data", (d) => (log += d)); proc.stderr.on("data", (d) => (log += d));
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 60; i++) { try { const r = await fetch(base + "/api/health"); if (r.ok) break; } catch {} await new Promise((r) => setTimeout(r, 500)); if (i === 59) throw new Error("server did not start\n" + log); }
  return { base, creds, data, stop: () => { proc.kill("SIGTERM"); fs.rmSync(data, { recursive: true, force: true }); }, log: () => log };
}

async function newPage(browser, opts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, ...opts });
  const page = await ctx.newPage();
  page.problems = [];
  page.on("pageerror", (e) => page.problems.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) page.problems.push("console: " + m.text()); });
  return page;
}

let n = 0, failed = 0;
async function step(name, fn) {
  try { await fn(); n++; console.log(`  ok   ${n}. ${name}`); }
  catch (e) { n++; failed++; console.log(`  FAIL ${n}. ${name}\n       ${String(e.message).split("\n")[0]}`); }
}
const summary = () => { console.log(`\n${n - failed}/${n} steps passed`); return failed === 0; };
async function login(page, base, email, password) {
  await page.goto(base + "/login");
  await page.getByLabel("Email").fill(email); await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("navigation", { name: "Primary" }).waitFor();
}
module.exports = { startServer, newPage, step, summary, login, chromium };

// Minimal expect() (no @playwright/test dependency). Each assertion waits up to 8 s.
function expect(loc) {
  const T = { timeout: 8000 };
  return {
    toBeVisible: () => loc.first().waitFor({ state: "visible", ...T }),
    toBeHidden: () => loc.first().waitFor({ state: "hidden", ...T }),
    toBeDisabled: async () => { await loc.first().waitFor({ state: "visible", ...T }); const end = Date.now() + 8000; while (Date.now() < end) { if (await loc.first().isDisabled()) return; await new Promise((r) => setTimeout(r, 100)); } throw new Error("expected disabled"); },
    toBeEnabled: async () => { await loc.first().waitFor({ state: "visible", ...T }); if (!(await loc.first().isEnabled())) throw new Error("expected enabled"); },
    toContainText: async (t) => { const end = Date.now() + 8000; let last = ""; while (Date.now() < end) { try { last = await loc.first().innerText({ timeout: 1000 }); if (t instanceof RegExp ? t.test(last) : last.includes(t)) return; } catch {} await new Promise((r) => setTimeout(r, 100)); } throw new Error(`expected text ${t}, got "${last}"`); },
    toHaveCount: async (n) => { const end = Date.now() + 8000; let c; while (Date.now() < end) { c = await loc.count(); if (c === n) return; await new Promise((r) => setTimeout(r, 100)); } throw new Error(`expected count ${n}, got ${c}`); },
  };
}
module.exports.expect = expect;
