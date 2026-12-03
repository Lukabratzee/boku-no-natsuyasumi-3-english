# Translation batch contract (Boku no Natsuyasumi 3)

For a translator or a drafting tool. Nothing here needs a database: batches are TSV files made from
the same export the import uses, and a filled batch *is* a translation file.

## Workflow
1. `py -3.12 tools/script.py batches [--size 200] [--out <work>/batches]` writes deterministic files
   (same input -> byte-identical files): `script_NNNN.tsv` (event text and menus: one row per distinct Japanese
   text) and `eboot_NNNN.tsv` (EBOOT UTF-8 strings and the settings table).
2. Fill **only** the `en` column. Leave a row's `en` empty to keep the Japanese. Do not reorder, add or delete
   columns or rows; do not touch other columns. A draft is only a draft:
   it must pass the review below before step 3.
3. `py -3.12 tools/script.py check <filled.tsv>` - any filled file: script rows, EBOOT rows, or both in one file
   (the pilot is one combined file). Script keys get the script rules, EBOOT keys (`0x...`, `settings:<n>`) are
   applied together to an in-memory copy of `work/EBOOT.elf` exactly as `build_eboot.py --strings` does (in-place
   fit or relocation + repointing). Repeat until 0 errors. Report: `<filled.tsv>.report.tsv`, one class per row.
4. With the same file(s), unchanged:
   `py -3.12 tools/script.py import <filled.tsv>` -> `build/USRDIR/...` (EBOOT keys are skipped and counted);
   `py -3.12 tools/build_eboot.py --strings <filled.tsv>` -> `build/EBOOT.elf` (script keys are skipped);
   `py -3.12 tools/install.py --check`, then `install.py` (keeps `.orig`; `--restore` undoes).
   Several batch files: concatenate them first (each header line starts with `#` and is ignored).

## Stage 1: the first bulk set
Verified 24 Nov 2026: **2,975 of 3,822 rows eligible**
(2,638 event speech, 297 event narration, 24 item descriptions, 16 EBOOT system messages) in 15 files
`stage1_0001`…`stage1_0015` (200 rows each, the last 175; the EBOOT rows are at the end of file 15);
**847 excluded** (211 EBOOT insect parts, 130 NickNameA, 129 MusiName, 127 choice lists / haiku phrases,
68 NickNameB, 57 caps / glass ornaments, 45 title lists, 26 item names, 15 良, 10 settings, 7 nameentry:1,
7 MusiData, 4 Button, 3 nameentry:2, 3 SystemDataMsg, 2 name-grid tabs, 2 nameentry:6, 1 item title).
`script.py batches` also writes the partition (deterministic, same input -> same files):
`stage1_NNNN.tsv` (the eligible rows, same columns as the batches: translate only these in bulk),
`stage1_excluded.tsv` (key, kind, first location, number of locations, reason, Japanese) and
`stage1_summary.tsv` (rows per class / reason). `script.py check <file> --stage1` adds an error (`not-stage1`)
for every key outside the set, so a filled stage-1 file cannot carry other text into an import.
A text is eligible only if **every** location that shares it is eligible (one uid = one English everywhere) and
it has no glossary `todo` name (as the speaker, or anywhere for names of 2+ characters). Location classes:
| class | stage 1 | why |
|---|---|---|
| event speech `X「…」`, `「…」`; narration `『…』` (map files, dinner calls) | yes | wrap, pages, `{name}`, `{num}`, tokens: tool-proven; dialogue renderer live-proven |
| EBOOT UTF-8 system/save messages (from `0x1001d4a0`) | yes | system font; relocation tool-proven, autosave notice live; printf fields checked |
| menus whose screen is live-proven **and** whose draw call is opted into proportional Latin (`script.PROPORTIONAL_MENUS`): today only `item:5` item descriptions (up to 13 `prop_cells` units per line, 3 lines; spaces are written as glyph 1834) | yes | see renderer.md "Menus" |
| other menus: item title/names (`item:3`, `item:4`), title flow (`nameentry:1`, `:2`, `:6`), EBOOT `settings`, `onmem:Button` | no | fixed full-width cells; the probe found none of them drawn through an opt-in-able call |
| event choice lists / haiku phrases (no speaker, `\|`-separated options) | no | an option must stay one line; wrapping is not proven safe |
| `<8008>…<8009>` title lists | no | screen not live-checked |
| name-entry grid tabs (`nameentry:2:2`, `2:3`) | no | the character grid needs an English design first (renderer.md / PILOT.md) |
| item bottle caps / glass ornaments (`item:6`, `item:7`) | no | screens not live-checked |
| onmemdata SystemDataMsg, NickNameA/B, MusiName, MusiData | no | live use not checked; insects: naming policy below |
| EBOOT UTF-8 before `0x1001d4a0` (insect nickname parts / names) | no | screen not live-checked |
| any text with a glossary `todo` name (currently 良) | no | reading not established |
Images and movies are not text rows at all; they do not hold anything here back.
Stage 2 (`STAGE2.md`, `script.py check --stage2`) later admits, from these exclusions, only the fixed-cell menu
lists whose live copy and width are proven (item title/names, EBOOT settings, onmem Button, title-flow nameentry 1/2/6),
each line within a per-record cell budget; everything else above stays out.

## Insect naming policy (MusiName and insect words)
1. An established English common name, only with a cited source in the glossary note (status `proposed`).
2. Otherwise the Hepburn romanisation of the katakana, title case, split before a generic insect word where the
   Japanese has one (アゲハ, クワガタ, カミキリ, カマキリ, オサムシ, バッタ, トンボ, セミ, チョウ…):
   カラスアゲハ -> `Karasu Ageha`. Never a literal word-by-word rendering ("Crow Swallowtail").
3. A children's word the game itself explains gets the plain English it explains (カナチョロ -> `Lizard`, item:5:14).
4. ♂ / ♀ stay as their glyphs (`{n}`). Nickname parts built from character names keep the romanised character
   part (ミドウスバ = Mido(ri) + usuba -> `Midousuba`).
Insect rows are not in stage 1 until their screens are live-checked; the policy applies when they are.

## check classes
| level | class | meaning |
|---|---|---|
| error | `key` | key matches no text item / EBOOT string or record |
| error | `importable` | a character without a glyph, `\|` in a one-line record, `{name}`/`{num}`/page break in menu text |
| error | `tokens` | `{name}`, `{num}`, `<pXX>` (same argument, same order) or raw codes not exactly as in the Japanese; EBOOT strings: printf fields (`%d`, `%s`, `%02d`…) not the same, in the same order |
| error | `line-width` | a word wider than a dialogue line (1120 px) |
| error | `page-lines` | more than 3 lines on one dialogue page |
| error | `eboot-apply` | an EBOOT string/record cannot be written in place or relocated (no pointer, code-built address, no room) |
| error | `not-stage1` | (`--stage1` only) the key is outside the stage-1 bulk set |
| warning | `width-entry` | a menu line longer than its own original but not longer than the list's longest original (usually fits: the box is as wide as that) |
| warning | `width-list` | a menu line longer than any original line in its list: likely runs past the box (menus use fixed full-width cells until they are opted into proportional spacing). Exception proven live: the settings list showed "Screen size" (11 cells) |
| warning | `lines` | more lines than the original (menu descriptions, EBOOT strings) |

## Review (before a draft counts as translated)
Syntax checks do not catch meaning. Every row is read against its Japanese and context:
- proper names: from the glossary or evidence in the text (e.g. 勇人「俺様はハヤト」). A name whose reading is not
  established stays empty (glossary status `todo`) - never a guessed reading, never a translated meaning
  (イカ飯 is an animal's name, not "squid rice");
- songs and quotations: the glossary `lyric` lines; never invented;
- meaning (negation, who does what to whom), speaker voice, consistency with other rows of the same text;
- menus: fit `max_cells` where a natural wording exists, otherwise keep readable English and accept the width
  warning (record it). `ボク` in menu text is "I", not `{name}`.
A row that cannot be translated confidently is left empty and reported as a blocker.

## Columns (tab-separated, UTF-8, header line starts with `#`)
| column | meaning |
|---|---|
| `#key` | stable key. script: 10-hex uid = SHA-1 of the Japanese glyph words (the same Japanese everywhere shares it). A location key such as `M_D03000:a:18`, `ozicall:EV015220:4`, `item:5:21`, `onmem:Button:1` may be added as an extra row to override one location. eboot: `0x...` address or `settings:<n>` |
| `en` | the English to write |
| `kind` | `event` (dialogue/examine/choice text: auto-wrapped, pages), `rec` (one-line menu record), `str` (menu text, `\|` = line break), `eboot_utf8` (system dialogs, `\n` = line break), `eboot_rec` (EBOOT menu record) |
| `ja` | source, as markup: `\|` line break, `<pXX>` page break, `{name}` player name, `{num}` a number (e.g. days since the last bath), `<XXXX>` other control codes |
| `max_cells` | menus: longest line of the original in fixed full-width cells. English is drawn one letter per cell in menus, so stay within it (check warns) |
| `pages` | event text: number of pages; the English must have the same `<pXX>` page breaks, same arguments, same order |
| `tokens` | protected tokens that must appear in the English exactly as listed (`{name}`, `{num}`, `<pXX>`, `<XXXX>`) |
| `locations` | how many places use this text (all get the same English unless a location row overrides one) |
| `first` | the first location (file:entry:item) |
| `context` | event: voice clip, previous and next line in the same scene; menus: which menu/list it belongs to |

## Rules `check` enforces
- Characters: ASCII letters, digits, space and `. , : ; ? ! / ' -`; `{n}` inserts glyph n (`{1591}` = ...,
  `{1592}` = the full-width paren).
  No double quote, no accented letters (no glyphs for them). eboot rows: any UTF-8 (system font).
- Event text: protected tokens exactly as in `tokens`; at most 1120 px per line (wrapped automatically) and at most
  3 lines per page; `|` forces a line break.
- `rec`: one line, no `|`. `str`: `|` line breaks; more lines than the original only warns.
- Speaker style used so far in tests: `Aunt: ...` / `{name}: ...` (the player's chosen name).

## Context sources
- `docs/translation/glossary.tsv`: names and recurring terms (ja, en, kind, note, status). Keep it consistent with
  the batches; status `proposed` entries still need a decision.
- Screens and limits: `docs/findings/*.md` (dialogue layout, menus, which copies are live).
