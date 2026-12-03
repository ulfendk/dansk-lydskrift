"""Build the Lydskrift Sans font family from Noto Sans.

Run from the repository root:

    uv run --with fonttools,brotli python font/build.py

What it does:
  1. downloads Noto Sans (OFL) into font/source/ if it is not there yet,
  2. subsets it to Latin,
  3. adds a hooked ".stod" variant of every letter (an ogonek on vowels, a
     descending tail on consonants with a stem on the baseline),
  4. replaces GSUB with the Lydskrift input ligatures (see SPEC.md):
        <letter>'  -> letter with stød hook
        a^ ø^ d^ n^ -> â ö ð ŋ   (and capitals)
        ''  ^^     -> literal ' and ^
  5. writes TTF + WOFF2 to site/fonts/.
"""

from __future__ import annotations

import io
import math
import sys
import urllib.request
import zipfile
from pathlib import Path

from fontTools import subset
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.pointInsidePen import PointInsidePen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import OVERLAP_COMPOUND, GlyphComponent, Glyph

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "font" / "source"
OUT = ROOT / "site" / "fonts"
NOTO_URL = (
    "https://github.com/notofonts/latin-greek-cyrillic/releases/download/"
    "NotoSans-v2.015/NotoSans-v2.015.zip"
)
FAMILY = "Lydskrift Sans"
VERSION = "1.000"
STYLES = ["Regular", "Bold"]

# Unicode ranges kept from Noto Sans.
UNICODES = [
    *range(0x20, 0x7F),  # ASCII
    *range(0xA0, 0x250),  # Latin-1, Latin Extended-A/B
    *range(0x250, 0x2B0),  # IPA
    *range(0x2B0, 0x370),  # modifier letters, combining diacritics
    *range(0x1E00, 0x1F00),  # Latin Extended Additional
    *range(0x2000, 0x2070),  # general punctuation
    0x20AC, 0x2122, 0x2190, 0x2192, 0x2212, 0x25CC, 0xFEFF,
]

VOWELS = ["a", "e", "i", "o", "u", "y", "ae", "oslash", "aring", "acircumflex", "odieresis"]
# Precomposed ogonek letters Noto already designed; reused for the stød vowel.
PRECOMPOSED = {"a": "aogonek", "e": "eogonek", "i": "iogonek", "u": "uogonek", "o": "uni01EB",
               "A": "Aogonek", "E": "Eogonek", "I": "Iogonek", "U": "Uogonek", "O": "uni01EA"}
LOWER_CONS = list("bcdfghjklmnpqrstvwxz") + ["eth", "eng"]


def upper(name: str) -> str:
    special = {"ae": "AE", "oslash": "Oslash", "aring": "Aring", "acircumflex": "Acircumflex",
               "odieresis": "Odieresis", "eth": "Eth", "eng": "Eng"}
    return special.get(name, name.upper())


VARIANTS = {  # base + ^  ->  variant letter
    "a": "acircumflex", "oslash": "odieresis", "d": "eth", "n": "eng",
    "A": "Acircumflex", "Oslash": "Odieresis", "D": "Eth", "N": "Eng",
}
# Unicode letters that already mean "letter with stød" are drawn the same way.
PRECOMPOSED_STOD = {
    "uni0146": "n", "uni013C": "l", "uni0157": "r", "uni0163": "t", "uni1E11": "d",
    "uni0145": "N", "uni013B": "L", "uni0156": "R", "uni0162": "T", "uni1E10": "D",
}


def fetch_sources() -> None:
    want = [SRC / f"NotoSans-{s}.ttf" for s in STYLES] + [SRC / "OFL.txt"]
    if all(p.exists() for p in want):
        return
    SRC.mkdir(parents=True, exist_ok=True)
    print("downloading Noto Sans …", file=sys.stderr)
    data = urllib.request.urlopen(NOTO_URL).read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for s in STYLES:
            (SRC / f"NotoSans-{s}.ttf").write_bytes(z.read(f"NotoSans/unhinted/ttf/NotoSans-{s}.ttf"))
        (SRC / "OFL.txt").write_bytes(z.read("OFL.txt"))


def inside_runs(font: TTFont, name: str, y: float, step: int = 2) -> list[tuple[int, int]]:
    """Horizontal runs (x0, x1) where the glyph is inked along the line at height y."""
    gs = font.getGlyphSet()
    width = font["hmtx"][name][0]
    runs, start = [], None
    for x in range(-100, width + 100, step):
        pen = PointInsidePen(gs, (x, y))
        gs[name].draw(pen)
        if pen.getResult():
            start = x if start is None else start
        elif start is not None:
            runs.append((start, x - step))
            start = None
    return runs


def is_inside(font: TTFont, name: str, x: float, y: float) -> bool:
    gs = font.getGlyphSet()
    pen = PointInsidePen(gs, (x, y))
    gs[name].draw(pen)
    return pen.getResult()


def bounds(font: TTFont, name: str):
    g = font["glyf"][name]
    g.recalcBounds(font["glyf"])
    return g.xMin, g.yMin, g.xMax, g.yMax


def _cubic(p, t):
    mt = 1 - t
    return tuple(mt**3 * p[0][i] + 3 * mt**2 * t * p[1][i] + 3 * mt * t**2 * p[2][i] + t**3 * p[3][i] for i in (0, 1))


def _cubic_d(p, t):
    mt = 1 - t
    return tuple(3 * mt**2 * (p[1][i] - p[0][i]) + 6 * mt * t * (p[2][i] - p[1][i]) + 3 * t**2 * (p[3][i] - p[2][i])
                 for i in (0, 1))


def _smoothstep(a, b, t):
    x = min(1.0, max(0.0, (t - a) / (b - a)))
    return x * x * (3 - 2 * x)


def draw_hook(cx: float, w: float, top: float, depth: float, radius: float, taper: float = 0.62) -> tuple[Glyph, float]:
    """The stød hook as a pen stroke: it carries on down out of the letter at
    x = cx with the letter's own stroke width w, turns at `depth` below the
    baseline and flicks up to the right, thinning towards a rounded tip.
    Returns the glyph and its rightmost x."""
    yb = -depth
    ctrl = [(cx, top), (cx, yb - 0.08 * radius), (cx + 0.7 * radius, yb - 0.08 * radius),
            (cx + 1.15 * radius, yb + 0.62 * radius)]
    n = 14
    left, right = [], []
    for i in range(n + 1):
        t = i / n
        x, y = _cubic(ctrl, t)
        dx, dy = _cubic_d(ctrl, t)
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln, dx / ln  # normal: points right of a downward stroke
        half = w * (1 - taper * _smoothstep(0.25, 1.0, t)) / 2
        right.append((x + nx * half, y + ny * half))
        left.append((x - nx * half, y - ny * half))
    ex, ey = _cubic(ctrl, 1.0)
    dx, dy = _cubic_d(ctrl, 1.0)
    ln = math.hypot(dx, dy)
    tip_half = w * (1 - taper) / 2
    cap = (ex + dx / ln * tip_half * 1.6, ey + dy / ln * tip_half * 1.6)
    r = lambda pts: [(round(a), round(b)) for a, b in pts]  # noqa: E731
    right, left, cap = r(right), r(left), r([cap])[0]
    pen = TTGlyphPen(None)
    pen.moveTo(right[0])
    pen.qCurveTo(*right[1:-1], right[-1])
    pen.qCurveTo(cap, left[-1])
    pen.qCurveTo(*left[-2:0:-1], left[0])
    pen.closePath()
    xmax = max(p[0] for p in right + left + [cap])
    return pen.glyph(), xmax


def ogonek_offset(font: TTFont, precomposed: str) -> float:
    """Where Noto puts the ogonek in a precomposed letter, as an x offset of the
    ogonek glyph (measured on the part of the outline below the baseline)."""
    gs = font.getGlyphSet()

    def low_xmin(name):
        pen = DecomposingRecordingPen(gs)
        gs[name].draw(pen)
        xs = [pt[0] for _op, args in pen.value for pt in args if isinstance(pt, tuple) and pt[1] < -60]
        return min(xs)

    return low_xmin(precomposed) - low_xmin("ogonek")


def add_glyph(font: TTFont, name: str, glyph: Glyph, width: int, lsb: int | None = None) -> None:
    glyf = font["glyf"]
    order = font.getGlyphOrder()
    if name not in glyf.keys():
        order.append(name)
        font.setGlyphOrder(order)
    glyf[name] = glyph
    glyph.recalcBounds(glyf)
    font["hmtx"][name] = (width, lsb if lsb is not None else getattr(glyph, "xMin", 0))


def composite(parts: list[tuple[str, int, int]]) -> Glyph:
    g = Glyph()
    g.numberOfContours = -1
    g.components = []
    for i, (n, x, y) in enumerate(parts):
        c = GlyphComponent()
        c.glyphName, c.x, c.y = n, x, y
        c.flags = OVERLAP_COMPOUND if i == 0 else 0
        g.components.append(c)
    return g


# How each letter gets its hook. The hook always leaves the letter where the pen
# would: from the foot of a stem, from the point of a v, or (as an ogonek) from
# the bottom of a bowl.
BOWL_REF = {  # bowl letter -> (reference letter with a Noto ogonek, how to align)
    "ae": ("e", "right"), "oslash": ("o", "center"), "odieresis": ("o", "center"), "eth": ("o", "center"),
    "AE": ("E", "right"), "Oslash": ("O", "center"), "Odieresis": ("O", "center"),
}
POINTED = {"v", "w", "y", "V", "W"}
LEFT_STEM = {"eng"}  # ŋ: its right stem is the descender, so hook the left one
BRANCH = {"j"}  # j: the stem runs on into the descender, so the hook branches off its right side


def make_stod_glyphs(font: TTFont, bold: bool) -> list[str]:
    hmtx = font["hmtx"]
    made = []
    vowels = VOWELS + [upper(v) for v in VOWELS]
    consonants = LOWER_CONS + [upper(c) for c in LOWER_CONS]
    stem_w = (lambda r: r[1] - r[0])(inside_runs(font, "n", 150)[-1])
    ref_dx = {"o": ogonek_offset(font, "uni01EB"), "e": ogonek_offset(font, "eogonek"),
              "O": ogonek_offset(font, "uni01EA"), "E": ogonek_offset(font, "Eogonek")}
    depth, radius = (150, 1.35 * stem_w) if not bold else (160, 1.1 * stem_w)
    hooks = 0

    def add_hook(base, cx, w, top, d, rad):
        nonlocal hooks
        hook, xmax = draw_hook(cx, w, top, d, rad)
        hook_name = f"_hook.{base}"
        add_glyph(font, hook_name, hook, 0)
        width = hmtx[base][0]
        # let the tip overhang into the next letter's space a little, like an ogonek
        new_w = max(width, round(xmax - 0.35 * stem_w))
        add_glyph(font, base + ".stod", composite([(base, 0, 0), (hook_name, 0, 0)]), new_w, hmtx[base][1])
        hooks += 1

    for base in vowels + consonants:
        name = base + ".stod"
        if base in PRECOMPOSED:  # ą ę į ǫ ų and capitals: Noto's own design
            src = PRECOMPOSED[base]
            add_glyph(font, name, composite([(src, 0, 0)]), hmtx[src][0], hmtx[src][1])
            made.append(name)
            continue
        if base in ("aring", "acircumflex", "Aring", "Acircumflex"):  # same foot as a / A
            ref = "aogonek" if base.islower() else "Aogonek"
            dx = ogonek_offset(font, ref)
            add_glyph(font, name, composite([(base, 0, 0), ("ogonek", round(dx), 0)]), hmtx[ref][0], hmtx[base][1])
            made.append(name)
            continue
        if base in BOWL_REF:
            ref, align = BOWL_REF[base]
            bx0, _, bx1, _ = bounds(font, base)
            rx0, _, rx1, _ = bounds(font, ref)
            shift = (bx1 - rx1) if align == "right" else ((bx0 + bx1) - (rx0 + rx1)) / 2
            dx = round(ref_dx[ref] + shift)
            add_glyph(font, name, composite([(base, 0, 0), ("ogonek", dx, 0)]), hmtx[base][0], hmtx[base][1])
            made.append(name)
            continue
        if base in POINTED:
            runs = inside_runs(font, base, 12)
            x0, x1 = runs[-1]
            w = min(x1 - x0, stem_w)
            add_hook(base, (x0 + x1) / 2, w, 40, depth * 0.72, radius * 0.85)
            made.append(name)
            continue
        # stems: runs a little above the baseline that also reach down to it
        runs = [r for r in inside_runs(font, base, 150)
                if r[1] - r[0] <= 1.8 * stem_w and is_inside(font, base, (r[0] + r[1]) / 2, 8)]
        if runs:
            x0, x1 = runs[0] if base in LEFT_STEM else runs[-1]
            if base in BRANCH:
                w = (x1 - x0) * 0.8
                add_hook(base, x1 - w / 2, w, 0, depth * 0.55, radius * 0.8)
            else:
                add_hook(base, (x0 + x1) / 2, x1 - x0, 60, depth, radius)
            made.append(name)
            continue
        # anything else (rounded feet: c, s, J …): an ogonek under the right side
        xmin, _, xmax, _ = bounds(font, base)
        _, _, ogx_max, _ = bounds(font, "ogonek")
        dx = round(xmax + 25 - ogx_max)
        add_glyph(font, name, composite([(base, 0, 0), ("ogonek", dx, 0)]),
                  max(hmtx[base][0], dx + ogx_max + 15), hmtx[base][1])
        made.append(name)
    return made


def feature_code(font: TTFont) -> str:
    names = set(font.getGlyphOrder())
    stodable = sorted(n[:-5] for n in names if n.endswith(".stod"))
    lines = ["languagesystem DFLT dflt;", "languagesystem latn dflt;", ""]
    lines.append(f"@STODBASE = [{' '.join(stodable)}];")
    lines.append("@QUOTE = [quotesingle quoteright];")
    lines.append("")
    # 1. variant letters and the ^^ escape
    lines.append("lookup VARIANT {")
    lines.append("  sub asciicircum asciicircum by asciicircum;")
    for b, v in VARIANTS.items():
        lines.append(f"  sub {b} asciicircum by {v};")
    lines.append("} VARIANT;")
    # 2. stød hooks; a doubled quote after a letter is a literal quote, not stød
    lines.append("lookup STOD_PRE {")
    for ps, letter in PRECOMPOSED_STOD.items():
        if ps in names:
            lines.append(f"  sub {ps} by {letter}.stod;")
    lines.append("} STOD_PRE;")
    lines.append("lookup STOD_LIG {")
    for b in stodable:
        lines.append(f"  sub {b} quotesingle by {b}.stod;")
        lines.append(f"  sub {b} quoteright by {b}.stod;")
    lines.append("} STOD_LIG;")
    lines.append("lookup STOD {")
    lines.append("  ignore sub @STODBASE' @QUOTE' @QUOTE;")
    lines.append("  sub @STODBASE' lookup STOD_LIG @QUOTE';")
    lines.append("} STOD;")
    lines.append("lookup ESCAPE {")
    lines.append("  sub quotesingle quotesingle by quotesingle;")
    lines.append("  sub quoteright quoteright by quoteright;")
    lines.append("} ESCAPE;")
    body = "  lookup VARIANT;\n  lookup STOD_PRE;\n  lookup STOD;\n  lookup ESCAPE;"
    for tag in ("rlig", "liga", "calt"):
        lines.append(f"feature {tag} {{\n{body}\n}} {tag};")
    return "\n".join(lines) + "\n"


def rename(font: TTFont, style: str) -> None:
    name = font["name"]
    ps = f"LydskriftSans-{style}"
    copyright_ = (name.getDebugName(0) or "") + "; Lydskrift additions Copyright 2026 The Dansk Lydskrift Authors"
    keep = {}
    for rec in list(name.names):
        if rec.nameID in (7, 8, 9, 11, 12, 16, 17, 18, 21, 22, 25):
            name.removeNames(nameID=rec.nameID)
    keep[0] = copyright_
    keep[1] = FAMILY
    keep[2] = style
    keep[3] = f"{VERSION};LYDS;{ps}"
    keep[4] = f"{FAMILY} {style}" if style != "Regular" else FAMILY
    keep[5] = f"Version {VERSION}; based on Noto Sans 2.015"
    keep[6] = ps
    keep[8] = "Dansk Lydskrift (derived from Noto Sans by The Noto Project Authors)"
    keep[10] = "Phonemic Danish spelling font with input ligatures. Derived from Noto Sans."
    keep[11] = "https://github.com/ulfendk/dansk-lydskrift"
    for nid, value in keep.items():
        name.setName(value, nid, 3, 1, 0x409)
        name.setName(value, nid, 1, 0, 0)
    font["head"].fontRevision = float(VERSION)
    if "CFF " in font:
        raise SystemExit("expected TrueType outlines")


def build(style: str) -> None:
    font = TTFont(SRC / f"NotoSans-{style}.ttf")
    opts = subset.Options()
    opts.layout_features = ["kern", "mark", "mkmk"]
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.glyph_names = True
    opts.hinting = False
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=UNICODES, glyphs=["ogonek", "uni01EB", "uni01EA"])
    sub.subset(font)
    if "GSUB" in font:
        del font["GSUB"]
    made = make_stod_glyphs(font, bold=(style == "Bold"))
    addOpenTypeFeaturesFromString(font, feature_code(font), tables=["GSUB"])
    rename(font, style)
    font["post"].formatType = 2.0
    font["maxp"].recalc(font)
    OUT.mkdir(parents=True, exist_ok=True)
    ttf = OUT / f"LydskriftSans-{style}.ttf"
    font.save(ttf)
    font.flavor = "woff2"
    font.save(OUT / f"LydskriftSans-{style}.woff2")
    print(f"{ttf.relative_to(ROOT)}: {len(made)} stød glyphs, {len(font.getGlyphOrder())} glyphs")


def main() -> None:
    fetch_sources()
    for style in STYLES:
        build(style)
    (OUT / "OFL.txt").write_bytes((SRC / "OFL.txt").read_bytes())


if __name__ == "__main__":
    main()
