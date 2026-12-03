// Spelling-rule fallback for words that are not in the lexicon and cannot be
// split into known parts. It guesses vowel quality and silent letters from the
// standard spelling; it never guesses stød, and it is often wrong on length.

const RULES = [
  // foreign letters
  [/c(?=[eiyæø])/g, "s"], [/c/g, "k"], [/q/g, "k"], [/x/g, "ks"], [/z/g, "s"], [/w/g, "v"],
  [/é/g, "e"], [/[èë]/g, "æ"], [/ü/g, "y"], [/ö/g, "ø^"], [/ä/g, "æ"],
  // silent letters at the start
  [/^h(?=[vj])/, ""],
  [/^g(?=j)/, ""],
  // common endings
  [/lig(e?)$/, "li$1"], [/ig(e?)$/, "i$1"], [/hed$/, "hed^"], [/tion$/, "sjon"],
  // ng, nk
  [/ng/g, "n^"], [/nk/g, "n^k"],
  // silent d after l, n, r
  [/([lnr])d(?=$|[^aeiouyæøå])/g, "$1"], [/([ln])d(?=e)/g, "$1"],
  // soft g after vowels becomes a glide
  [/([eiyæø])g(?=$|e)/g, "$1j"], [/([aouå])g(?=$|e)/g, "$1v"],
  // ej, øj, ev, av, og
  [/ej/g, "a^j"], [/øj/g, "ø^j"], [/eg/g, "a^j"], [/av(?=$|[^aeiouyæøå])/g, "a^v"],
  // soft d after a vowel
  [/([aeiouyæøå])d(?=$|[^d])/g, "$1d^"], [/dd/g, "d^"],
  // r after a vowel is vocalised: -er at the end becomes ê, otherwise it colours the vowel
  [/er$/, "e^"], [/([aeiouyæøå])r(?=$|[^aeiouyæøå])/g, "$1"],
  // short i before two consonants sounds like e (fisk -> fesk)
  [/i(?=(nd|sk|st|kk|ll|mm|tt))/g, "e"],
  // unaspirated stops after s
  [/^sp/, "sb"], [/^st/, "sd"], [/^sk/, "sg"],
  // double consonants are written once
  [/([bcdfghjklmnpqrstvxz])\1/g, "$1"],
];

/** Lower-case standard spelling -> lydskrift input text (best guess). */
export function rulesToLydskrift(word) {
  let w = word.toLowerCase();
  for (const [re, rep] of RULES) w = w.replace(re, rep);
  return w;
}
