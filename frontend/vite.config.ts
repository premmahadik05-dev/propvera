import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Preload the two fonts the landing page needs first (Inter, DM Serif Display, Latin subsets) so the headline does not reflow when they arrive.
const preloadFonts = () => ({
  name: "preload-fonts",
  transformIndexHtml: { order: "post" as const, handler(_html: string, ctx: { bundle?: Record<string, { fileName: string }> }) {
    const fonts = Object.values(ctx.bundle ?? {}).map((f) => f.fileName).filter((n) => /(dm-serif-display-latin-400-normal|inter-latin-wght-normal).*\.woff2$/.test(n))
      .map((n) => ({ tag: "link", attrs: { rel: "preload", as: "font", type: "font/woff2", href: "/" + n, crossorigin: "" }, injectTo: "head" as const }));
    // Preload only the hero photo (AVIF, responsive); everything else below the fold is lazy-loaded.
    const w = [800, 1600, 2560, 2880].map((x) => `/images/dubai/sheikh-zayed-road-${x}.avif ${x}w`).join(", ");
    return [...fonts, { tag: "link", attrs: { rel: "preload", as: "image", type: "image/avif", imagesrcset: w, imagesizes: "(max-width: 900px) 300vw, 125vw", fetchpriority: "high" }, injectTo: "head" as const }];
  } },
});

export default defineConfig({
  plugins: [react(), preloadFonts()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
  // assetsInlineLimit 0: never inline fonts/images as data: URLs, because the server CSP (default-src 'self') blocks them.
  build: { outDir: "dist", sourcemap: false, assetsInlineLimit: 0 },
});
