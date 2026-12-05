# Landing page motion

Everything is CSS (transitions and keyframes on `transform` and `opacity`) plus two small helpers in `frontend/src/motion.ts`. No animation library was added: the JavaScript bundle grew by about 5 KB (gzip about 1.4 KB), and the CSS by about 12 KB.

| Area | What it does | Where |
|---|---|---|
| Hero | Slow zoom on the photograph (28 s), headline revealed word by word through a mask, staggered tagline, lead, buttons and note, a soft gold light drifting across the scene, a gold hairline that draws along the hero footer, a plumb line that drops into the next section | `styles.css` "Landing page motion", `Landing.tsx` |
| Scroll | Fade-up reveals, staggered lists (`data-stagger`), a navy curtain that slides off each photograph, subtle parallax on the hero and the photo cards (`data-parallax`), animated gold dividers and vertical architectural lines on dark sections | `motion.ts` (`useReveal`, `useParallax`) |
| Interaction | Button sheen and arrow nudge, nav underline, card and list elevation with a gold border, icon draw-in and hover turn, image zoom on feature screenshots, animated mobile menu (slide, fade, staggered links) | `styles.css` |
| Product showcase | The five workflow stages beside real screenshots of this app, with auto-advance while on screen, pause/play, and direct selection | `components/Showcase.tsx` |
| Final call to action and footer | Staggered entrance, slow background drift, a soft light, hover motion on links | `styles.css` |

## What the showcase shows (and does not)
Each stage is paired with a screenshot of the running app with fictional demo data: requests inbox, the AI suggestion panel, a work order awaiting spend approval, the vendor directory, and a completed work order awaiting verification. The caption says only what the screenshot shows. The AI screenshot is the real "AI is not configured" state of this demo build, and its caption says so. No statistics or capabilities are invented.

## Performance and accessibility rules followed
- Only `transform` and `opacity` are animated; parallax moves one element per image inside an `overflow: hidden` frame; one `IntersectionObserver` for reveals and one passive scroll listener (requestAnimationFrame-throttled, only for elements on screen).
- No layout shift: the measured cumulative layout shift is 0. Inter and DM Serif Display (Latin) are preloaded from `index.html` by a small Vite plugin, which removed a font-swap reflow of the hero that measured 0.15 before.
- `prefers-reduced-motion: reduce`: no reveal states are applied (content is simply visible), no parallax, no auto-advance, transitions are effectively instant, and the hero zoom and light are off.
- Without JavaScript or `IntersectionObserver`, content stays visible (hidden states exist only under the `js-reveal` class that the script adds).
- The mobile menu uses `visibility` so closed links are not focusable.
- `.lp` uses `overflow-x: clip` (not `hidden`) so `position: sticky` works for the showcase.

## Verified and not verified
Verified in Chromium (desktop 1440 px, phone 390 px, reduced-motion emulation): no console errors other than the expected 401 from the signed-out session check, no horizontal overflow, no content stuck hidden after scrolling, all images load, the mobile menu opens and closes, the showcase stages can be selected, layout shift 0, frame pacing of about 16.7 ms while scrolling (headless software rendering, so indicative only).
**Not verified:** how smooth or tasteful the motion feels. Screenshots and timings cannot prove that; please judge it by eye on a real phone and a real laptop. Safari and Firefox were not tested, nor was a low-end phone.
