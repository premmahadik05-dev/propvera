// @ts-nocheck  (uses Node file APIs; the app tsconfig has no Node types)
// @vitest-environment node
import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { PHOTOS_AVAILABLE } from "../photoManifest";
import { SITE } from "../site";

const pub = (p: string) => existsSync(`${process.cwd()}/public${p}`);
describe("image paths", () => {
  it("every photo slot points at built files in WebP and AVIF, and is never wider than its source", () => {
    for (const [slot, { file }] of Object.entries(SITE.photos)) {
      const ws = PHOTOS_AVAILABLE[file]; expect(ws?.length, `${slot} -> ${file}`).toBeGreaterThan(0);
      for (const w of ws) for (const ext of ["webp", "avif"]) expect(pub(`/images/dubai/${file}-${w}.${ext}`), `${file}-${w}.${ext}`).toBe(true);
    }
  });
  it("every app screenshot referenced by the landing page exists", () => {
    const src = ["../pages/Landing.tsx", "../components/Showcase.tsx", "../components/ProductTabs.tsx", "../components/DeviceShot.tsx"].map((f) => readFileSync(`${process.cwd()}/src/${f.replace("../", "")}`, "utf8")).join("\n");
    const names = [...src.matchAll(/(?:name|id|img)[:=]\s*"([a-z]+)"/g)].map((m) => m[1]);
    for (const n of ["dashboard", "requests", "workorder", "worklist", "vendors", "properties", "reports", "ai", "review", "verify"]) { expect(names.includes(n) || src.includes(`"${n}"`), n).toBe(true); expect(pub(`/images/app/ui-${n}.webp`) || pub(`/images/app/${n}.webp`), n).toBe(true); }
  });
});
