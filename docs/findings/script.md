# Map scripts and text: findings (Boku no Natsuyasumi 3, PS3, BCJS30010)

Map files (`map/M_*.bin.gzx`, 586 files) hold each scene's data, event scripts, voice-clip headers and **all scene
text** (dialogue, examine text, choices, minigame text). Tools: `tools/mapfile.py` (parse/list),
`tools/mapedit.py` (replace text of any length). Proven in RPCS3: the whole first scene played in English
(`work/screens/17_scene1_english.png`).

## File layout (decompressed; `.gzx` = u32 LE size + gzip)
All big-endian u32 unless noted.
- **Header** (0x80 bytes): `n_sections` (always 14), then 14 x (offset, size). Size 0 = section absent.
  Sections are 0x80-aligned and in order; the file is exactly header + sections (+ padding to 0x80). In M_D03000:
  0 = 0x80 (scene data, floats), **1 = 0x1c00 (events)**, 4 = 0x3200, 5 = 0x3380, 6 = 0x3d80 (4 MB, models/textures),
  13 = 0x409380.
- **Section 1, events** (absent in 94 files): `n_entries`, then n x (**id, size, offset**), offset relative to the
  section. Entry ids look like `0xa` (cutscenes) or `0x1ceb`, `0x623e4` (objects/triggers). 3,202 entries in all.
- **Entry**: `n_items`, then n x item offset (relative to the entry; **0 = no item**), then the items.
- **Items** are one of:
  - script code: a stream of halfword-sized instructions, `op (byte), length in halfwords (byte), arguments...`,
    e.g. `1e02 000a`, `0706 0002 0093 0000 feaa 0e00`. Cutscenes start with actor placements (16-byte records with
    position, rotation and an actor id).
  - **SGXD** voice-clip headers (Sony audio, little-endian fields; `NAME` chunk = clip name such as `000010_20`;
    the field at +8 (0xa0) = header size). The audio itself is elsewhere (voice files on disc).
  - **text**: u16 glyph indices + control codes, ending with `0x8000` (a few end with `0x8001` and run on into the
    next item, e.g. the haiku minigame's name lines), padded with zeros to 16 bytes.
- In cutscenes the items after the code come in (voice, text) pairs; an unvoiced line has a 0 voice offset.

## How text is referenced
The cutscene script shows each line with a "say" instruction, `1005 0000 <entry id> <time> <actor>` (e.g.
`1005 0000 000a 0012 0200`): times increase (0x12, 0x176, 0x2da, ... frames?) and there is one per (voice, text)
pair, so lines are taken **in order**, not by offset. The only things that locate a text item are the entry's item
offset list, the entry's size/offset in the section-1 table, and the section table in the file header. So a text
can grow or shrink by rebuilding those (what `mapedit.py` does):
1. replace the item (padded to 16 bytes); shift the item offsets after it;
2. change the entry's size and the offsets of entries after it;
3. change section 1's size; re-place every later section at 0x80 alignment and rewrite the header table.
Tested: one line grown in place (fits the 0x78-byte slack before section 4), and all ten lines of the first scene
translated (section 1 grew 0x1e0, sections 4/5/6/13 moved by 0x180, the file grew 0x180 bytes). The game played
the scene correctly, the 3D scene was intact (the 4 MB section moved without trouble) and the next map loaded:
**`index/bn3.idx` does not need updating for a changed uncompressed size**, and sections hold no absolute offsets
into each other (at least 4, 5, 6, 13 in M_D03000).

## Control codes in text
| code | meaning |
|---|---|
| `8000` | end |
| `8001` | line break (vertical: next column); in the Japanese script usually followed by `0000` (a one-cell indent) |
| `8002 xxxx` | page break; the argument is probably a time (it differs per page, e.g. 0x54, 0x106, 0xc9) |
| `8003 ... 8007 8007` | player-name placeholder: the glyphs between are the default (ボク); replaced by the name chosen at the start ("ボク: Yeah." in the test). Keep the structure as is |
| `8003`-`8007`, `8008`/`8009`, `800a` | seen in the renderer (`findings/renderer.md`); `8008`/`8009` may colour words |
| `800b XX` | page end with one argument word, like `8002 XX` (`0xafb68`); exported as `<qXX>`; one text only (title reveal, M_E01000/M_E01100:52da:148) |

## Coverage
`mapfile.py` finds 21,339 text items in the 586 map files. The earlier heuristic scan (`scan_text.py`) found 25,235
strings in `map/`; 21,086 of them are inside text items and the rest are binary false positives (3,892 at odd
offsets; the even ones are junk like ・月ポ　灼). So the text items are the whole map script. Many files are
day/night or state variants of one scene and share text (e.g. `M_A01000`/`M_A01001`).

## Translation pipeline (`tools/script.py`)
- `py -3.12 tools/script.py export` -> `work/script/map_items.tsv` (every text item: uid, file, entry, item, voice
  clip, Japanese) and `work/script/map_unique.tsv` (one row per distinct text). **21,339 items, 3,077 distinct texts,
  ~74,900 Japanese characters.** uid = SHA-1 of the item's words (first 10 hex digits): identical Japanese shares a
  uid across files (day/night variants), so each distinct text is translated once.
- Translation file: `key <TAB> English`. key = a **uid** (the shared translation of that Japanese text, used
  everywhere it occurs: the default) or a **location** `FILE:entry:item` such as `M_D03000:a:18` (the format of
  `map_unique.tsv`'s `first` column): that one item only, overriding its uid's text. A location that matches no text
  item is reported. Markup: `<pXX>` page breaks (keep the Japanese ones, with their arguments,
  in order), `{name}` = the item's own player-name placeholder, `|` = forced line break, `{n}` = glyph n
  (`{1591}` = ...). Characters: ASCII letters, digits, `. , : ; ? ! / ' -` (no `"`: use `'` or redraw a glyph).
- `py -3.12 tools/script.py import <file.tsv> [--only M_D03000]` -> `build/USRDIR/map/*.bin.gzx`, wrapped to 1120 px
  per line with the renderer's metrics. Regression: the uid-keyed scene-1 file is byte-identical to the hand-built
  one that played in RPCS3. Without `--only`, those 10 lines reach 51 items in 34 files (short replies such as
  {name}「うん」 recur).
- Overrides checked: with the 10 scene-1 lines shared plus `M_D03000:a:18` -> "{name}: Okay, Dad.", only that item
  differs from the uid-only build, another file's copy of the same Japanese keeps "Okay.", and in RPCS3 the line
  showed in its place with the rest of the scene unchanged (`work/screens/19_override_scene1.png`).
- Install: `tools/install.py` (verifies, keeps `.orig`, `--restore`); see STATUS "Driving RPCS3".
- To do: lines per page (only line width is checked now).

## Validation before translating (`script.py check`)
`py -3.12 tools/script.py check <translation.tsv>` builds nothing; it checks every row at every location it
applies to (a uid row at all its copies, unless a location key overrides one) with the import's own encoder:
- errors: not importable (characters without a glyph, `|` in a one-line menu record, ...); the protected tokens
  not exactly as in the Japanese (`{name}` count, page breaks `<pXX>` in order with the same argument, raw
  control codes); a word wider than a line (1120 px); more than 3 lines on one dialogue page (`MAX_PAGE_LINES`:
  2 are proven in RPCS3, 3 fit below y=520; the original pages have up to 3 columns); keys matching nothing;
- warnings: a menu line longer than `max_cells` (conservative: 10 cells fitted where 6 was the budget, 14 did
  not) or a description with more lines than the original.
Report -> `<translation.tsv>.report.tsv`; exit code 1 when there are errors. Tested: the scene-1, dinner-call,
item and marker files pass (only the known max_cells warnings); a file with one case per rule gave exactly the
nine expected errors. `export` and `check` share `all_items()`; the export is byte-identical to before.

## Not yet covered
- Text outside `map/`: `onmem/onmemdata.bin`, `onmem/ozicall.bin` (phone calls?), `submenu/*`, `title/*`, and the
  UTF-8 strings in the EBOOT (`findings/text.md`).
- Choice menus: the choice strings are text items (はい / いいえ), but how a choice picks its strings is not checked.
- Whether the `8002` argument is a time, and its unit, if English pages need different timing.
