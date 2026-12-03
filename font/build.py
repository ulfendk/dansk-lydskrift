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
import sys
import urllib.request
import zipfile
from pathlib import Path

from fontTools import subset
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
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
NO_TAIL = {"v", "V", "w", "W", "x", "X", "z", "Z", "s", "S", "c", "C", "L", "Eng"}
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


def baseline_stems(font: TTFont, name: str) -> list[float]:
    """x positions of on-curve points lying on the baseline (stem feet)."""
    gs = font.getGlyphSet()
    pen = DecomposingRecordingPen(gs)
    gs[name].draw(pen)
    xs = set()
    for _op, args in pen.value:
        if args:
            x, y = args[-1]
            if y == 0:
                xs.add(x)
    return sorted(xs)


def bounds(font: TTFont, name: str):
    g = font["glyf"][name]
    g.recalcBounds(font["glyf"])
    return g.xMin, g.yMin, g.xMax, g.yMax


def draw_tail(x0: float, x1: float, bold: bool) -> Glyph:
    """A stroke continuing a stem below the baseline and curling right,
    as if the pen carried on past the foot of the letter."""
    w = x1 - x0
    d = 215 if not bold else 225  # depth below baseline
    t = round(w * 0.78)  # thickness of the horizontal end
    ext = round(w * 1.15)  # how far the tail reaches right of the stem
    pen = TTGlyphPen(None)
    # clockwise outline (TrueType outer contour)
    pen.moveTo((x0, 30))
    pen.lineTo((x1, 30))
    pen.lineTo((x1, -d + t + round(w * 0.5)))
    pen.qCurveTo((x1, -d + t), (x1 + round(w * 0.45), -d + t))
    pen.lineTo((x1 + ext, -d + t))
    pen.lineTo((x1 + ext, -d))
    pen.lineTo((x0 + round(w * 1.1), -d))
    pen.qCurveTo((x0, -d), (x0, -d + round(w * 1.2)))
    pen.closePath()
    return pen.glyph()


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


def make_stod_glyphs(font: TTFont, bold: bool) -> list[str]:
    hmtx = font["hmtx"]
    made = []
    vowels = VOWELS + [upper(v) for v in VOWELS]
    consonants = LOWER_CONS + [upper(c) for c in LOWER_CONS]
    _, _, ogx_max, _ = bounds(font, "ogonek")
    for base in vowels + consonants:
        name = base + ".stod"
        width = hmtx[base][0]
        if base in PRECOMPOSED:
            src = PRECOMPOSED[base]
            add_glyph(font, name, composite([(src, 0, 0)]), hmtx[src][0], hmtx[src][1])
            made.append(name)
            continue
        xs = baseline_stems(font, base)
        # stem feet: consecutive baseline points about one stem-width apart
        feet = [(a, b) for a, b in zip(xs, xs[1:]) if 50 <= b - a <= 170]
        is_vowel = base in vowels
        if not is_vowel and feet and base not in NO_TAIL:
            # a stem standing on the baseline: tail drawn from its (rightmost) foot.
            x0, x1 = feet[-1]
            tail_name = f"_tail.{base}"
            tail = draw_tail(x0, x1, bold)
            add_glyph(font, tail_name, tail, 0, x0)
            reach = x1 + round((x1 - x0) * 1.15)
            new_w = max(width, reach + 20)
            add_glyph(font, name, composite([(base, 0, 0), (tail_name, 0, 0)]), new_w, hmtx[base][1])
        else:
            # round or pointed foot, or a vowel: ogonek at the right foot.
            xmin, ymin, xmax, ymax = bounds(font, base)
            if base in ("j", "J", "g", "p", "q", "y", "Y"):
                # descender letters: hang the hook off the x-height body's right edge.
                xmax = xmax - (40 if base in ("j", "J") else 0)
            if base in ("v", "w", "V", "W"):
                xmax = xmin + (xmax - xmin) * 0.6
            dx = round(xmax + 25 - ogx_max)
            add_glyph(font, name, composite([(base, 0, 0), ("ogonek", dx, 0)]),
                      max(width, dx + ogx_max + 15), hmtx[base][1])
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
