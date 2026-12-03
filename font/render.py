"""Render text in Lydskrift Sans to SVG (shaped with HarfBuzz), for proofs and the social banner.

    uv run --with fonttools,uharfbuzz python font/render.py out.svg "Hun'en løøbe^ jæm'" ["line 2" …]
"""

from __future__ import annotations

import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

FONTS = Path(__file__).resolve().parent.parent / "site" / "fonts"


class Shaper:
    def __init__(self, style: str = "Regular", family: str = "Sans") -> None:
        path = FONTS / f"Lydskrift{family}-{style}.ttf"
        self.tt = TTFont(path)
        self.gs = self.tt.getGlyphSet()
        self.hb = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
        self.upem = self.tt["head"].unitsPerEm

    def path(self, text: str, x: float, y: float, size: float) -> tuple[str, float]:
        """SVG path data for one line; baseline at y. Returns (d, advance)."""
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {})
        s = size / self.upem
        out, pen_x = [], 0
        order = self.tt.getGlyphOrder()
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            name = order[info.codepoint]
            pen = SVGPathPen(self.gs)
            self.gs[name].draw(pen)
            d = pen.getCommands()
            if d:
                gx = x + (pen_x + pos.x_offset) * s
                gy = y - pos.y_offset * s
                out.append(f'<path transform="translate({gx:.1f} {gy:.1f}) scale({s:.4f} {-s:.4f})" d="{d}"/>')
            pen_x += pos.x_advance
        return "\n".join(out), pen_x * s


def proof(out: str, lines: list[str], size: int = 72) -> None:
    sh = Shaper()
    pad, lh = 30, size * 1.6
    paths, width = [], 0
    for i, line in enumerate(lines):
        p, w = sh.path(line, pad, pad + size + i * lh, size)
        paths.append(p)
        width = max(width, w)
    W, H = width + 2 * pad, pad * 2 + lh * len(lines)
    Path(out).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}">'
        f'<rect width="100%" height="100%" fill="white"/><g fill="black">{"".join(paths)}</g></svg>'
    )


if __name__ == "__main__":
    proof(sys.argv[1], sys.argv[2:])
