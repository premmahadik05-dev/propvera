# Propvera design system (v2.2)

All styles live in `frontend/src/styles.css` (plain CSS, no framework). Shared components are in `frontend/src/components/`.

## Colour
| Token | Value | Use |
|---|---|---|
| `--midnight` | #101D32 | Sidebar, primary buttons, headings on light backgrounds |
| `--navy` | #172A43 | Secondary dark surfaces, chart series |
| `--graphite` | #26364A | Dark borders, hover on dark surfaces |
| `--gold` | #C6A66A | Accents only: active nav marker, focus ring, highlights, buttons on dark backgrounds |
| `--gold-ink` | #7D6232 | Gold-toned text on light backgrounds (meets contrast; #C6A66A on white does not) |
| `--ivory` | #F4F1EA | Page background |
| `#FFFFFF` | white | Cards and surfaces |
| `--slate` | #687A8E | Table headers, secondary icons |
| `--success` / `--warning` / `--error` | #238568 / #C58A36 / #C65353 | Status colours (darker text variants in `:root` keep contrast) |
| blue / violet | see `:root` | Information and AI tints |

Violet is reserved for AI: every AI suggestion carries a violet "Suggestion only" label and a "Human approval is required" note.

## Type
- UI and body: Inter (variable), bundled from `@fontsource-variable/inter`.
- Display headings: DM Serif Display 400 (regular and italic, latin subset), bundled from `@fontsource/dm-serif-display`.
- Both fonts are SIL Open Font License 1.1 and served from the app itself (no Google Fonts call). Vite is set to never inline them as `data:` URLs because the server's Content-Security-Policy blocks those.

## Components (`components/ui.tsx`, `charts.tsx`, `brand.tsx`, `ViewToggle.tsx`)
Buttons (`.btn` primary, gold, ghost, danger, outline-light; sizes sm/lg), Card and `Panel`, `StatCard` (KPI), `StatusBadge`/`PriorityBadge`, `Modal`/`Confirm`, `Field`, `PasswordInput` (show/hide), `SearchInput`, `Stepper` (workflow), `Avatar`, `Empty` (with icon), toasts, `Donut`, `BarList`, `ColumnChart`, `Meter`, `ViewToggle` (cards/table), `BrandMark`/`Logo`/`BrandLoader`, `ArchitectureArt` (generated SVG skyline), `PropertyThumb` (generated SVG building per property type).

## Logo
See `docs/BRAND.md`: the "Tower Portal" emblem (a chamfered monolith with a stepped tower cut out of it), the PROPVERA wordmark (Inter 500, tracked), and the asset set in `frontend/public/brand/`. `BrandMark`, `Logo` and `BrandLoader` live in `components/brand.tsx`.

## Imagery
See `docs/IMAGES.md`. The landing page uses real screenshots of this app (fictional demo data). The hero and sign-in panel use an original generated SVG skyline; optional photo slots in `frontend/src/site.ts` fall back to it if empty or broken. No third-party photos are bundled.

## Motion
Short (150 to 220 ms) fades and lifts in the app. The landing page adds a hero fade-in and scroll reveals (IntersectionObserver, no animation library), and the nav gains a solid background after scrolling. `prefers-reduced-motion` turns all of it off and shows every section immediately.
