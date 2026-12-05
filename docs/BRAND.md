# Propvera brand identity (final: Option A "Tower Portal")

## The emblem
A chamfered monolith (flat top, 45-degree shoulders) with a stepped tower cut out of it as negative space: the gateway you walk through is also the skyline. It is drawn on a 64 x 64 grid and is mirror-symmetric about the vertical axis. It is one solid shape with one cut-out, so there is no fine detail to drop at small sizes; it is used unchanged from 16 px to print.

Selection history (`docs/brand/logo-selection-sheet.png` shows the last round): an earlier arch-with-letter-P direction was dropped by the founder, who asked for a mark that is not a P monogram. Three gateway concepts were compared, "Signature Gateway" was chosen, and it was refined into two options. The founder approved Option A, "Tower Portal"; Option B, a stepped silhouette, was not used. 

Honest limits: at very small sizes the mark can read partly as a letter "A" or a generic arch. **No trademark or similarity search was run.** Arch and tower forms are common in real-estate and construction branding, so get a professional clearance check before registering the mark or launching the brand.

## Colours
Midnight #101D32, Royal Navy #172A43, Graphite #26364A, Champagne Gold #C6A66A, Warm Ivory #F4F1EA, White #FFFFFF. Gold is used sparingly: emblem, hairlines, accents. No gradients or metallic effects.

## Wordmark
PROPVERA in Inter Medium (500), all caps, tracking 0.34 em. In the SVG files the letters are converted to outlines, so they need no font. In the app it is live Inter text with the same settings. Headings use DM Serif Display.

Tagline: Intelligent Operations. Exceptional Property Experiences.

## Files (`frontend/public/brand/`, `frontend/public/`)
| File | Use |
|---|---|
| `logo-gold-on-navy.svg` | Primary logo: gold on Midnight |
| `logo-white-on-navy.svg` | White on Midnight |
| `logo-navy-on-ivory.svg` | Midnight on Ivory |
| `logo-transparent-light.svg` / `logo-transparent-dark.svg` | Transparent background: for dark surfaces (gold + ivory) / for light surfaces (navy) |
| `logo-tagline-gold-on-navy.svg` | Logo with the tagline |
| `logo-stacked-*.svg` | Stacked lockups (emblem above the wordmark): gold on navy, navy on ivory, white on navy, transparent for dark and for light surfaces |
| `logo-compact.svg` | Small horizontal lockup for navigation |
| `png/*.png` | High-resolution PNG exports of every lockup and emblem (2400 px wide horizontal, 1600 px stacked, 1024 px emblems); transparent where the SVG has no background |
| `emblem-gold.svg`, `emblem-white.svg`, `emblem-navy.svg` | Standalone emblem, transparent, for any size |
| `sidebar-icon.svg` | Rounded Royal Navy tile with the gold emblem: sidebar, avatars, small slots |
| `app-icon.svg`, `icon-192.png`, `icon-512.png` | Application icon (full-bleed Midnight square, safe for maskable icons) |
| `/favicon.svg`, `favicon-16/32/48/64.png`, `/favicon.ico` (16, 32, 48), `/apple-touch-icon.png`, `/site.webmanifest` | Browser tab and home-screen icons |

## Rules
- Clear space around the lockup: at least the width of one step of the tower opening (about an eighth of the emblem height).
- Minimum sizes: emblem 16 px; horizontal logo 120 px wide.
- Do not recolour, stretch, add shadows or gradients, or place the gold logo on ivory (use navy there).
- Measured contrast ratios: gold on Midnight 7.3:1, Ivory on Midnight 15.0:1, White on Midnight 16.9:1, Midnight on Ivory 15.0:1 (all above the 3:1 WCAG minimum for graphics). Gold on Ivory is only 2.1:1, which fails, so use the navy logo on light backgrounds.

## Regenerating
Everything is built from one definition in `frontend/brand/build_brand.py` (emblem geometry, colours, outlined wordmark): `python brand/build_brand.py` (needs `pip install fonttools brotli`), then `NODE_PATH=$(npm root -g) node brand/rasterize.cjs` for the PNG/ICO files (needs Playwright with Chromium and Pillow). The script also writes `src/brandPaths.ts`, which the React `BrandMark` component uses, so the app and the files always match.

## In the app
`BrandMark`, `Logo` and `BrandLoader` in `src/components/brand.tsx`. Motion is restrained: a short emblem and wordmark entrance on the website nav and sign-in, a lighter-gold hover with a thin gold underline on the wordmark, line-draw accents on the hero label and sign-in corners, and a pulsing emblem while the session loads. All of it is switched off by `prefers-reduced-motion`.
