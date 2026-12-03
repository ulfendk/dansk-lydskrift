# Dansk Lydskrift

**Write Danish the way it is spoken.** A phonemic spelling for Danish that records every vowel, every length and every stød.
It comes with:

- **Lydskrift Sans** and **Lydskrift Serif**, ligature font families based on Noto Sans and Noto Serif: nine weights (Thin–Black), upright and italic, 36 styles in all. You type plain text (`hun'`, `a^`, `d^`) and the font draws the hooked and variant letters (n̨, â, ð).
- **A converter** from standard Danish spelling to lydskrift. It uses the NST pronunciation lexicon, with a compound splitter and spelling rules as fallbacks.
- **A website** in Danish and English (Danish is chosen automatically for browsers that prefer it) presenting the system, with the converter embedded: <https://ulfendk.github.io/dansk-lydskrift/>

```
Hunden løber hjem.    →   Hun'en løøbe^ jæm'.  (rendered: Hun̨en løøbê jæm̨.)
Rødgrød med fløde.    →   Rød^grød^' mæd^ fløød^e.
```

The full system is in [SPEC.md](SPEC.md).

## Using it

```sh
node converter/cli.js "Hunden løber hjem."            # input text for the font
node converter/cli.js --unicode "Hunden løber hjem."  # Unicode approximation
```

Install the fonts from `site/fonts/Lydskrift-fonts.zip` (or the individual `site/fonts/Lydskrift*.ttf`) and type in any app that supports ligatures. On the web, link `fonts/lydskrift.css`, which has `@font-face` rules for the whole family.

## Building

| Command | What it does | Needs |
|---|---|---|
| `make font` | build all 36 styles into `site/fonts/` from Noto Sans and Noto Serif (downloaded), plus `lydskrift.css` and the ZIP | [uv](https://docs.astral.sh/uv/) |
| `make lexicon` | build `site/data/lexicon.tsv` from NST (downloaded) | node |
| `make banner` | render the social-preview image `site/og-image.png` | uv, rsvg-convert |
| `make test` | font shaping tests and converter tests | uv, node |
| `make serve` | assemble `_site/` and serve it on :8000 | python3 |

The built font and lexicon are committed. The GitHub Pages workflow only assembles `site/` and the converter modules, then deploys them.

## Layout

```
font/build.py        Noto Sans/Serif → Lydskrift Sans/Serif, all weights and italics (stød glyphs, GSUB ligatures)
font/test_shaping.py ligature tests (HarfBuzz)
font/render.py       shaped SVG rendering; font/banner.py uses it for the OG image
lexicon/build.mjs    NST lexicon → site/data/lexicon.tsv
converter/           converter (ES modules, browser + node) and tests
site/                the GitHub Pages site
```

## Licenses

- Code: MIT.
- Fonts: SIL Open Font License 1.1, derived from Noto Sans and Noto Serif by the Noto Project Authors.
- Lexicon: derived from the [NST Danish pronunciation lexicon](https://www.nb.no/sprakbanken/ressurskatalog/oai-nb-no-sbr-26/) (Språkbanken, National Library of Norway), CC0.
