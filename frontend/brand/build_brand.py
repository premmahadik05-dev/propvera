"""Generates every Propvera logo asset from one emblem definition.

  python brand/build_brand.py            (run from frontend/; needs: pip install fonttools brotli)

Writes: public/brand/*.svg (wordmark converted to outlines, so the SVGs need no font), public/favicon.svg,
src/brandPaths.ts (the same emblem geometry for the React components). PNG and ICO files are made from the SVGs by
brand/rasterize.cjs. Colours: Midnight #101D32, Champagne Gold #C6A66A, Warm Ivory #F4F1EA, White #FFFFFF.
"""
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "brand"
INTER = ROOT / "node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2"
NAVY, DEEP, GOLD, IVORY, WHITE = "#101D32", "#172A43", "#C6A66A", "#F4F1EA", "#FFFFFF"
TAGLINE = "Intelligent Operations. Exceptional Property Experiences."

# ---- The emblem (approved final, Option A "Tower Portal"): a chamfered monolith (flat top, 45-degree shoulders) with a stepped tower cut out of it
#      as negative space, so the doorway and the skyline are the same shape. viewBox 64 x 64, mirror-symmetric about x = 32.
OUTER = "M8 62V18L24 2H40L56 18V62Z"
OPENING = "M21 62V44H25V30H29V16H35V30H39V44H43V62Z"
EMB_W, EMB_H = 64, 64


def emblem(color, detail=True, attrs=""):
    """`detail` is kept for call compatibility; the final emblem has no fine detail that needs dropping at small sizes."""
    return f'<path{attrs} fill="{color}" fill-rule="evenodd" d="{OUTER}{OPENING}"/>'


_font = None
def font():
    global _font
    if _font is None:
        _font = instancer.instantiateVariableFont(TTFont(INTER), {"wght": 500})
    return _font


def text(s, cap, tracking, x0, baseline, weight_font=None):
    f = weight_font or font(); gs = f.getGlyphSet(); cmap = f.getBestCmap(); upm = f["head"].unitsPerEm
    k = cap / f["OS/2"].sCapHeight; x = x0; parts = []
    for i, ch in enumerate(s):
        g = gs[cmap[ord(ch)]]; pen = SVGPathPen(gs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip(".")); g.draw(TransformPen(pen, (k, 0, 0, -k, x, baseline)))
        parts.append(pen.getCommands()); x += g.width * k + (tracking * upm * k if i < len(s) - 1 else 0)
    return " ".join(p for p in parts if p), x - x0


def r(n):
    return f"{n:.2f}".rstrip("0").rstrip(".")


def lockup(emb_color, word_color, bg=None, h=64, cap=17, track=0.34, gap=18, pad=14, tagline=None, detail=True, title="Propvera"):
    """Horizontal lockup. Approved proportions: emblem height 64, wordmark cap height 17 (0.266 of the emblem), gap 18 (0.28)."""
    ew = h * EMB_W / EMB_H
    if tagline:
        wd, ww = text("PROPVERA", cap, track, ew + gap, h * 0.5)
        _, tw1 = text(tagline, 1, 0.04, 0, 0); tcap = ww / tw1
        td, tw = text(tagline, tcap, 0.04, ew + gap, h * 0.5 + cap * 0.95 + tcap * 2.2)
        wd_full = f'<path fill="{word_color}" d="{wd}"/><path fill="{word_color}" opacity=".78" d="{td}"/>'
    else:
        wd, ww = text("PROPVERA", cap, track, ew + gap, h / 2 + cap / 2)
        wd_full = f'<path fill="{word_color}" d="{wd}"/>'
    W = ew + gap + ww; H = h
    vb = f"{r(-pad)} {r(-pad)} {r(W + 2 * pad)} {r(H + 2 * pad)}"
    bgrect = f'<rect x="{r(-pad)}" y="{r(-pad)}" width="{r(W + 2 * pad)}" height="{r(H + 2 * pad)}" fill="{bg}"/>' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" aria-label="{title}"><title>{title}</title>{bgrect}'
            f'<g transform="scale({r(h / EMB_H)})">{emblem(emb_color, detail)}</g>{wd_full}</svg>\n')


def stacked(emb_color, word_color, bg=None, h=96, cap=17, track=0.34, gap=18, pad=24, title="Propvera"):
    """Stacked lockup (presentations, splash screens): emblem centred above the wordmark. Same emblem, cap height, tracking and gap as the horizontal lockup."""
    ew = h * EMB_W / EMB_H
    _, ww = text("PROPVERA", cap, track, 0, 0)
    W = max(ew, ww); ex = (W - ew) / 2; wx = (W - ww) / 2
    wd, _ = text("PROPVERA", cap, track, wx, h + gap + cap)
    H = h + gap + cap
    vb = f"{r(-pad)} {r(-pad)} {r(W + 2 * pad)} {r(H + 2 * pad)}"
    bgrect = f'<rect x="{r(-pad)}" y="{r(-pad)}" width="{r(W + 2 * pad)}" height="{r(H + 2 * pad)}" fill="{bg}"/>' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" aria-label="{title}"><title>{title}</title>{bgrect}'
            f'<g transform="translate({r(ex)} 0) scale({r(h / EMB_H)})">{emblem(emb_color, True)}</g><path fill="{word_color}" d="{wd}"/></svg>\n')


def sidebar_icon():
    """Small rounded navy tile with the emblem: sidebar, chat/avatar slots, 24 to 64 px."""
    s = 64; h = s * 0.62; k = h / EMB_H; w = EMB_W * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {s} {s}" role="img" aria-label="Propvera"><title>Propvera</title>'
            f'<rect width="{s}" height="{s}" rx="14" fill="{DEEP}"/><g transform="translate({r((s - w) / 2)} {r((s - h) / 2)}) scale({r(k)})">{emblem(GOLD, False)}</g></svg>\n')


def emblem_svg(color, detail=True, title="Propvera emblem"):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {EMB_W} {EMB_H}" role="img" aria-label="{title}"><title>{title}</title>{emblem(color, detail)}</svg>\n'


def tile(size, scale, rx, detail):
    h = size * scale; s = h / EMB_H; w = EMB_W * s
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" role="img" aria-label="Propvera"><title>Propvera</title>'
            f'<rect width="{size}" height="{size}" rx="{rx}" fill="{NAVY}"/><g transform="translate({r((size - w) / 2)} {r((size - h) / 2)}) scale({r(s)})">{emblem(GOLD, detail)}</g></svg>\n')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        # horizontal lockups
        "logo-gold-on-navy.svg": lockup(GOLD, GOLD, NAVY),               # 1. primary
        "logo-navy-on-ivory.svg": lockup(NAVY, NAVY, IVORY),             # 3. light background
        "logo-transparent-light.svg": lockup(GOLD, IVORY),               # 4. transparent, for dark surfaces
        "logo-transparent-dark.svg": lockup(NAVY, NAVY),                 # 4. transparent, for light surfaces
        "logo-white-on-navy.svg": lockup(WHITE, WHITE, NAVY),            # 5. white monochrome
        "logo-white-transparent.svg": lockup(WHITE, WHITE),              # 5. white monochrome, transparent
        "logo-tagline-gold-on-navy.svg": lockup(GOLD, GOLD, NAVY, h=76, cap=20.2, gap=21, pad=18, tagline=TAGLINE),
        "logo-compact.svg": lockup(GOLD, IVORY, h=34, cap=9, track=0.34, gap=9.5, pad=2, detail=False),  # dashboard navigation
        # 2. stacked lockups
        "logo-stacked-gold-on-navy.svg": stacked(GOLD, GOLD, NAVY),
        "logo-stacked-navy-on-ivory.svg": stacked(NAVY, NAVY, IVORY),
        "logo-stacked-transparent-light.svg": stacked(GOLD, IVORY),
        "logo-stacked-transparent-dark.svg": stacked(NAVY, NAVY),
        "logo-stacked-white-on-navy.svg": stacked(WHITE, WHITE, NAVY),
        # emblems
        "emblem-gold.svg": emblem_svg(GOLD), "emblem-white.svg": emblem_svg(WHITE), "emblem-navy.svg": emblem_svg(NAVY),
        # 7. app / sidebar icons
        "app-icon.svg": tile(512, 0.62, 0, True),  # full-bleed square, safe for maskable icons
        "sidebar-icon.svg": sidebar_icon(),
    }
    for old in ("mobile-nav.svg", "emblem-simple-gold.svg"):  # superseded (the final emblem has one detail level)
        (OUT / old).unlink(missing_ok=True)
    for n, s in files.items():
        (OUT / n).write_text(s, encoding="utf-8")
    (ROOT / "public" / "favicon.svg").write_text(tile(64, 0.9, 14, False), encoding="utf-8")
    (ROOT / "src" / "brandPaths.ts").write_text(
        "// Generated by brand/build_brand.py: do not edit. The Propvera emblem geometry (viewBox 0 0 64 64).\n"
        f'export const EMBLEM = {{ outer: "{OUTER}", opening: "{OPENING}" }};\n', encoding="utf-8")
    print("wrote", len(files) + 1, "svg files and src/brandPaths.ts")


if __name__ == "__main__":
    main()
