/* Landing-page motion helpers. No animation library: CSS transitions/keyframes on transform and opacity, driven by one
   IntersectionObserver (reveals) and one passive scroll listener (parallax). Everything is skipped under prefers-reduced-motion,
   and content stays visible if JavaScript or IntersectionObserver is unavailable (the `js-reveal` class is only added once the observer exists). */
import { useEffect } from "react";

export const reducedMotion = () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Adds `in` to [data-reveal] and [data-stagger] elements as they scroll into view. Children of [data-stagger] get an --i index for staggered delays. */
export function useReveal(root: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = root.current; if (!el) return;
    if (reducedMotion() || typeof IntersectionObserver === "undefined") return;
    el.classList.add("js-reveal");
    el.querySelectorAll<HTMLElement>("[data-stagger]").forEach((c) => Array.from(c.children).forEach((k, i) => (k as HTMLElement).style.setProperty("--i", String(i))));
    const timers: number[] = [];
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (!e.isIntersecting) return;
      const t = e.target as HTMLElement; t.classList.add("in"); io.unobserve(t);
      // once the entrance has played, drop the stagger delay so hover transitions on the children respond instantly
      if (t.hasAttribute("data-stagger")) timers.push(window.setTimeout(() => t.classList.add("settled"), 1800));
    }), { rootMargin: "0px 0px -8% 0px", threshold: .08 });
    el.querySelectorAll("[data-reveal], [data-stagger]").forEach((n) => io.observe(n));
    return () => { io.disconnect(); timers.forEach(clearTimeout); };
  }, [root]);
}

/** Subtle parallax: the first child of each [data-parallax] element moves a few percent of its height against the scroll, only while the element is on screen.
 *  The child is pre-scaled so its edges never show. transform only; one rAF per scroll frame. */
export function useParallax(root: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = root.current; if (!el) return;
    if (reducedMotion() || typeof IntersectionObserver === "undefined") return;
    const items = Array.from(el.querySelectorAll<HTMLElement>("[data-parallax]")).map((host) => ({ host, kid: host.firstElementChild as HTMLElement | null, strength: Number(host.dataset.parallax) || .05, scale: Number(host.dataset.scale) || 1.12, visible: false }));
    let raf = 0;
    const paint = () => {
      raf = 0; const vh = window.innerHeight;
      for (const it of items) {
        if (!it.visible || !it.kid) continue;
        const r = it.host.getBoundingClientRect();
        const rel = Math.max(-1, Math.min(1, (r.top + r.height / 2 - vh / 2) / vh)); // -1 above centre ... 1 below
        it.kid.style.transform = `translate3d(0, ${(rel * it.strength * r.height).toFixed(1)}px, 0) scale(${it.scale})`;
      }
    };
    const queue = () => { if (!raf) raf = requestAnimationFrame(paint); };
    const io = new IntersectionObserver((es) => { es.forEach((e) => { const it = items.find((i) => i.host === e.target); if (it) it.visible = e.isIntersecting; }); queue(); }, { rootMargin: "10% 0px" });
    items.forEach((i) => { io.observe(i.host); if (i.kid) i.kid.style.willChange = "transform"; });
    window.addEventListener("scroll", queue, { passive: true }); window.addEventListener("resize", queue);
    return () => { io.disconnect(); window.removeEventListener("scroll", queue); window.removeEventListener("resize", queue); if (raf) cancelAnimationFrame(raf); items.forEach((i) => { if (i.kid) { i.kid.style.transform = ""; i.kid.style.willChange = ""; } }); };
  }, [root]);
}
