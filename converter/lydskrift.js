// Dansk Lydskrift converter: standard Danish spelling -> lydskrift input text.
// The output is plain text (ASCII + æøå, with ' for stød and ^ for variant
// letters) that the Lydskrift Sans font renders with ligatures. See SPEC.md.
//
// Works in the browser and in Node (ES module, no dependencies).

import { rulesToLydskrift } from "./rules.js";

export { sampaToLydskrift } from "./sampa.js";
export { rulesToLydskrift };

/** Parse the lexicon TSV (word<TAB>lydskrift, # comments) into a Map. */
export function parseLexicon(tsv) {
  const map = new Map();
  for (const line of tsv.split("\n")) {
    if (!line || line.startsWith("#")) continue;
    const tab = line.indexOf("\t");
    if (tab > 0) map.set(line.slice(0, tab), line.slice(tab + 1));
  }
  return map;
}

const LETTER = "A-Za-zÀ-ÖØ-öø-ÿ";
const TOKEN = new RegExp(`([${LETTER}]+)|([^${LETTER}]+)`, "g");
const MIN_PART = 3;
const LINKERS = { s: "s", e: "e" };

/**
 * Split an unknown word into known lexicon words (longest first part wins).
 * Returns the lydskrift spelling or null.
 */
export function splitCompound(word, lexicon, memo = new Map()) {
  if (memo.has(word)) return memo.get(word);
  let result = null;
  for (let i = word.length - MIN_PART; i >= MIN_PART && !result; i--) {
    const head = lexicon.get(word.slice(0, i));
    if (!head) continue;
    const rest = word.slice(i);
    const tail = lexicon.get(rest) ?? splitCompound(rest, lexicon, memo);
    if (tail) { result = head + tail; break; }
    const link = LINKERS[rest[0]];
    if (link && rest.length > MIN_PART) {
      const r2 = rest.slice(1);
      const tail2 = lexicon.get(r2) ?? splitCompound(r2, lexicon, memo);
      if (tail2) result = head + link + tail2;
    }
  }
  memo.set(word, result);
  return result;
}

const ONE_LETTER_WORDS = new Set(["i", "å", "ø"]);

/** Convert one word, reporting where the pronunciation came from. */
export function convertWord(word, lexicon) {
  const lower = word.toLowerCase();
  // a lone letter (an initial, the s in "Peter's") is left as it is
  if (lower.length === 1 && !ONE_LETTER_WORDS.has(lower)) return { text: word, source: null };
  let out = lexicon.get(lower);
  let source = "lexicon";
  if (out === undefined) {
    out = splitCompound(lower, lexicon);
    source = "compound";
  }
  if (!out) {
    out = rulesToLydskrift(lower);
    source = "rules";
  }
  return { text: matchCase(word, out), source };
}

function matchCase(src, out) {
  if (src.length > 1 && src === src.toUpperCase()) return out.toUpperCase();
  if (src[0] !== src[0].toLowerCase()) return out[0].toUpperCase() + out.slice(1);
  return out;
}

/** Escape characters that the font would otherwise read as modifiers. */
export function escapeLiteral(text) {
  return text.replace(/(['’^])/g, "$1$1");
}

/**
 * Convert running text. Returns { text, tokens } where tokens is a list of
 * { input, output, source } with source "lexicon" | "compound" | "rules" | null
 * (null for spaces and punctuation).
 */
export function convert(text, lexicon) {
  const tokens = [];
  for (const m of text.matchAll(TOKEN)) {
    if (m[1]) {
      const { text: output, source } = convertWord(m[1], lexicon);
      tokens.push({ input: m[1], output, source });
    } else {
      tokens.push({ input: m[2], output: escapeLiteral(m[2]), source: null });
    }
  }
  return { text: tokens.map((t) => t.output).join(""), tokens };
}

// Lydskrift input text -> Unicode approximation (for places where the font
// is not available). Hooks use the combining ogonek, U+0328.
const VARIANT_UNI = {
  "a^": "â", "A^": "Â", "e^": "ê", "E^": "Ê", "ø^": "ö", "Ø^": "Ö", "d^": "ð", "D^": "Ð", "n^": "ŋ", "N^": "Ŋ",
};
export function toUnicode(lyd) {
  return lyd
    .replace(/\^\^|''|’’|[aAeEøØdDnN]\^/g, (m) => (m === "^^" ? "^" : m === "''" ? "\u0000Q" : m === "’’" ? "\u0000R" : VARIANT_UNI[m]))
    .replace(/(\p{L})['’]/gu, "$1̨")
    .replace(/\u0000Q/g, "'")
    .replace(/\u0000R/g, "’")
    .normalize("NFC");
}
