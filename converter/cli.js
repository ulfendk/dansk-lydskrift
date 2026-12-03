#!/usr/bin/env node
// Convert Danish text to lydskrift.
//
//   node converter/cli.js "Hunden løber hjem."
//   echo "Rødgrød med fløde" | node converter/cli.js --unicode
//
// --unicode prints a Unicode approximation instead of the font's input text.

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { convert, parseLexicon, toUnicode } from "./lydskrift.js";

const here = dirname(fileURLToPath(import.meta.url));
const lexicon = parseLexicon(readFileSync(join(here, "..", "site", "data", "lexicon.tsv"), "utf8"));

const args = process.argv.slice(2);
const unicode = args.includes("--unicode");
const words = args.filter((a) => a !== "--unicode");
const input = words.length ? words.join(" ") : readFileSync(0, "utf8");

const { text } = convert(input, lexicon);
process.stdout.write((unicode ? toUnicode(text) : text) + (text.endsWith("\n") ? "" : "\n"));
