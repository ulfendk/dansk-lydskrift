// Build site/data/lexicon.tsv (word<TAB>lydskrift) from the NST Danish
// pronunciation lexicon (Språkbanken, National Library of Norway; CC0).
//
//   node lexicon/build.mjs
//
// The NST archive is downloaded once into lexicon/cache/ (gitignored).

import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { sampaToLydskrift } from "../converter/sampa.js";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const CACHE = join(ROOT, "lexicon", "cache");
const URL = "https://www.nb.no/sbfil/leksikalske_databaser/leksikon/da_leksikon.tar.gz";
const PRON = join(CACHE, "dan030224NST.pron", "dan030224NST.pron");
const OUT = join(ROOT, "site", "data", "lexicon.tsv");

// NST fields (0-based, ";"-separated)
const F_WORD = 0, F_TRANS = 11, F_RANK = 28, F_SOURCE = 29;
// Sources kept: ref.dic is the core dictionary, spd_da and lstn_da are personal
// names. Company names, street names and phone-book entries are left out to keep
// the download small; compounds are handled by the converter's compound splitter.
const SOURCE_PRIORITY = ["ref.dic", "spd_da", "lstn_da"];

async function fetchLexicon() {
  if (existsSync(PRON)) return;
  mkdirSync(CACHE, { recursive: true });
  console.error("downloading NST lexicon …");
  const res = await fetch(URL);
  if (!res.ok) throw new Error(`download failed: ${res.status}`);
  const tgz = join(CACHE, "da_leksikon.tar.gz");
  writeFileSync(tgz, Buffer.from(await res.arrayBuffer()));
  execFileSync("tar", ["-xzf", tgz, "-C", CACHE]);
}

function build() {
  const text = new TextDecoder("latin1").decode(readFileSync(PRON));
  const best = new Map(); // key -> {prio, rank, lyd}
  let skipped = 0;
  for (const line of text.split(/\r?\n/)) {
    if (!line) continue;
    const f = line.split(";");
    const word = f[F_WORD];
    const trans = f[F_TRANS];
    if (!word || !trans || /[_\s\d]/.test(word) || word.includes("_") || trans.includes("_")) continue;
    if (!/^[a-zæøåéüöäè]+$/i.test(word)) continue;
    if (!SOURCE_PRIORITY.includes(f[F_SOURCE])) continue;
    let lyd;
    try {
      lyd = sampaToLydskrift(trans);
    } catch {
      skipped++;
      continue;
    }
    const key = word.toLowerCase();
    const prio = SOURCE_PRIORITY.indexOf(f[F_SOURCE]);
    const lower = word === key ? 0 : 1; // prefer common-noun spelling to a capitalised name
    const rank = Number(f[F_RANK]) || 1e9;
    const score = [lower, prio, rank];
    const cur = best.get(key);
    if (!cur || compare(score, cur.score) < 0) best.set(key, { score, lyd });
  }
  const keys = [...best.keys()].sort();
  const body = keys.map((k) => `${k}\t${best.get(k).lyd}`).join("\n") + "\n";
  mkdirSync(dirname(OUT), { recursive: true });
  writeFileSync(
    OUT,
    "# Dansk Lydskrift lexicon: standard spelling <TAB> lydskrift input text.\n" +
      "# Derived from the NST Danish pronunciation lexicon (Språkbanken, National Library of Norway, CC0).\n" +
      body,
  );
  console.error(`${keys.length} words written to ${OUT} (${skipped} unparsable transcriptions skipped)`);
}

function compare(a, b) {
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] - b[i];
  return 0;
}

await fetchLexicon();
build();
