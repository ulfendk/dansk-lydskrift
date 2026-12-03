"""Check that the Lydskrift input ligatures shape as intended.

    uv run --with uharfbuzz python font/test_shaping.py
"""

from pathlib import Path

import uharfbuzz as hb

FONTS = Path(__file__).resolve().parent.parent / "site" / "fonts"

CASES = {
    "hun'": ["h", "u", "n.stod"],
    "hu's": ["h", "u.stod", "s"],
    "jem'": ["j", "e", "m.stod"],
    "a^": ["acircumflex"],
    "a^'": ["acircumflex.stod"],
    "A^'": ["Acircumflex.stod"],
    "ø^": ["odieresis"],
    "e^": ["ecircumflex"],
    "løøbe^": ["l", "oslash", "oslash", "b", "ecircumflex"],
    "Ø^": ["Odieresis"],
    "d^": ["eth"],
    "d^'": ["eth.stod"],
    "n^": ["eng"],
    "n^'": ["eng.stod"],
    "hu’s": ["h", "u.stod", "s"],  # smart quote from autocorrect
    "n''": ["n", "quotesingle"],  # escaped literal apostrophe
    "''": ["quotesingle"],
    "^^": ["asciicircum"],
    "ņ": ["n.stod"],  # precomposed letters with a hook
    "æ'": ["ae.stod"],
    "å'": ["aring.stod"],
    "plain text": ["p", "l", "a", "i", "n", "space", "t", "e", "x", "t"],
}


def shape(font: hb.Font, text: str) -> list[str]:
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {})
    return [font.glyph_to_string(i.codepoint) for i in buf.glyph_infos]


def main() -> int:
    failures = 0
    for path in sorted(FONTS.glob("*.ttf")):
        font = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
        for text, want in CASES.items():
            got = shape(font, text)
            if got != want:
                failures += 1
                print(f"FAIL {path.name}: {text!r} -> {got}, want {want}")
    print("ok" if not failures else f"{failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
