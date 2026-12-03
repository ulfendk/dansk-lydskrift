import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import {
  convert, convertWord, escapeLiteral, parseLexicon, rulesToLydskrift, sampaToLydskrift, splitCompound, toUnicode,
} from "../lydskrift.js";

const here = dirname(fileURLToPath(import.meta.url));
const lexicon = parseLexicon(readFileSync(join(here, "..", "..", "site", "data", "lexicon.tsv"), "utf8"));

test("SAMPA: length, stød and vowel letters", () => {
  assert.equal(sampaToLydskrift('"hun?'), "hun'"); // stød on the consonant after a short vowel
  assert.equal(sampaToLydskrift('"hu:?s'), "hu's"); // long vowel with stød is written once, hooked
  assert.equal(sampaToLydskrift('"fl2:D$@'), "fløød^e"); // long vowel doubled, soft d, schwa e
  assert.equal(sampaToLydskrift('"lAN?'), "la^n^'"); // back a, ng
  assert.equal(sampaToLydskrift('"s9n'), "sø^n"); // open ø
  assert.equal(sampaToLydskrift('"s\'E:?f'), "sjæ'f"); // palatal s
});

test("SAMPA: stops are b d g in onsets and p t k in codas", () => {
  assert.equal(sampaToLydskrift('"sbi:$s@'), "sbiise");
  assert.equal(sampaToLydskrift('"kad'), "kat");
  assert.equal(sampaToLydskrift('"tAg'), "ta^k");
  assert.equal(sampaToLydskrift('"g6d'), "gåt");
  assert.equal(sampaToLydskrift('"gR2D?'), "grød^'");
});

test("SAMPA: the two meanings of 6", () => {
  assert.equal(sampaToLydskrift('"mo6'), "moo"); // r after a vowel: the vowel you hear, long
  assert.equal(sampaToLydskrift('"he6?'), "hæ'"); // ... with stød: hooked
  assert.equal(sampaToLydskrift('"l2:$b6'), "løøbe^"); // unstressed final -er: ê, not schwa
  assert.equal(sampaToLydskrift('"6w'), "åv"); // stressed short open o
  assert.equal(sampaToLydskrift('fQ$"tEl?$6$6n'), "fåtæl'e^e^n"); // no merging across syllables
});

test("løber and løbe are told apart by the vocalised r", () => {
  assert.equal(convertWord("løber", lexicon).text, "løøbe^");
  assert.equal(convertWord("løbe", lexicon).text, "løøbe");
  assert.equal(rulesToLydskrift("snopper"), "snope^");
});

test("concept document examples", () => {
  const cases = {
    hund: "hun'", hus: "hu's", mand: "man'", bil: "bi'l", hvad: "vad^", mad: "mad^",
    lang: "la^n^'", spise: "sbiise", mor: "moo", tak: "ta^k", kat: "kat", godt: "gåt",
    søn: "sø^n", fløde: "fløød^e", hjem: "jæm'",
  };
  for (const [word, want] of Object.entries(cases)) assert.equal(convertWord(word, lexicon).text, want, word);
});

test("running text keeps case and punctuation", () => {
  assert.equal(convert("Hunden løber hjem.", lexicon).text, "Hun'en løøbe^ jæm'.");
  assert.equal(convert("HUND!", lexicon).text, "HUN'!");
  assert.equal(convert("Rødgrød med fløde", lexicon).text, "Rød^grød^' mæd^ fløød^e");
});

test("literal apostrophes and carets are escaped", () => {
  assert.equal(escapeLiteral("it's ^"), "it''s ^^");
  assert.equal(convert("Peter's", lexicon).text, "Pe'de^''s");
});

test("unknown compounds are split into known words", () => {
  assert.equal(lexicon.has("hundehusmand"), false);
  assert.equal(splitCompound("hundehusmand", lexicon), lexicon.get("hundehus") + lexicon.get("mand"));
  assert.equal(convertWord("hundehusmand", lexicon).source, "compound");
  const linked = splitCompound("kærlighedsbrevkasse", lexicon);
  assert.ok(linked && linked.includes("s"), linked);
});

test("rule fallback for words nobody has heard of", () => {
  assert.equal(rulesToLydskrift("hvorbl"), "vobl");
  assert.equal(rulesToLydskrift("spindlig"), "sbinli"); // silent d, -lig
  assert.equal(convertWord("Xyzzqæk", lexicon).source, "rules");
});

test("Unicode approximation", () => {
  assert.equal(toUnicode("Rød^grød^' mæd^"), "Røðgrøð̨ mæð");
  assert.equal(toUnicode("hu's la^n^'"), "hųs lâŋ̨");
  assert.equal(toUnicode("løøbe^"), "løøbê");
  assert.equal(toUnicode("Pe'de''s ^^"), "Pęde's ^");
});
