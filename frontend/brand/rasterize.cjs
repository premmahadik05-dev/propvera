// Makes PNG and ICO files from the SVG brand assets (needs Playwright with Chromium, and Python Pillow for the ICO).
// Run from frontend/:  NODE_PATH=$(npm root -g) node brand/rasterize.cjs
const { chromium } = require("playwright"); const fs = require("fs"); const path = require("path"); const { spawnSync } = require("child_process");
const pub = path.join(__dirname, "..", "public"); const out = path.join(pub, "brand");
const jobs = [["favicon.svg", "favicon-16.png", 16], ["favicon.svg", "favicon-32.png", 32], ["favicon.svg", "favicon-48.png", 48], ["favicon.svg", "favicon-64.png", 64],
  ["favicon.svg", "apple-touch-icon.png", 180], ["brand/app-icon.svg", "icon-192.png", 192], ["brand/app-icon.svg", "icon-512.png", 512]];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  for (const [src, name, size] of jobs) {
    const svg = fs.readFileSync(path.join(pub, src), "utf8");
    await p.setViewportSize({ width: size, height: size });
    await p.setContent(`<body style="margin:0;background:transparent"><img style="width:${size}px;height:${size}px;display:block" src="data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}"></body>`);
    await p.waitForTimeout(100);
    const dest = name.startsWith("apple") ? path.join(pub, name) : path.join(out, name);
    await p.screenshot({ path: dest, omitBackground: true, clip: { x: 0, y: 0, width: size, height: size } });
  }
  // High-resolution exports (PNG, transparent where the SVG has no background) into public/brand/png/
  const hi = fs.readdirSync(out).filter((f) => f.endsWith(".svg") && !f.startsWith("app-icon") && !f.startsWith("sidebar"));
  fs.mkdirSync(path.join(out, "png"), { recursive: true });
  for (const f of hi) {
    const svg = fs.readFileSync(path.join(out, f), "utf8"); const vb = svg.match(/viewBox="([-\d. ]+)"/)[1].split(" ").map(Number);
    const target = f.startsWith("emblem") ? 1024 : f.startsWith("logo-stacked") ? 1600 : 2400; const w = target, h = Math.round(target * vb[3] / vb[2]);
    await p.setViewportSize({ width: w, height: h });
    await p.setContent(`<body style="margin:0;background:transparent"><img style="width:${w}px;height:${h}px;display:block" src="data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}"></body>`);
    await p.waitForTimeout(100);
    await p.screenshot({ path: path.join(out, "png", f.replace(".svg", ".png")), omitBackground: true, clip: { x: 0, y: 0, width: w, height: h } });
  }
  await b.close();
  const py = spawnSync("python3", ["-c", `from PIL import Image\nim=[Image.open(r'${out}/favicon-%d.png' % s) for s in (16,32,48)]\nim[2].save(r'${pub}/favicon.ico', sizes=[(16,16),(32,32),(48,48)], append_images=im[:2])`]);
  if (py.status !== 0) console.log("ICO not written (needs Python Pillow):", String(py.stderr));
  console.log("PNG and ICO files written");
})();
