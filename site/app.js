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
    imageCopied: "Billedet er kopieret",
    imageSaved: "Billedet er hentet",
    copyImage: "Kopiér som billede",
    counts: (w, c, r) => `${w} ord · ${c} sammensatte · ${r} gættet`,
    unicodeTitle: "Almindelig Unicode med kombinerende kroge, til steder uden skrifttypen",
  },
  en: {
    loading: "loading the dictionary…",
    failed: "could not load the dictionary",
    copied: "Copied",
    imageCopied: "Image copied",
    imageSaved: "Image downloaded",
    copyImage: "Copy as image",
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
  for (const b of document.querySelectorAll(".icon-btn")) b.title = b.ariaLabel = t("copyImage");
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


// ---- font family, weight and italic for the converter output ----
const WEIGHTS = [[100, "Thin"], [200, "ExtraLight"], [300, "Light"], [400, "Regular"], [500, "Medium"],
  [600, "SemiBold"], [700, "Bold"], [800, "ExtraBold"], [900, "Black"]];
const pick = { family: $("pick-family"), weight: $("pick-weight"), italic: $("pick-italic") };
function applyPick() {
  output.style.fontFamily = `"Lydskrift ${pick.family.value}", serif`;
  output.style.fontWeight = pick.weight.value;
  output.style.fontStyle = pick.italic.checked ? "italic" : "normal";
}
for (const el of Object.values(pick)) el.addEventListener("change", applyPick);
applyPick();

// ---- copy as image ----
const ICON = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>';
function toast(msg) {
  let el = document.querySelector(".toast");
  if (!el) {
    el = document.createElement("div");
    el.className = "toast";
    el.setAttribute("role", "status");
    document.body.append(el);
  }
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 1600);
}

/** Draw lydskrift text with the font's ligatures onto a canvas; resolves to a PNG blob. */
async function renderImage(text, { family, weight, style }) {
  const size = 56;
  const font = `${style} ${weight} ${size}px "${family}"`;
  await document.fonts.load(font, text);
  const scale = 2, pad = 36, lineH = size * 1.45, maxW = 1100;
  const ctx = document.createElement("canvas").getContext("2d");
  ctx.font = font;
  const lines = [];
  for (const para of text.split("\n")) {
    let line = "";
    for (const word of para.split(/(\s+)/)) {
      const next = line + word;
      if (line.trim() && ctx.measureText(next).width > maxW) {
        lines.push(line.trimEnd());
        line = word.trimStart();
      } else line = next;
    }
    lines.push(line.trimEnd());
  }
  const width = Math.ceil(Math.max(...lines.map((l) => ctx.measureText(l).width), 1)) + pad * 2;
  const height = Math.ceil(lines.length * lineH + pad * 2 - (lineH - size * 1.25));
  const canvas = ctx.canvas;
  canvas.width = width * scale;
  canvas.height = height * scale;
  ctx.scale(scale, scale);
  ctx.fillStyle = "#fffdf8";
  ctx.fillRect(0, 0, width, height);
  ctx.font = font;
  ctx.fillStyle = "#1b1b1f";
  ctx.textBaseline = "alphabetic";
  lines.forEach((l, i) => ctx.fillText(l, pad, pad + size + i * lineH));
  return new Promise((ok) => canvas.toBlob(ok, "image/png"));
}

function styleOf(el) {
  const cs = getComputedStyle(el);
  const family = cs.fontFamily.includes("Serif") ? "Lydskrift Serif" : "Lydskrift Sans";
  return { family, weight: cs.fontWeight, style: cs.fontStyle };
}

async function copyImage(text, el, button) {
  const blob = renderImage(text.trim(), styleOf(el));
  try {
    // passing the promise keeps Safari's user-gesture requirement happy
    await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
    toast(t("imageCopied"));
  } catch {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await blob);
    a.download = "lydskrift.png";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    toast(t("imageSaved"));
  }
  button?.classList.add("copied");
  setTimeout(() => button?.classList.remove("copied"), 1200);
}

$("copy-image").addEventListener("click", (e) => copyImage(last.text, output, e.currentTarget));
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-copy-image]");
  if (!b) return;
  const sel = b.dataset.copyImage;
  const el = sel ? document.querySelector(sel) : b.parentElement.querySelector(".lyd");
  copyImage(el.value ?? el.textContent, el, b);
});

// ---- family specimen ----
const waterfall = $("waterfall");
const specText = $("spec-text");
const specItalic = $("spec-italic");
let specFamily = "Sans";
function drawWaterfall() {
  waterfall.replaceChildren(...WEIGHTS.map(([w, name]) => {
    const row = document.createElement("div");
    row.className = "row";
    const label = document.createElement("span");
    label.className = "wname";
    label.textContent = `${name} ${w}`;
    const sample = document.createElement("span");
    sample.className = "lyd";
    sample.textContent = specText.value;
    Object.assign(sample.style, {
      fontFamily: `"Lydskrift ${specFamily}"`, fontWeight: w, fontStyle: specItalic.checked ? "italic" : "normal",
    });
    const btn = document.createElement("button");
    btn.className = "icon-btn";
    btn.dataset.copyImage = "";
    btn.innerHTML = ICON;
    btn.title = btn.ariaLabel = t("copyImage");
    row.append(label, sample, btn);
    return row;
  }));
}
for (const b of document.querySelectorAll("[data-spec-family]")) {
  b.addEventListener("click", () => {
    specFamily = b.dataset.specFamily;
    for (const o of document.querySelectorAll("[data-spec-family]")) o.classList.toggle("on", o === b);
    drawWaterfall();
  });
}
specText.addEventListener("input", drawWaterfall);
specItalic.addEventListener("change", drawWaterfall);
drawWaterfall();
for (const b of document.querySelectorAll(".icon-btn")) b.title = b.ariaLabel = t("copyImage");

// ---- the dictionary (last: everything above works while it loads) ----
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
