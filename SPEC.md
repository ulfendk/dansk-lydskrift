# Dansk Lydskrift: specification

An invented spelling for Danish. It records every vowel quality, every vowel length and every stød.
The most common sounds are the cheapest to write, and it stays readable to anyone who knows the Latin alphabet.
There are no loose diacritics: every letter is either a plain letter or a letter with its shape changed.

## Principles

1. One letter per sound, with no silent letters.
2. The more common a sound is, the simpler its letter.
3. Changes are built into the letter's own shape, written in the same pen stroke, never as a separate mark.
4. The letter must stay recognisable to a reader of the Latin alphabet.

## Input: what you type

Lydskrift is stored as plain text that anyone can type. The **Lydskrift Sans** font draws it with ligatures.

| You type | Font draws | Meaning |
|---|---|---|
| `a' e' i' o' u' y' æ' ø' å'` | ą ę į ǫ ų y̨ æ̨ ø̨ ą̊ | long vowel with stød (a hooked vowel is long, so it is never doubled) |
| `l' m' n' n^' d^' v' j' r'` | ļ m̨ ņ ŋ̨ ð̨ v̨ j̨ ŗ | stød on a consonant after a short vowel |
| `a^` `ø^` `d^` `n^` | â ö ð ŋ | back a, open ø, soft d, ng |
| `A^` `Ø^` `D^` `N^` | Â Ö Ð Ŋ | capitals |
| `''` `^^` | ' ^ | a literal apostrophe or caret |

- A modifier can follow another: `a^'` is â with stød.
- A typographic apostrophe `’`, the kind autocorrect inserts, works like `'`.
- The real letters â ö ð ŋ, and the precomposed ņ ļ ŗ ţ ḑ, are accepted too.
- Long vowels are written twice: `fløød^e`. Long vowels with stød are written once, hooked: `hu's`.

### How the hook is drawn

The hook leaves the letter where the pen would leave it:

- **Stems** (l m n d, and ŋ's left stem): the stem carries on below the baseline, turns and flicks up to the right, thinning like a pen stroke.
  j, whose stem already runs into its descender, gets a small curl branching off to the right.
- **Bowls** (e o ø ö æ ð) and **a i u å â**: an ogonek, placed where Noto Sans places its own in ę ǫ ą.
- **Points** (v, and y where its arms meet): a short curl that rises again. It never reads as a descender, so v with stød stays distinct from y.

## Vowels

| Letter | Type | Sound | Example |
|---|---|---|---|
| i | `i` | close i | lige → `liie` |
| e | `e` | close e, and the unstressed schwa | se → `se'`, kage → `kaae` |
| æ | `æ` | open e | hjem → `jæm'` |
| a | `a` | front a | kat → `kat` |
| â | `a^` | back a | tak → `ta^k` |
| å | `å` | å and short o | måne → `mååne`, godt → `gåt` |
| o | `o` | close o | ko → `ko'` |
| u | `u` | u | hus → `hu's` |
| y | `y` | y | ny → `ny'` |
| ø | `ø` | close ø | søde → `søød^e` |
| ö | `ø^` | open ø | søn → `sø^n` |

Stress is predictable enough that it is never marked.

## Consonants

| Letter | Type | Sound | Example |
|---|---|---|---|
| ð | `d^` | soft d | mad → `mad^` |
| ŋ | `n^` | ng | ringe → `ren^e` |
| j | `j` | j, soft g, j-glide | vej → `va^j'` |
| v | `v` | v, v-glide | og → `åv` |
| r | `r` | consonant r only | rød → `rød^'` |
| (vowel) | | r after a vowel is written as the vowel you hear | mor → `moo`, her → `hæ'` |
| b d g | `b d g` | unaspirated stops at the start of a syllable | spise → `sbiise` |
| p t k | `p t k` | aspirated stops, and any stop at the end of a syllable | tak → `ta^k` |

Silent letters disappear: hvad → `vad^`, hjul → `ju'l`, mand → `man'`.

## Converter

`converter/lydskrift.js` turns standard spelling into the input text above:

1. **Lexicon.** 113,000 words from the NST Danish pronunciation lexicon. Their SAMPA transcriptions are mapped by `converter/sampa.js`.
2. **Compounds.** An unknown word is split into known words, longest first part first, allowing a linking *s* or *e*.
3. **Rules.** Anything else is guessed from its spelling (`converter/rules.js`). The rules never add stød.

### SAMPA mapping (NST → lydskrift)

| NST | Lydskrift |
|---|---|
| `i e E a A O Q o u y 2 9 @` | `i e æ a a^ å å o u y ø ø^ e` |
| `:` (length) | doubled vowel |
| `?` (stød) | `'` after the stød-bearing letter; a long vowel is then written once |
| `6` in a stressed syllable, not after a vowel | `å` (short open o, as in *godt*) |
| `6` after a vowel in the same syllable | that vowel, long (e/E → æ) |
| `6` elsewhere | `e` |
| `D N w R` | `d^ n^ v r` |
| `s'` (palatal) | `sj` |
| `b d g` at the end of a syllable | `p t k` |

## Open questions

- Should â and å merge, for a simpler but slightly lossy spelling?
- Should the vocalised r of *-er* get a letter of its own, separate from schwa?
- Regional variation in stød: the hook is written where the speaker has it.
