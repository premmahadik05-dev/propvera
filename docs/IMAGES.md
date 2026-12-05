# Images on the website (v2.2)

## What is used now
- **Product screenshots** (`frontend/public/images/app/*.webp`): real screenshots of this app, taken from the running build with the seeded fictional demo data, by signing in as the demo owner in Chromium (Playwright) and saving WebP at quality 84. The dashboard image is 1440x900; the others are 1200x640. Retake them after UI changes so the website does not show an outdated product.
- **Hero and sign-in background**: an original SVG skyline drawn in code (`ArchitectureArt` in `frontend/src/components/brand.tsx`). No licence is needed.

## Why there are no photos
The design brief asked for luxury real-estate photography. The build sandbox could not reach any photo source (Wikimedia Commons, Unsplash, Pexels and Openverse were all blocked by its network proxy), so no photo was downloaded and none is hotlinked. Inventing an image credit was not an option.

## Dubai imagery (v2.4)
Five images were supplied by the owner (AI-generated in another tool; illustrative, not Propvera product imagery). Sources are in `frontend/photo-source/` (see its README for the original file names). `python scripts/make-photos.py` (needs `pip install pillow`) writes optimized WebP files to `frontend/public/images/dubai/` and records them in `src/photoManifest.ts`. Images are never upscaled.

| Source | Size | Used for |
|---|---|---|
| `dubai-hero` (wide cinematic Burj sunset with yacht) | 1672x941, the sharpest | full-screen hero (slow zoom-in, navy overlay); final call-to-action background; sign-in left panel |
| `dubai-marina` | 836x470 | "Residential portfolios" section |
| `luxury-villa` | 836x471 | beside the "Platform capabilities" heading |
| `palm-jumeirah` | 836x471 | "Featured locations" storytelling section |
| `dubai-skyline` (the other Burj sunset) | 836x470 | "Why Propvera" panel |

**Resolution limits, plainly:** only the hero is above 1600 px wide, and none reaches 4K. The four 836 px images are shown at about 1x on a desktop (roughly 580 to 790 px wide) and are not used full-width. On a 2x (retina) screen they will look softer. For a sharper site, supply larger originals under the same names (3840 px wide for the hero, 1600 px or more for the others) and run the script again; no code change is needed.

Each image is a responsive `<picture>` (WebP, with `srcset` and `sizes`), `object-fit: cover` with a per-slot focal point in `frontend/src/site.ts`, alt text, lazy loading except the hero, and the SVG skyline as a fallback if a file is missing or fails to load. A note on the page says the imagery is illustrative and created with an AI image tool. Before launch, check the generating tool's terms allow commercial website use, and edit the alt text in `site.ts` if you replace an image.

The file mapping was checked in Chromium: every image loaded (0 failures, 0 HTTP errors) at 1440 px desktop, 390 px mobile and on the sign-in page. AVIF is deliberately not used: a missing AVIF would not fall back to WebP.

## Licence checklist (for any photo you add)
Use only images whose licence or tool terms permit commercial website use, keep the licence page or tool terms, and avoid Google Images, property portals or developer brochures. Generated images of real landmarks can be inaccurate; review them before publishing.


## Update: two photos supplied on 2026-12-05
| Source file | Size | Where it is used |
|---|---|---|
| `sheikh-zayed-road` (real-looking dusk photo of Sheikh Zayed Road towers) | 2880x1921, the sharpest | landing hero (preloaded as AVIF, WebP fallback) and the sign-in panel. Sizes 800, 1600, 2560 and 2880 are written, never upscaled |
| `downtown-dubai` (Downtown towers by the water) | 678x452, small | a 340px thumbnail in the residential section only. It shows **visible third-party Emaar branding** on the towers, so check you may publish it, or replace it |

* `npm run photos` now writes AVIF (quality 62) beside every WebP. `HeroVisual` offers AVIF first, then WebP.
* The hero is the only image preloaded. Everything else is lazy-loaded.
* Rights to both files are unverified. Origin and licence are not recorded; confirm before any public launch.
* The older AI-generated images stay for the call-to-action band (dubai-hero 1672px), the security background and the residential and capability cards (836px).


## Image slots: current files and what to supply (updated 2026-12-05)
Only product screenshots (`public/images/app/ui-*.webp`, 1800x1125, real app, fictional data) are real UI. Photos are scenery. Nothing is upscaled: the build writes sizes up to the source width only. To replace a slot, drop an original with the SAME name into `frontend/photo-source/` (png, jpg or webp) and run `npm run photos`, then `npm run build`.

| Slot (src/site.ts) | Where it shows | Current file (source px) | Interim status | Recommended replacement |
|---|---|---|---|---|
| `hero`, `signin` | landing hero, sign-in panel | `sheikh-zayed-road` 2880x1921 | sharp | 3840 wide or more if you want true 4K |
| `cta` | demo-request band | `sheikh-cta` crop 2880x1100 of the same photo | sharp, but the same photo as the hero | **original cinematic luxury Dubai residential photo, 2880x1100 or wider** (name `sheikh-cta.png`) |
| `why` | security section background | `sheikh-towers` crop 1900x1150 | sharp, not a smart-building visual | **premium smart-building security visual, 2560x1200 or wider** (`sheikh-towers.png`) |
| `residence` | residential card | `sheikh-gold` crop 1300x975 | sharp, not maintenance-themed | **maintenance / property operations photo, 1600x1200 or larger** (`sheikh-gold.png`) |
| `capabilities` | capabilities card | `sheikh-road` crop 1300x975 | sharp, not vendor-themed | **vendor coordination photo, 1600x1200 or larger** (`sheikh-road.png`) |
| `downtown` | 340px thumbnail | `downtown-dubai` 678x452 | fine at 340px only; shows Emaar branding | optional, 1400x933 or larger |

The crops are native-resolution regions of the 2880px photo you supplied; they are stand-ins until the themed originals arrive and are not claimed to depict maintenance, vendors or security. The earlier AI-generated images (836px) are no longer built. The combined PROPVERA reference composite (1672x941, with baked-in text, icons and logo) was deliberately NOT used or cropped.

### The three panels you supplied on 2026-12-05 (not placed as-is)
| File as uploaded | Pixels | Decision |
|---|---|---|
| CTA banner (1155x336) | 1155x336 | Text, logo and buttons are baked in. Only its right-hand, text-free region (skyline and balcony tower) is used: `cta-residence`, **515x336, native size**, shown at most 300 CSS px wide in the demo-request section. It is not stretched. |
| Security shield panel (577x296) | 577x296 | Not used. The text claims ("Enterprise-Grade Security", "24/7 Monitoring and Reliability") and a generated logo on the shield cannot be cropped out, and the remaining clean area is about 140px wide. The security slot keeps a crop of the sharp 2880px photo. |
| Feature cards (572x292) | 572x292 | Not used. The technician wears a PROPVERA uniform, and the text-free photo areas are only about 170x120 px. The card slots keep their crops of the 2880px photo. |
Separate text-free originals are still needed for the security and card slots (see the table above).
