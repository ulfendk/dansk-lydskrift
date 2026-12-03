"""Build the Lydskrift font families (Sans and Serif, nine weights, upright
and italic) from Noto Sans and Noto Serif.

Run from the repository root:

    uv run --with fonttools,brotli,skia-pathops python font/build.py

What it does, for each of the 36 styles:
  1. downloads Noto Sans and Noto Serif (OFL) into font/source/ if needed,
  2. subsets them to Latin,
  3. adds a hooked ".stod" variant of every letter: one U-turn hook shape,
     leaving the letter where the pen does (see make_stod_glyphs),
  4. replaces GSUB with the Lydskrift input ligatures (see SPEC.md):
        <letter>'  -> letter with stød hook
        a^ ø^ d^ n^ -> â ö ð ŋ   (and capitals)
        ''  ^^     -> literal ' and ^
  5. writes TTF + WOFF2 to site/fonts/, plus lydskrift.css (@font-face rules
     for the whole family) and Lydskrift-fonts.zip (all TTFs + license).
"""

from __future__ import annotations

import io
import math
import sys
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fontTools import subset
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.pointInsidePen import PointInsidePen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import OVERLAP_COMPOUND, GlyphComponent, Glyph
from pathops import Path as SkPath, PathOp, op

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "font" / "source"
OUT = ROOT / "site" / "fonts"
RELEASES = "https://github.com/notofonts/latin-greek-cyrillic/releases/download/"
FAMILIES = {  # Lydskrift family -> Noto source family
    "Sans": "NotoSans",
    "Serif": "NotoSerif",
}
NOTO_VERSION = "v2.015"
VERSION = "1.100"
WEIGHTS = [("Thin", 100), ("ExtraLight", 200), ("Light", 300), ("Regular", 400), ("Medium", 500),
           ("SemiBold", 600), ("Bold", 700), ("ExtraBold", 800), ("Black", 900)]


def style_name(weight: str, italic: bool) -> str:
    """Noto's file style names: Regular, Italic, Bold, BoldItalic, LightItalic, …"""
    if not italic:
        return weight
    return "Italic" if weight == "Regular" else weight + "Italic"


STYLES = [(fam, w, it) for fam in FAMILIES for w, _ in WEIGHTS for it in (False, True)]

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


def source_path(fam: str, weight: str, italic: bool) -> Path:
    return SRC / f"{FAMILIES[fam]}-{style_name(weight, italic)}.ttf"


def fetch_sources() -> None:
    SRC.mkdir(parents=True, exist_ok=True)
    for fam, noto in FAMILIES.items():
        want = [source_path(fam, w, it) for f, w, it in STYLES if f == fam]
        if all(p.exists() for p in want) and (SRC / "OFL.txt").exists():
            continue
        print(f"downloading {noto} …", file=sys.stderr)
        url = f"{RELEASES}{noto}-{NOTO_VERSION}/{noto}-{NOTO_VERSION}.zip"
        data = urllib.request.urlopen(url).read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for p in want:
                p.write_bytes(z.read(f"{noto}/unhinted/ttf/{p.name}"))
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


def _rect(x0, y0, x1, y1) -> SkPath:
    p = SkPath()
    pen = p.getPen()
    pen.moveTo((x0, y0)); pen.lineTo((x0, y1)); pen.lineTo((x1, y1)); pen.lineTo((x1, y0)); pen.closePath()
    return p


class Upright:
    """A glyph outline with the italic slant taken out, for measuring and
    cutting; `glyph()` puts the slant back."""

    def __init__(self, font: TTFont, name: str, slant: float) -> None:
        self.slant = slant
        gs = font.getGlyphSet()
        self.path = SkPath()
        gs[name].draw(TransformPen(self.path.getPen(glyphSet=gs), (1, 0, -slant, 1, 0, 0)))
        self.xmin, _, self.xmax, _ = self.path.bounds

    def runs(self, y: float, step: float = 2) -> list[tuple[float, float]]:
        out, start, x = [], None, self.xmin - 4
        while x <= self.xmax + 4:
            ins = self.path.contains((x, y))
            if ins and start is None:
                start = x
            elif not ins and start is not None:
                out.append((start, x - step))
                start = None
            x += step
        return out

    def run_at(self, x: float, y: float):
        return next((r for r in self.runs(y) if r[0] - 2 <= x <= r[1] + 2), None)

    def glyph(self, path: SkPath) -> Glyph:
        tt = TTGlyphPen(None)
        path.draw(TransformPen(Cu2QuPen(tt, 1.0, reverse_direction=False), (1, 0, self.slant, 1, 0, 0)))
        return tt.glyph()


def _stem_bottom(g: Upright, cx: float, stem: float, y: float = 150) -> float:
    """Walk down the stem from mid-height to where it stops being a plain
    stem: the top of a foot serif's bracket, or where an exit stroke turns."""
    while y > 6:
        r = g.run_at(cx, y - 4)
        if not r or r[1] - r[0] > stem + 6:
            return y
        y -= 4
    return y


def stem_into_hook(font: TTFont, base: str, slant: float, stem: tuple[float, float],
                   hook_ctrl, hook_w: float, stem_w: float, exit_stroke: bool):
    """The letter with the foot of its hooked stem (stem: upright x range)
    replaced by the hook: the pen runs from the stem straight into the hook.
    Cuts away a foot serif, or (exit_stroke, cursive italics) the stroke that
    leaves the stem to the right. Returns None when there is nothing to cut
    (or only a bar, as in L or E, which stays)."""
    g = Upright(font, base, slant)
    x0, x1 = stem
    cx, sw = (x0 + x1) / 2, x1 - x0
    h = _stem_bottom(g, cx, sw)
    if exit_stroke:
        if h <= 10:
            return None
        # the exit stroke, up to the tip of its upturn
        top = 0.4 * (font["OS/2"].sxHeight or 500)
        cut = op(_rect(x1 - 2, -60, g.xmax + 4, h + 2), _rect(x1 + 6, h, g.xmax + 4, top), PathOp.UNION)
    else:
        foot = g.run_at(cx, 6)
        if not foot:
            return None
        left, right = x0 - foot[0], foot[1] - x1
        if foot[1] - foot[0] < sw + 0.3 * stem_w or max(left, right) > 1.4 * stem_w:
            return None  # no serif, or a bar
        cut = _rect(foot[0] - 2, -2, foot[1] + 2, h + 2)
    # the hook leaves the stem where its foot was cut, at the stem's width there
    # join a little above the foot, where the stem is still plain and straight
    jy = h + 0.3 * stem_w
    j0, j1 = g.run_at(cx, jy) or (x0, x1)
    j0 = max(j0, j1 - 1.05 * stem_w)  # not the join with a bowl (a, d, u)
    (_, y0), (_, c), (_, _), (_, end) = hook_ctrl
    depth = -(6 * c + y0 + end) / 8
    width = hook_ctrl[2][0] - hook_ctrl[0][0]
    hook_ctrl = cup((j0 + j1) / 2, jy + 1, width, depth, end)
    hook_w = j1 - j0
    cut = op(cut, _rect(j0 - 2, -60, j1 + 2, jy), PathOp.UNION)
    out = op(g.path, cut, PathOp.DIFFERENCE)
    # drop scraps the cut leaves behind (slivers of a bracket); real contours
    # and counters (the bowl of a) are far bigger
    parts = list(out.contours)
    big = SkPath()
    for part in parts:
        x_0, y_0, x_1, y_1 = part.bounds
        if (x_1 - x_0) * (y_1 - y_0) > 0.25 * stem_w * stem_w:
            big.addPath(part)
    out = big
    hook_glyph, _, _ = draw_stroke(hook_ctrl, hook_w)
    hook = SkPath()
    hook_glyph.draw(hook.getPen(), font["glyf"])
    out = op(out, hook, PathOp.UNION, clockwise=True)
    return g.glyph(out)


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


def make_stod_glyphs(font: TTFont, cursive: bool = False, serif_face: bool = False) -> list[str]:
    """cursive: the letters end in an exit stroke rather than a foot (Serif
    Italic), so the hook leaves from that stroke instead of from a stem."""
    hmtx = font["hmtx"]
    made = []
    vowels = VOWELS + [upper(v) for v in VOWELS]
    consonants = LOWER_CONS + [upper(c) for c in LOWER_CONS]
    # italics: hooks are designed upright, then slanted with the letter.
    # Measurements are taken in the slanted font and turned upright with `up`.
    slant = math.tan(math.radians(-font["post"].italicAngle))
    up = lambda x, y: x - y * slant  # noqa: E731
    stem_w = (lambda r: r[1] - r[0])(inside_runs(font, "n", 150)[-1])
    cup_w = 0.9 * stem_w + 70
    depth = 150 + 0.17 * stem_w
    end_y = -55

    def add(base, ctrl, w, stem=None):
        upright_ctrl = ctrl
        ctrl = [(x + y * slant, y) for x, y in ctrl]
        glyph, xmin, xmax = draw_stroke(ctrl, w)
        new_w = max(hmtx[base][0], round(xmax + 0.25 * stem_w))
        merged = None
        if stem and serif_face:
            # the hooked stem loses its foot serif (or, in cursive italics, its
            # exit stroke) and runs straight into the hook
            merged = stem_into_hook(font, base, slant, stem, upright_ctrl, w, stem_w,
                                    exit_stroke=cursive and base[0].islower())
        if merged:
            add_glyph(font, base + ".stod", merged, new_w)
        else:
            hook_name = f"_hook.{base}"
            add_glyph(font, hook_name, glyph, 0)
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
            add(base, tail_loop(up(x0 + 0.5 * stem_w, yy), yy, up((cx0 + cx1) / 2, -40), cup_w * 0.85),
                stem_w * 0.8)
            continue
        if base in POINTED:
            x0, x1 = inside_runs(font, base, 30)[-1]
            add(base, cup(up((x0 + x1) / 2, 30), 40, cup_w, depth * 0.9, end_y), min(x1 - x0, stem_w))
            continue
        if base in BOWLS:
            y = 0.5 * stem_w
            x1 = inside_runs(font, base, y)[-1][1]
            w = stem_w * 0.92
            add(base, cup(up(x1 - 0.75 * w, y), 0.4 * stem_w, cup_w * 0.9, depth * 0.95, end_y), w)
            continue
        runs = [r for r in inside_runs(font, base, 150)
                if r[1] - r[0] <= 1.8 * stem_w
                and (cursive and base[0].islower()
                     or is_inside(font, base, (r[0] + r[1]) / 2 - 142 * slant, 8))]
        if runs:
            x0, x1 = runs[-1]
            add(base, cup(up((x0 + x1) / 2, 150), 40, cup_w, depth, end_y), min(x1 - x0, stem_w * 1.1),
                stem=(up(x0, 150), up(x1, 150)))
            continue
        # exit strokes, slanted or rounded feet: hang it from the right of the foot
        y = 0.5 * stem_w
        x1 = inside_runs(font, base, y)[-1][1]
        add(base, cup(up(x1 - 0.5 * stem_w, y), 0.4 * stem_w, cup_w, depth, end_y), stem_w)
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


def rename(font: TTFont, fam: str, weight: str, italic: bool) -> None:
    name = font["name"]
    family = f"Lydskrift {fam}"
    noto = FAMILIES[fam]
    subfamily = (weight if weight != "Regular" else "") + (" Italic" if italic else "")
    subfamily = subfamily.strip() or "Regular"
    ps = f"Lydskrift{fam}-{style_name(weight, italic)}"
    ribbi = weight in ("Regular", "Bold")
    copyright_ = (name.getDebugName(0) or "") + "; Lydskrift additions Copyright 2026 The Dansk Lydskrift Authors"
    for rec in list(name.names):
        if rec.nameID in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 16, 17, 18, 21, 22, 25):
            name.removeNames(nameID=rec.nameID)
    keep = {
        0: copyright_,
        # legacy (RIBBI) naming: non-RIBBI weights get their own family name
        1: family if ribbi else f"{family} {weight}",
        2: ("Bold " if weight == "Bold" else "") + ("Italic" if italic else ("" if weight == "Bold" else "Regular")),
        3: f"{VERSION};LYDS;{ps}",
        4: f"{family} {subfamily}" if subfamily != "Regular" else family,
        5: f"Version {VERSION}; based on {noto} {NOTO_VERSION[1:]}",
        6: ps,
        8: f"Dansk Lydskrift (derived from {noto} by The Noto Project Authors)",
        10: f"Phonemic Danish spelling font with input ligatures. Derived from {noto}.",
        11: "https://github.com/ulfendk/dansk-lydskrift",
        16: family,
        17: subfamily,
    }
    keep[2] = keep[2].strip()
    for nid, value in keep.items():
        name.setName(value, nid, 3, 1, 0x409)
        if nid < 16:
            name.setName(value, nid, 1, 0, 0)
    font["head"].fontRevision = float(VERSION)
    if "CFF " in font:
        raise SystemExit("expected TrueType outlines")


def build(job: tuple[str, str, bool]) -> str:
    fam, weight, italic = job
    font = TTFont(source_path(fam, weight, italic))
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
    made = make_stod_glyphs(font, cursive=italic and fam == "Serif", serif_face=fam == "Serif")
    addOpenTypeFeaturesFromString(font, feature_code(font), tables=["GSUB"])
    rename(font, fam, weight, italic)
    font["post"].formatType = 2.0
    font["maxp"].recalc(font)
    stem = f"Lydskrift{fam}-{style_name(weight, italic)}"
    font.save(OUT / f"{stem}.ttf")
    font.flavor = "woff2"
    font.save(OUT / f"{stem}.woff2")
    return f"{stem}: {len(made)} stød glyphs"


def write_css() -> None:
    rules = ["/* Lydskrift Sans and Lydskrift Serif: all weights, upright and italic.",
             "   Use with font-variant-ligatures: common-ligatures contextual; */"]
    for fam, weight, italic in STYLES:
        stem = f"Lydskrift{fam}-{style_name(weight, italic)}"
        rules.append(
            f'@font-face {{ font-family: "Lydskrift {fam}"; font-weight: {dict(WEIGHTS)[weight]}; '
            f'font-style: {"italic" if italic else "normal"}; font-display: swap; '
            f'src: url({stem}.woff2) format("woff2"), url({stem}.ttf) format("truetype"); }}')
    (OUT / "lydskrift.css").write_text("\n".join(rules) + "\n")


def write_zip() -> None:
    with zipfile.ZipFile(OUT / "Lydskrift-fonts.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for fam, weight, italic in STYLES:
            stem = f"Lydskrift{fam}-{style_name(weight, italic)}"
            z.write(OUT / f"{stem}.ttf", f"Lydskrift/{fam}/{stem}.ttf")
        z.write(SRC / "OFL.txt", "Lydskrift/OFL.txt")


def main() -> None:
    fetch_sources()
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as pool:
        for line in pool.map(build, STYLES):
            print(line)
    (OUT / "OFL.txt").write_bytes((SRC / "OFL.txt").read_bytes())
    write_css()
    write_zip()


if __name__ == "__main__":
    main()
