"""Turn the Dubai source photos into optimized WebP sizes for the website.

Put dubai-hero, dubai-marina, palm-jumeirah and luxury-villa (.png, .jpg or .webp) in
frontend/photo-source/ (or frontend/public/images/), then run `npm run photos` (needs Python and Pillow: pip install pillow).
Writes public/images/dubai/<name>-<width>.webp (800, 1600, 2560, 3840 where the source is large enough, plus the source width; never upscaled) and src/photoManifest.ts.
"""
import sys
from pathlib import Path
from PIL import Image, ImageOps

root = Path(__file__).resolve().parent.parent
srcs, out = [root / "photo-source", root / "public" / "images"], root / "public" / "images" / "dubai"
# Sections that use a crop of a sharp source at its NATIVE resolution (no resizing up). A file with the same name in photo-source/
# (e.g. photo-source/sheikh-cta.png) overrides the crop, so supplying a better photo is just a file drop.
CROPS = {"sheikh-cta": ("sheikh-zayed-road", (0, 760, 2880, 1860)), "sheikh-towers": ("sheikh-zayed-road", (0, 100, 1900, 1250)),
         "sheikh-gold": ("sheikh-zayed-road", (1500, 300, 2800, 1275)), "sheikh-road": ("sheikh-zayed-road", (200, 900, 1500, 1875))}
NAMES = ["sheikh-zayed-road", *CROPS, "downtown-dubai", "cta-residence"]  # only what the site uses; the older AI-generated sources stay in photo-source/ but are no longer built
WIDTHS = [800, 1600, 2560, 3840]
out.mkdir(parents=True, exist_ok=True)
for old in [*out.glob("*.webp"), *out.glob("*.avif")]: old.unlink()
done = {}
for n in NAMES:
    f = next((p for d in srcs for ext in (".png", ".jpg", ".jpeg", ".webp") for p in [d / (n + ext)] if p.exists()), None)
    if not f and n in CROPS:
        base = next((p for d in srcs for ext in (".png", ".jpg", ".jpeg", ".webp") for p in [d / (CROPS[n][0] + ext)] if p.exists()), None)
        if base: f = ("crop", base, CROPS[n][1])
    if not f: print(f"MISSING  {n}  (expected frontend/photo-source/{n}.png or .jpg, or frontend/public/images/)"); continue
    im = ImageOps.exif_transpose(Image.open(f[1])).convert("RGB").crop(f[2]) if isinstance(f, tuple) else ImageOps.exif_transpose(Image.open(f)).convert("RGB")
    print(f"found    {n}: {im.width}x{im.height}" + ("  (below 1600px wide: use only in small areas, it is never upscaled)" if im.width < 1600 else ""))
    # widths up to the source width, plus the source width itself; nothing is ever upscaled
    ws = sorted({w for w in WIDTHS if w < im.width} | {im.width})
    for w in ws:
        r = im if w == im.width else im.resize((w, round(w * im.height / im.width)), Image.LANCZOS)
        r.save(out / f"{n}-{w}.webp", quality=84, method=6)
        try: r.save(out / f"{n}-{w}.avif", quality=62, speed=6)
        except Exception as e: print("avif skipped:", e)
    done[n] = ws
body = ", ".join(f'"{k}": {v}' for k, v in done.items())
(root / "src" / "photoManifest.ts").write_text("// Written by `npm run photos` (scripts/make-photos.py). Photo name -> widths of its optimized WebP files.\nexport const PHOTOS_AVAILABLE: Record<string, number[]> = {" + body + "};\n")
print("available:", done or "none")
