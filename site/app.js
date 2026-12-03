import { convert, parseLexicon, toUnicode } from "./js/lydskrift.js";

const $ = (id) => document.getElementById(id);
const input = $("input");
const output = $("output");
const typed = $("typed");
const status = $("status");
const showTyped = $("show-typed");
const showSource = $("show-source");

const T = {
  da: {
    loading: "indlæser ordbogen…",
    failed: "kunne ikke indlæse ordbogen",
    copied: "Kopieret",
    counts: (w, c, r) => `${w} ord · ${c} sammensatte · ${r} gættet`,
    unicodeTitle: "Almindelig Unicode med kombinerende kroge, til steder uden skrifttypen",
  },
  en: {
    loading: "loading the dictionary…",
    failed: "could not load the dictionary",
    copied: "Copied",
    counts: (w, c, r) => `${w} words · ${c} compound · ${r} guessed`,
    unicodeTitle: "Plain Unicode with combining hooks, for places without the font",
  },
};
const lang = () => (document.documentElement.lang === "da" ? "da" : "en");
const t = (key) => T[lang()][key];

function setLang(l) {
  document.documentElement.lang = l;
  try { localStorage.setItem("lydskrift-lang", l); } catch {}
  $("copy-unicode").title = t("unicodeTitle");
  render();
}
for (const b of document.querySelectorAll(".lang-switch button")) {
  b.addEventListener("click", () => setLang(b.dataset.lang));
}
$("copy-unicode").title = t("unicodeTitle");

let lexicon = null;
let loadState = "loading";
let last = { text: "" };

function render() {
  if (!lexicon) {
    status.textContent = t(loadState);
    return;
  }
  last = convert(input.value, lexicon);
  const frag = document.createDocumentFragment();
  const counts = { lexicon: 0, compound: 0, rules: 0 };
  for (const tok of last.tokens) {
    if (tok.source) {
      const span = document.createElement("span");
      span.className = `src-${tok.source}`;
      span.textContent = tok.output;
      span.title = tok.input;
      frag.append(span);
      counts[tok.source]++;
    } else {
      frag.append(tok.output);
    }
  }
  output.replaceChildren(frag);
  typed.textContent = last.text;
  const words = counts.lexicon + counts.compound + counts.rules;
  status.textContent = words ? T[lang()].counts(words, counts.compound, counts.rules) : "";
}

async function copy(text, button) {
  await navigator.clipboard.writeText(text);
  button.classList.add("copied");
  button.dataset.copied = t("copied");
  setTimeout(() => button.classList.remove("copied"), 1200);
}

showTyped.addEventListener("change", () => (typed.hidden = !showTyped.checked));
showSource.addEventListener("change", () => output.classList.toggle("show-source", showSource.checked));
output.classList.toggle("show-source", showSource.checked);
$("copy-typed").addEventListener("click", (e) => copy(last.text, e.currentTarget));
$("copy-unicode").addEventListener("click", (e) => copy(toUnicode(last.text), e.currentTarget));

let pending = 0;
input.addEventListener("input", () => {
  cancelAnimationFrame(pending);
  pending = requestAnimationFrame(render);
});

render();
try {
  const res = await fetch("data/lexicon.tsv");
  if (!res.ok) throw new Error(res.statusText);
  lexicon = parseLexicon(await res.text());
  render();
} catch (err) {
  loadState = "failed";
  render();
  console.error(err);
}
