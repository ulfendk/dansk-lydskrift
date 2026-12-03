"""Build the Lydskrift Sans font family from Noto Sans.

Run from the repository root:

    uv run --with fonttools,brotli python font/build.py

What it does:
  1. downloads Noto Sans (OFL) into font/source/ if it is not there yet,
  2. subsets it to Latin,
  3. adds a hooked ".stod" variant of every letter: one U-turn hook shape,
     leaving the letter where the pen does (see make_stod_glyphs),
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

VOWELS = ["a", "e", "i", "o", "u", "y", "ae", "oslash", "aring", "acircumflex", "ecircumflex", "odieresis"]
LOWER_CONS = list("bcdfghjklmnpqrstvwxz") + ["eth", "eng"]


def upper(name: str) -> str:
    special = {"ae": "AE", "oslash": "Oslash", "aring": "Aring", "acircumflex": "Acircumflex", "ecircumflex": "Ecircumflex",
               "odieresis": "Odieresis", "eth": "Eth", "eng": "Eng"}
    return special.get(name, name.upper())


VARIANTS = {  # base + ^  ->  variant letter
    "a": "acircumflex", "e": "ecircumflex", "oslash": "odieresis", "d": "eth", "n": "eng",
    "A": "Acircumflex", "E": "Ecircumflex", "Oslash": "Odieresis", "D": "Eth", "N": "Eng",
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


def draw_stroke(ctrl, w: float, taper: float = 0.5) -> tuple[Glyph, float, float]:
    """A pen stroke along the cubic `ctrl`, starting at width w and thinning
    by `taper` towards a rounded tip. Returns (glyph, xmin, xmax)."""
    n = 16
    left, right = [], []
    for i in range(n + 1):
        t = i / n
        x, y = _cubic(ctrl, t)
        dx, dy = _cubic_d(ctrl, t)
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln, dx / ln
        half = w * (1 - taper * _smoothstep(0.2, 1.0, t)) / 2
        right.append((x + nx * half, y + ny * half))
        left.append((x - nx * half, y - ny * half))
    ex, ey = _cubic(ctrl, 1.0)
    dx, dy = _cubic_d(ctrl, 1.0)
    ln = math.hypot(dx, dy)
    tip = w * (1 - taper) / 2 * 1.5
    cap = (ex + dx / ln * tip, ey + dy / ln * tip)
    rnd = lambda pts: [(round(a), round(b)) for a, b in pts]  # noqa: E731
    right, left, cap = rnd(right), rnd(left), rnd([cap])[0]
    # TrueType wants outer contours clockwise (negative signed area)
    poly = right + [cap] + left[::-1]
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))
    pen = TTGlyphPen(None)
    if area > 0:
        pen.moveTo(left[0])
        pen.qCurveTo(*left[1:-1], left[-1])
        pen.qCurveTo(cap, right[-1])
        pen.qCurveTo(*right[-2:0:-1], right[0])
    else:
        pen.moveTo(right[0])
        pen.qCurveTo(*right[1:-1], right[-1])
        pen.qCurveTo(cap, left[-1])
        pen.qCurveTo(*left[-2:0:-1], left[0])
    pen.closePath()
    xs = [p[0] for p in right + left + [cap]]
    return pen.glyph(), min(xs), max(xs)


def cup(x: float, y0: float, width: float, depth: float, end_y: float):
    """Control points of the stød hook: down from (x, y0), round a bottom at
    -depth and back up on the right to end_y, pointing upwards."""
    c = (-8 * depth - y0 - end_y) / 6
    return [(x, y0), (x, c), (x + width, c), (x + width, end_y)]


def tail_loop(x: float, y: float, cross_x: float, a: float):
    """Control points continuing a descender tail that ends heading left: as in
    handwriting, it loops back up and crosses its own stem just below the
    baseline, leaving to the right."""
    return [(x, y), (x - a, y + 0.3 * a), (cross_x - 0.6 * a, -40), (cross_x + 0.85 * a, -10)]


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


# The stød hook has one shape everywhere: a small U-turn below the letter that
# ends pointing back up. No Latin letter has it, so it never reads as part of
# another letter. It leaves the letter where the pen does:
#   letters standing on the line: the (rightmost) stem or leg runs on into it;
#   bowls: it hangs from the lower right of the bowl;
#   descenders: the tail carries on round and curls up.
BOWLS = {"o", "e", "ecircumflex", "ae", "oslash", "odieresis", "eth", "c", "s",
         "O", "AE", "Oslash", "Odieresis", "C", "S", "G", "Q"}
POINTED = {"v", "w", "V", "W"}
TAILS = {"j", "y", "eng", "g", "p", "q"}


def make_stod_glyphs(font: TTFont, bold: bool) -> list[str]:
    hmtx = font["hmtx"]
    made = []
    vowels = VOWELS + [upper(v) for v in VOWELS]
    consonants = LOWER_CONS + [upper(c) for c in LOWER_CONS]
    stem_w = (lambda r: r[1] - r[0])(inside_runs(font, "n", 150)[-1])
    cup_w = 0.9 * stem_w + 70
    depth = 165 if not bold else 175
    end_y = -55

    def add(base, ctrl, w):
        glyph, xmin, xmax = draw_stroke(ctrl, w)
        hook_name = f"_hook.{base}"
        add_glyph(font, hook_name, glyph, 0)
        new_w = max(hmtx[base][0], round(xmax + 0.25 * stem_w))
        add_glyph(font, base + ".stod", composite([(base, 0, 0), (hook_name, 0, 0)]),
                  new_w, min(hmtx[base][1], round(xmin)))
        made.append(base + ".stod")

    for base in vowels + consonants:
        _, ymin, _, _ = bounds(font, base)
        if base in TAILS and ymin < -100:
            # the tail's end: the leftmost ink a little above its lowest point
            yy = ymin + 0.45 * stem_w
            x0, _ = inside_runs(font, base, yy)[0]
            # where the loop crosses back: the descender stroke just below the baseline
            cx0, cx1 = inside_runs(font, base, -40)[-1]
            add(base, tail_loop(x0 + 0.5 * stem_w, yy, (cx0 + cx1) / 2, cup_w * 0.85), stem_w * 0.8)
            continue
        if base in POINTED:
            x0, x1 = inside_runs(font, base, 30)[-1]
            add(base, cup((x0 + x1) / 2, 40, cup_w, depth * 0.9, end_y), min(x1 - x0, stem_w))
            continue
        if base in BOWLS:
            x1 = inside_runs(font, base, 0.5 * stem_w)[-1][1]
            w = stem_w * 0.92
            add(base, cup(x1 - 0.75 * w, 0.4 * stem_w, cup_w * 0.9, depth * 0.95, end_y), w)
            continue
        runs = [r for r in inside_runs(font, base, 150)
                if r[1] - r[0] <= 1.8 * stem_w and is_inside(font, base, (r[0] + r[1]) / 2, 8)]
        if runs:
            x0, x1 = runs[-1]
            add(base, cup((x0 + x1) / 2, 40, cup_w, depth, end_y), min(x1 - x0, stem_w * 1.1))
            continue
        # anything else (slanted or rounded feet): hang it from the right of the foot
        x1 = inside_runs(font, base, 0.5 * stem_w)[-1][1]
        add(base, cup(x1 - 0.5 * stem_w, 0.4 * stem_w, cup_w, depth, end_y), stem_w)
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
    sub.populate(unicodes=UNICODES)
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
