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
BG, INK, ACCENT, MUTED = "#14213d", "#fdf6e3", "#f2917f", "#9fb3d1"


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
    line(bold, "Hun'en løøbe^ jæm'.", 80, 360, 112, INK)
    line(reg, "Skriv dansk, som det udtales: hver vokal, hver længde, hvert stød.", 80, 470, 33, INK)
    line(reg, "Write Danish the way it is spoken. A font and a converter.", 80, 520, 33, MUTED)
    # stød hook motif, bottom right
    parts.append(
        f'<rect x="0" y="{H - 14}" width="{W}" height="14" fill="{ACCENT}"/>'
    )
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
