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
| `a^` `e^` `ø^` `d^` `n^` | â ê ö ð ŋ | back a, vocalised r, open ø, soft d, ng |
| `A^` `E^` `Ø^` `D^` `N^` | Â Ê Ö Ð Ŋ | capitals |
| `''` `^^` | ' ^ | a literal apostrophe or caret |

- A modifier can follow another: `a^'` is â with stød.
- A typographic apostrophe `’`, the kind autocorrect inserts, works like `'`.
- The real letters â ê ö ð ŋ, and the precomposed ņ ļ ŗ ţ ḑ, are accepted too.
- Long vowels are written twice: `fløød^e`. Long vowels with stød are written once, hooked: `hu's`.

### How the hook is drawn

The hook has one shape everywhere: a small U-turn below the letter that ends pointing back up.
No Latin letter has that shape, so it reads as the stød mark and never as part of another letter.
It leaves the letter where the pen does:

- **Letters standing on the line** (n m l d a i u å â; v at its point): the last stroke carries on down, turns and rises again. In Serif, that stroke loses its foot serif, and in Serif Italic its cursive exit stroke: the pen goes straight from the stem into the hook. Bars, as at the foot of L and E, stay.
- **Bowls** (o e ø ö æ ð): the turn hangs from the lower right of the bowl.
- **Descenders** (j y ŋ): as in handwriting, the tail loops back up and crosses its own stroke just below the line.

## Vowels

| Letter | Type | Sound | Example |
|---|---|---|---|
| i | `i` | close i | lige → `liie` |
| e | `e` | close e, and the unstressed schwa | se → `se'`, kage → `kaae`, løbe → `løøbe` |
| ê | `e^` | the vocalised r of an unstressed *-er*, more open than schwa | løber → `løøbe^`, fortæller → `fåtæl'e^` |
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
| `6` elsewhere (unstressed vocalised r) | `e^` (ê) |
| `D N w R` | `d^ n^ v r` |
| `s'` (palatal) | `sj` |
| `b d g` at the end of a syllable | `p t k` |

## Open questions

- Should â and å merge, for a simpler but slightly lossy spelling?
- Regional variation in stød: the hook is written where the speaker has it.
