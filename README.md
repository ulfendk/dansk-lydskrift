# Dansk Lydskrift

**Write Danish the way it is spoken.** A phonemic spelling for Danish that records every vowel, every length and every stød.
It comes with:

- **Lydskrift Sans**, a ligature font based on Noto Sans. You type plain text (`hun'`, `a^`, `d^`) and it draws the hooked and variant letters (ņ, â, ð).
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

Install `site/fonts/LydskriftSans-*.ttf` and type in any app that supports ligatures.

## Building

| Command | What it does | Needs |
|---|---|---|
| `make font` | build `site/fonts/` from Noto Sans (downloaded) | [uv](https://docs.astral.sh/uv/) |
| `make lexicon` | build `site/data/lexicon.tsv` from NST (downloaded) | node |
| `make banner` | render the social-preview image `site/og-image.png` | uv, rsvg-convert |
| `make test` | font shaping tests and converter tests | uv, node |
| `make serve` | assemble `_site/` and serve it on :8000 | python3 |

The built font and lexicon are committed. The GitHub Pages workflow only assembles `site/` and the converter modules, then deploys them.

## Layout

```
font/build.py        Noto Sans → Lydskrift Sans (stød glyphs, GSUB ligatures)
font/test_shaping.py ligature tests (HarfBuzz)
font/render.py       shaped SVG rendering; font/banner.py uses it for the OG image
lexicon/build.mjs    NST lexicon → site/data/lexicon.tsv
converter/           converter (ES modules, browser + node) and tests
site/                the GitHub Pages site
```

## Licenses

- Code: MIT.
- Fonts: SIL Open Font License 1.1, derived from Noto Sans by the Noto Project Authors.
- Lexicon: derived from the [NST Danish pronunciation lexicon](https://www.nb.no/sprakbanken/ressurskatalog/oai-nb-no-sbr-26/) (Språkbanken, National Library of Norway), CC0.
