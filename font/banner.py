"""Render the social-preview banner (1200x630) shown when the site link is pasted in a chat.

    uv run --with fonttools,uharfbuzz python font/banner.py   # needs rsvg-convert
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render import Shaper  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
W, H = 1200, 630
BG, INK, ACCENT, MUTED = "#9b0c23", "#ffffff", "#ffc7cf", "#ffc7cf"
RED = "#c8102e"


def main() -> None:
    bold, reg = Shaper("Bold"), Shaper("Regular")
    parts = []

    def line(sh, text, x, y, size, fill):
        d, w = sh.path(text, x, y, size)
        parts.append(f'<g fill="{fill}">{d}</g>')
        return w

    # small wordmark
    line(reg, "DANSK LYDSKRIFT", 80, 110, 30, ACCENT)
    # the hero: standard spelling, then the same sentence as it sounds
    line(reg, "Hunden løber hjem.", 80, 230, 54, MUTED)
    line(bold, "Hun'en løøbe jæm'.", 80, 360, 112, INK)
    line(reg, "Skriv dansk, som det udtales: hver vokal, hver længde, hvert stød.", 80, 470, 33, INK)
    line(reg, "Write Danish the way it is spoken. A font and a converter.", 80, 520, 33, MUTED)
    # Dannebrog (37:28, cross 12+4+21 by 12+4+12), top right, captioned in lydskrift
    fx, fy, fs = 965, 56, 4.4
    parts.append(
        f'<g transform="translate({fx} {fy}) rotate(-3) scale({fs})">'
        f'<rect width="37" height="28" fill="{RED}"/><rect x="12" width="4" height="28" fill="#fff"/>'
        f'<rect y="12" width="37" height="4" fill="#fff"/></g>'
    )
    line(bold, "Danebro'", 975, 205, 40, INK)
    # white and red bands at the bottom
    parts.append(f'<rect x="0" y="{H - 24}" width="{W}" height="12" fill="#fff"/>')
    parts.append(f'<rect x="0" y="{H - 12}" width="{W}" height="12" fill="{RED}"/>')
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
        f'<rect width="100%" height="100%" fill="{BG}"/>{"".join(parts)}</svg>'
    )
    svg_path = ROOT / "site" / "og-image.svg"
    svg_path.write_text(svg)
    subprocess.run(["rsvg-convert", str(svg_path), "-o", str(ROOT / "site" / "og-image.png")], check=True)
    svg_path.unlink()
    print("site/og-image.png")


if __name__ == "__main__":
    main()
