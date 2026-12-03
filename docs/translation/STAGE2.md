# Stage 2: proven fixed-cell menu text

Stage 1 (BULK.md) covered event speech/narration, the proportional item descriptions and the EBOOT system
messages. Stage 2 takes, from the 966 rows stage 1 excluded, only the menu lists whose live copy, Latin rendering
and box width are proven in RPCS3 (findings/other_text.md, renderer.md "Menus"). These menus draw every glyph,
Latin included, in one fixed full-width cell, so each English line has a hard cell budget.

## Partition (deterministic: `script.py batches`)
`script.py batches` writes, next to the unchanged stage-1 files, `stage2_NNNN.tsv` (same columns; the context
ends with `stage-2 width: at most N cells`), `stage2_excluded.tsv` (key, kind, first location, locations, reason,
Japanese) and `stage2_summary.tsv`. Rules (`script.py` `STAGE2_*`, `stage2_class`):
- a text is in stage 2 when it is not a stage-1 text, has no glossary `todo` name, and **every** location is
  eligible under stage 1 or stage 2 (one uid = one English everywhere: ニホンザリガニ is also an onmem MusiName
  record, so it stays out);
- stage-2 lists and their width rule (`own` = the record's original width, `list` = the list's longest original,
  N = a width shown live on that record):

| list | rule | evidence |
|---|---|---|
| `item:3` belongings title tab | own (3) | "Items" (5) ran past its 3-cell tab |
| `item:4` item names | list (14) | one column; the 14-cell original shows; "Radio card" (10 > own 8) showed |
| `settings` (EBOOT table) records 1-7 | list (7) | ＮＥＷ虫マーク (7) shows; "Screen size" (11) showed |
| `settings:0` title tab | own (2) | "Settings" (8) overran its 2-cell tab |
| `settings:8`, `settings:9` legend | 6, 4 | "Change", "Back" shown live |
| `onmem:Button` legends | own; `Button:1` 4, `Button:4` 4, `Button:5` 6, `Button:6` 6 | `Back` (`Button:1`), `Swap` (`Button:4`), `Camera` (`Button:6`) shown live on Bag / Fishing Gear / Specimen Box (`live_v_bag_top.png`, `live_v_fish_rigs.png`, `live_v_catch0.png`); all 11 `0xb24d4` `Button` sites opted into `LINE_PROPORTIONAL` (26 Nov) |
| `nameentry:1`, `:2`, `:6` title flow | own; `2:0` 10, `2:1` 9, `1:6` 9, `6:0` 3 | markers MK2, MK3, MK5, MK7 shown on their screens (`work/script/marker_nameentry.tsv`); `1:5` stays own (6): the stage-2 live run showed "Class and name" (14) running past the confirm board, so the earlier MK4 "reached its box edge" note overstated the room |

A text with several locations gets the smallest budget of them.
- Not in stage 2: `nameentry:1:3` ボク and the two kana tab rows. These are now handled separately by
  `tools/name_grid.py` after the text import (English grid/default live-proven on 20 Nov).
- Still excluded: SystemDataMsg / NickNameA / NickNameB / MusiName / MusiData and the EBOOT insect parts (live use
  not checked; insects also need the naming policy end to end), bottle caps / glass ornaments, highlighted title
  lists, choice lists / haiku phrases, todo names (未知, 良), images and movies.

Result (`work/batches`, SHA-256 prefixes): 51 rows in `stage2_0001.tsv` (0082FC52777F), 915 outside Stage 2
(three now handled by `tools/name_grid.py`, leaving 912 release-excluded)
(`stage2_excluded.tsv` C6BBB04B91F8, `stage2_summary.tsv` 8E85E64934EB). The stage-1 files are byte-identical
(`stage1_0001.tsv` 8471DAF61FF4, `stage1_summary.tsv` 2FD158B5E5EB); two regenerations compared equal file by file.

## Guard
`script.py check <file> --stage2`: `not-stage2` error for any key outside the stage-2 set (uid keys and EBOOT
`settings:n` keys; a location key by its own class), and `width-stage2` error for a line wider than its budget
(the usual `width-entry` warnings stay advisory). `--stage1` and `--stage2` are exclusive. `script.py selftest`
covers it (deterministic partition disjoint from stage 1, budgets as in the table, a stage-1 key, an excluded key
and an over-budget title rejected, fitting lines accepted).

## Per file
1. Review every row against its Japanese, context and budget; keep, fix or block (`work/stage2/*.review.tsv`);
   a row with no faithful English within its budget is blocked, never squeezed into a different meaning.
2. `translation/en/stage2_NNNN.tsv` = the non-blocked rows.
3. Gates: `check --stage2` 0 errors; scratch `script.py import` (menus verified) and `build_eboot.py --strings`
   (settings; verified); independent re-parse of every output (`work/tmp/rt2.py`): each translated location holds
   exactly the encoded English, every other record and section byte-identical, the EBOOT differing from the base
   build only in the settings pointer, the segment sizes and the string area.
4. Live proof in RPCS3 of representative screens, with originals restored afterwards.

## Progress
| file | rows | English | blocked | gates | live | commit |
|---|---|---|---|---|---|---|
| stage2_0001 | 51 | 49 | 2 | check --stage2 0 errors; import verified (26 item, 8 nameentry, 7 onmem records); build_eboot --strings: settings relocated (9 records), verified | settings, title flow, belongings, fishing gear (below & `RUNTIME.md`) | updated 26 Nov |

### stage2_0001 review
- English (49): settings Time / NEW bug / Message / Screen / Quality / Sound / Buttons and legend Change / Back; title flow
  Sign in diary, Which name for subtitles?, OK to use it?, Is it OK?, Bring a favorite along?, Class?, Name?, legend
  OK (決定, also Button:0); belongings title Bag; 25 item names (e.g. Exercise card, Coffee candy, Ramen snack,
  Thundercracker, Jet Cider caps, Glass ornament, Coiled rope, consistent with the stage-1 lines); legends Back
  (`Button:1`), View, Touch, Swap (`Button:4`), Cancel (`Button:5`), Camera (`Button:6`).
  Brand names that do not fit 14 cells are shortened to what the item is (ライオネスコーヒーキャンディ -> Coffee candy,
  ベビースターラーメン -> Ramen snack).
- Blocked (2, the Japanese stays): 設定 title tab (2 cells), クラスと名前 (6, see the width table).
- `&` has no menu glyph (the check caught `Class & name`).
- Live proof in RPCS3, installed with
  `install.py` and restored afterwards (`--restore`: 5 files back, no `.orig` left, `build/` emptied): settings screen
  all seven English items and the Change/Back legend, 設定 tab Japanese; diary prompt, Class?, Name?, the subtitle
  choice (options ボク / the entered name) and Is it OK? inside their boards, legend OK; belongings title Bag and the
  names Exercise card (13 cells) / Cardboard inside the list box. "Quality" reaches the value panel exactly where the
  7-cell Japanese ＮＥＷ虫マーク does. One failure, corrected before commit: Class and name (14) ran past the confirm
  board; its budget went back to 6 and the row is blocked. Not seen in this run (within their own width): OK to use
  it?, Bring a favorite along?, View/Touch legends, the other item names.
