import { convert, parseLexicon, toUnicode } from "./js/lydskrift.js";

const $ = (id) => document.getElementById(id);
const input = $("input");
const output = $("output");
const typed = $("typed");
const status = $("status");
const showTyped = $("show-typed");
const showSource = $("show-source");

let lexicon = null;
let last = { text: "" };

function render() {
  if (!lexicon) return;
  last = convert(input.value, lexicon);
  const frag = document.createDocumentFragment();
  const counts = { lexicon: 0, compound: 0, rules: 0 };
  for (const t of last.tokens) {
    if (t.source) {
      const span = document.createElement("span");
      span.className = `src-${t.source}`;
      span.textContent = t.output;
      span.title = t.input;
      frag.append(span);
      counts[t.source]++;
    } else {
      frag.append(t.output);
    }
  }
  output.replaceChildren(frag);
  typed.textContent = last.text;
  const words = counts.lexicon + counts.compound + counts.rules;
  status.textContent = words
    ? `${words} words · ${counts.compound} compound · ${counts.rules} guessed`
    : "";
}

async function copy(text, button) {
  await navigator.clipboard.writeText(text);
  const label = button.textContent;
  button.textContent = "Copied";
  setTimeout(() => (button.textContent = label), 1200);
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

try {
  const res = await fetch("data/lexicon.tsv");
  if (!res.ok) throw new Error(res.statusText);
  lexicon = parseLexicon(await res.text());
  status.textContent = "";
  render();
} catch (err) {
  status.textContent = "could not load the dictionary";
  console.error(err);
}
