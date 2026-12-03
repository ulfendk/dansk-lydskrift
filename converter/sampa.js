// Convert an NST Danish SAMPA transcription to Lydskrift input text (ASCII + æøå).
//
// NST inventory:  vowels  i e E a A O Q o u y 2 9 @ 6 ;  length ":" ; stød "?" ;
// palatal "'" (s' = sj) ; stress " % ¤ ; syllable "$" ; word "_" ;
// consonants b d g (unaspirated) p t k (aspirated) f s h v j l m n R r D N w.
//
// "6" is two sounds in NST: a short open o (godt "g6d, og "6w) in a stressed
// syllable, and the vocalised r [ɐ] everywhere else (her "he6?, løber "l2:$b6).
// After a vowel it colours that vowel (mor -> moo); on its own it is written
// e^ (ê), distinct from the schwa e (løber -> løøbe^, løbe -> løøbe).

const VOWEL = {
  i: "i", e: "e", E: "æ", a: "a", A: "a^", O: "å", Q: "å", o: "o",
  u: "u", y: "y", 2: "ø", 9: "ø^", "@": "e",
};
// A vowel followed by vocalised r is written as the long vowel you hear.
const R_COLOURED = {
  i: "i", e: "æ", E: "æ", a: "a^", A: "a^", O: "å", Q: "å", o: "o",
  u: "u", y: "y", 2: "ø", 9: "ø^", 6: "å",
};
const CONS = {
  p: "p", t: "t", k: "k", b: "b", d: "d", g: "g", f: "f", s: "s", h: "h",
  v: "v", j: "j", l: "l", m: "m", n: "n", R: "r", r: "r", D: "d^", N: "n^", w: "v",
};
const VOWEL_SYMS = new Set([..."ieEaAOQouy29@6"]);
const DEVOICE = { b: "p", d: "t", g: "k" };

/** Parse a transcription into segments with syllable/stress info. */
export function parseSampa(tr) {
  const segs = [];
  let syl = 0;
  let stressed = false;
  let pendingStress = false;
  for (const ch of tr) {
    if (ch === '"' || ch === "%" || ch === "¤") { pendingStress = true; continue; }
    if (ch === "$" || ch === "_") { syl++; stressed = false; continue; }
    if (ch === ":") { if (segs.length) segs.at(-1).long = true; continue; }
    if (ch === "?") { if (segs.length) segs.at(-1).stod = true; continue; }
    if (ch === "'") { if (segs.length) segs.at(-1).palatal = true; continue; }
    if (pendingStress) { stressed = true; pendingStress = false; }
    if (!VOWEL_SYMS.has(ch) && !(ch in CONS)) throw new Error(`unknown SAMPA symbol ${ch} in ${tr}`);
    segs.push({ ph: ch, vowel: VOWEL_SYMS.has(ch), long: false, stod: false, palatal: false, syl, stressed });
  }
  // stress mark comes before the onset, so mark whole syllables
  const stressedSyl = new Set(segs.filter((s) => s.stressed).map((s) => s.syl));
  for (const s of segs) s.stressed = stressedSyl.has(s.syl);
  return segs;
}

/** NST SAMPA -> lydskrift input text. */
export function sampaToLydskrift(tr) {
  const segs = parseSampa(tr);
  // 1. fold vocalised r (6 after a vowel) into the vowel before it
  const merged = [];
  for (const s of segs) {
    const prev = merged.at(-1);
    if (s.ph === "6" && prev && prev.vowel && prev.syl === s.syl && prev.ph !== "@" && !prev.rColoured) {
      prev.rColoured = true;
      prev.long = true;
      prev.stod = prev.stod || s.stod;
      continue;
    }
    merged.push({ ...s });
  }
  // 2. spell
  let out = "";
  merged.forEach((s, i) => {
    let letter;
    if (s.vowel) {
      if (s.rColoured) letter = R_COLOURED[s.ph];
      // stressed 6 is a short open o; unstressed it is the vocalised r of -er
      // (løber), which is more open than schwa (løbe) and gets its own letter
      else if (s.ph === "6") letter = s.stressed ? "å" : "e^";
      else letter = VOWEL[s.ph];
      if (s.stod) out += letter + "'"; // a hooked vowel is understood as long
      else out += s.long ? letter + letter : letter;
      return;
    }
    letter = CONS[s.ph];
    // unaspirated stops are written b d g in a syllable onset (spise -> sbiise,
    // grød -> grøð); in the coda they are written p t k (kat -> kat, godt -> gåt)
    if (s.ph in DEVOICE) {
      const onset = merged.slice(i + 1).some((n) => n.syl === s.syl && n.vowel);
      if (!onset) letter = DEVOICE[s.ph];
    }
    out += letter;
    if (s.palatal) out += "j";
    if (s.stod) out += "'";
  });
  return out;
}
