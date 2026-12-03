# Text outside the map files: findings (Boku no Natsuyasumi 3, PS3, BCJS30010)

Located and classified on 18 Nov 2026 by static analysis. The dinner calls (`ozicall.bin`, both copies) have
export/import since the evening of 18 Nov ("Dinner calls" below); the rest is not edited yet.
Counts are from the heuristic scan (`work/strings_all.tsv`) and a split of each blob into 0x8000-terminated strings.
Paths are under `USRDIR/`; all text is u16 glyph indices with the control codes of `script.md`, except the EBOOT's.

## Where it is
| file (entry) | container | what | text |
|---|---|---|---|
| `onmem/ozicall.bin` | named archive, 33 entries `EV005110.bin`... | dinner calls: おじ「おなかすいたろ？/もうごはんだよ」, おば「おーい、ごはん炊かさったよ」, bedtime (絵日記書いて/おやすみなさい), a few one-off events | ~120 text items in map-style item lists (with SGXD voices) |
| `onmem/onmemdata.bin` | named archive, 47 always-loaded files | see below | |
| ... `ozicall.bin` (entry 17) | | **byte-identical copy** of `onmem/ozicall.bin` | both must be patched |
| ... `evsys.bin` | map-style item list | 釣りを止めますか/はい/いいえ (stop fishing?) | 1 text item |
| ... `subsys.bin` | named archive of `.bms` | `ItemBase`, `ItemName`, `ItemItem` (25), `ItemCap` (50, **dummy ｘｘｘｘ text**), `ItemGlass` (7), `JumboMsg` (11), `InsectList` (2) | copies/older versions of the `submenu` texts below |
| ... `map_musi.bin`, `all_kusa.bin`, `haiku_data.bin` | nested archives / item lists | insects, plants(?), haiku minigame words (scan: 111, 33, 69 hits) | not yet split |
| ... `MusiName.bms`, `NickNameA/B.bms`, `SystemDataMsg.bms`, `Button.bms`, `tate_yoko.bms` | `.bms` | insect names, nickname parts, save messages(?), button legends(?), a vertical/horizontal table(?) | `NickNameB` and `SystemDataMsg` have no 0x8000 terminators: fixed-width records |
| `submenu/item/item.bin.gzx` | section table (8) | sec 3 `ItemBase`, sec 4 item names (fixed-width), sec 5 item descriptions (25), sec 6 bottle-cap flag descriptions (50, the real text), sec 7 glass ornaments (7) | |
| `submenu/fish/fish.bin.gzx` | section table (6) | sec 3 lures (3), sec 5 fish descriptions (11); secs 1, 2, 4 fixed-width names | |
| `submenu/jumbo/jumbo.bin.gzx` | section table (4) | sec 3: sort/status messages (9) | |
| `submenu/insect_list/`, `insect_root/` | section table | one message list each (sorting; "the cage is full") | |
| `title/nameentry/nameentry.bin.gzx` | section table (8) | secs 3, 4, 5, 7 the character grids; secs 1, 2, 6 fixed-width value tables / button legend (決定) | see `text.md` |
| EBOOT (data segment `0x1001c3e8`-`0x100b2608`) | UTF-8, NUL-terminated | 200 strings: insect nickname parts (太郎, 博士, ライダー...), insect name parts (ハヤト, カマキリ...), save-data messages for the system dialogs (システムデータ..., 破損したデータは使用できません, 新規データ) | 198 of 200 have a 32-bit pointer to their start, so they can be moved and repointed; the system dialogs can show Latin |

Not glyph text (images, a separate job): the picture-diary pages `submenu/diary/nikki001-095, 253-255.tm2`
(the diary is drawn as images), the insect encyclopedia `submenu/insect_root/zukan_001-128.tm2` and `book*.tm2`,
`title/title/*` (title menu), `submenu/root/base.tm2`, and the 22 `.pam` movies. `submenu/diary/diary_[dn].bin`
have one 466-glyph scan hit inside a 0x20480-byte section: probably a false positive (not checked).

## Container formats
1. **Section table** (map files, `submenu/*`, `title/nameentry`): `n`, then n x (offset, size), sections 0x80-aligned.
   `tools/mapfile.sections` reads it; `mapedit.replace_item` already re-places later sections.
2. **Named archive** (`onmemdata.bin`, `ozicall.bin`, `subsys.bin`, `map_musi.bin`): `n`, then n x
   (offset, size, name offset); NUL-terminated names after the data (e.g. `onmemdata.bin` names at `0x31c980`).
   Entries are 0x80-aligned. Growing an entry means re-placing later entries and rewriting the table; nested
   archives (`subsys.bin` inside `onmemdata.bin`) need it at both levels.
3. **Item lists** (`ozicall.bin`'s `EV*.bin`, `evsys.bin`): the map event-entry format (`script.md`);
   `mapfile.items` / `classify` find the text, so `script.py` export/import can be extended to them by adding a
   named-archive layer.
4. **`.bms` string lists**: strings ending in 0x8000, back to back with no padding (the file is padded at the end).
   Presumably selected by index (count of terminators), so a string can grow if the blob and its container size are
   rebuilt: to be confirmed in RPCS3. Some `.bms` are fixed-width records instead (no terminators): their record
   size has to be found before editing.

## Dinner calls: export/import done (18 Nov 2026, evening)
- `tools/archive.py` parses and rebuilds named archives. Confirmed layout: entries in table order at 0x80
  alignment, names in table order after the data, and **an unused slot (0, 0, 0) still takes an empty name (one
  NUL) in the names block**. An unchanged rebuild is byte-identical for `ozicall.bin`, `onmemdata.bin` and the
  nested `subsys.bin` and `map_musi.bin`.
- Each `EV*.bin` in `ozicall.bin` is exactly one map-style event entry (u32 n, item offsets, items): 26 entries,
  123 text items (dinner calls in several day variants, bedtime events, `EV405500` food descriptions without
  voices). `mapedit.replace_in_entry` replaces an item in such a standalone entry.
- `tools/script.py export` adds them (file `ozicall`, entry `EVxxxxxx`): 21,462 items, 3,122 distinct texts
  (45 new). `import` translates them and writes **both** `onmem/ozicall.bin` and `onmem/onmemdata.bin` (whose
  `ozicall.bin` entry gets the same bytes), after checking: same entries and item counts, each translated item
  exactly as written, the other items and the other 46 `onmemdata.bin` entries byte-identical; both canonical.
- **`index/bn3.idx` must follow size changes.** It is the game's file table (`tools/bn3idx.py`: 16-byte records
  kind, name offset relative to the record, disc sector, size; 5,816 records; all 4,315 uniquely named files
  match their original sizes). With `onmemdata.bin` grown by 0x980 bytes and the index unchanged, the game read
  the whole file and then hung during the boot logos ("The PS3 application has likely crashed"); with the index
  record set to the new size it booted normally. `tools/install.py` now regenerates `bn3.idx` from its original
  after every install/restore (`.orig` kept). Map `.gzx` builds so far were all smaller than the originals, which
  is why they never needed it.
- RPCS3 (18 Nov evening): translated `ozicall.bin` + `onmemdata.bin` + scene-1 map installed, index synced: boot, title
  flow and the English first scene are fine (`work/screens/21_onmem_patched_boot_and_scene1.png`). The dinner
  calls and the day-1 bedtime event (`EV015220`) themselves were **not** seen: the opening stops at the living room
  waiting for the player, so reaching them needs gameplay (a save near an evening would help).

## Title-flow menus: format confirmed with RPCS3 markers, export/import done (18 Nov 2026, evening)
- `title/nameentry/nameentry.bin.gzx` sections **1, 2, 6** are menu-string record lists: glyph words, each record
  ended by `0x8001`, no `0x8000`, section size = exactly the data (`mapfile.records` / `join_records`).
  1 = 日記帳に名前を書きましょう | メッセージ（セリフ字幕）表示では… | ゲーム中に使っていいですか？ | ボク | いいえ |
  クラスと名前 | これでいいかな？ | はい | いいえ | …「お気に入り」を連れて行きますか？ | はい | いいえ;
  2 = 何組ですか？ | 名前は？ | ひらがな | カタカナ | もどる; 6 = 決定 | キャンセル | もどる (button legend).
- **Marker test in RPCS3** (diagnostic, restored afterwards): seven records replaced by `MK1`-`MK7` text, some
  shorter and some longer than the Japanese (section 1 shrank, 2 and 6 grew). Every marker showed on its screen
  (diary prompt, class prompt + legend, name prompt, confirm, subtitle choice) and the untouched records next to
  them (はい/いいえ, ボク, the tabs, もどる) stayed correct, so **records are picked by index** and these sections
  are the live copy (`work/screens/20_nameentry_markers.png`, `mk_*.png`). A byte search of the 256 `.bin`/`.gzx`/
  `.bms` files in `title`, `submenu`, `onmem`, `system`, `index` (decompressed) and the EBOOT finds these strings
  only there: there is no second copy. (Same search: ItemCap's real text is only in `submenu/item/item.bin.gzx`;
  ItemItem is in both `item.bin.gzx` and `onmemdata.bin`.)
- (Correction, stage 2 live run: "Class and name", 14 cells, at the same record ran past the confirm board, so 14
  cells do not fit there; `script.py` keeps that record at its own 6-cell width. `work/screens/40_stage2_confirm.png`.)
- Latin in these menus is drawn in **fixed full-width cells** (not the proportional dialogue mode): "MK4
  Class/name" (14 cells) reached the edge of its box. English menu text must stay about as short as the Japanese
  until these draws are opted into proportional spacing (orientation 3, `renderer.md`).
- `tools/script.py` exports these records (file `nameentry`, entry = section, item = record index; uid as for
  event text, so はい shares its uid with the map choices) and imports them as one plain line each (no `|`,
  page breaks or `{name}`), rebuilding the section (`mapedit.replace_section`) and checking: other sections
  byte-identical, record counts unchanged, records exactly as written. `install.py` checks the same.
- **English name grid (20 Nov):** `tools/name_grid.py` keeps section 3's class grid, replaces sections 4/5 with
  fixed-cell uppercase/lowercase Latin pages (A-Z/a-z, digits, hyphen, apostrophe and period), rewrites the matching
  section-7 input values, labels the tabs `ABC`/`abc`, and changes the default name to `Boku`. The install verifier
  accepts sections 4/5/7 only when they exactly match this deterministic build. RPCS3 `grid2_names.png` showed the
  English grid and `grid2_confirm.png` showed an entered `A`; the title flow continued to the subtitle screen and the
  original file/index were restored byte-for-byte. Run it after `script.py import` so it augments translated records.
- Still undetermined: which copy the **item / insect menus** read (`submenu/*` vs `onmemdata.bin`'s `subsys.bin`;
  `ItemCap` differs: real text in `submenu/item`, dummy ｘｘｘ text in `subsys`). Reaching those menus needs
  gameplay, so no marker test yet; no `.bms` import until then.

## EBOOT system-dialog strings: in-place replacement, proven in RPCS3 (18 Nov 2026, night)
- `tools/eboot_strings.py export` lists the Japanese UTF-8 strings of the data area `0x1001c3e8`-`0x100b2608`
  (string start after a NUL, valid UTF-8, contains kana/kanji): **227 strings**, all reached through an aligned
  32-bit pointer; **212 "safe"**: no aligned word and no code-built address (lis + addi/ori/load/store) points
  inside them. Output `<work>/script/eboot_strings.tsv`: addr (stable ID), capacity in bytes, pointer count,
  safe, Japanese. The 15 unsafe ones (e.g. `0x1002f9a0`, the "144KB needed" save message; some insect names)
  share bytes with another string and need relocation instead.
- `build_eboot.py --strings <addr TAB English>` writes English **in place** (UTF-8, at most the original byte
  length, rest of the old bytes up to the old NUL zeroed); no pointer changes; `eboot_strings.apply` refuses
  unsafe or unknown addresses and over-long text and checks that no other byte changed. Japanese takes 3 bytes per
  character, so English usually fits.
- **RPCS3 proof**: `0x1002ed10` (the boot autosave notice, shown by the PS3 system dialog in the system font) set to
  "This game supports autosaving of system data. / The HDD access indicator flashes while autosaving. Do not
  turn off the power during that time." The notice showed in English with its line break and OK button
  (`work/snaps/es2_*.png`, `es3_notice.png`); Cross dismissed it and Start reached the title menu (`es3_menu.png`).
  RPCS3's F12 screenshot is black for this dialog (it is an emulator overlay): use window snapshots.
- **Relocation (19 Nov 2026):** English longer than its slot, or for a string that shares bytes with another, is
  written to `0x669100..0x670000` (the free zero gap after the cave and metrics table, segment 1 extended over it;
  ~28 KB) and every aligned pointer to the string's start is changed; the old bytes are left as they are, so
  strings pointing into them keep working. Allowed only when all those pointers are in data segments and no
  code-built address equals the start: true for **all 227** strings (including the 15 shared-byte ones). A final
  byte diff allows only the slots, the new area, the pointer words and the program-header size.
  **RPCS3 proof:** the autosave notice relocated with a 229-byte English text (slot 223) showed in full and the
  game reached the title menu (`work/screens/28_relocated_notice.png`). Refusals tested: unknown address, empty
  text, more than the free area.
- Not covered: checking where each of the other 226 strings is shown (insect nickname/name parts are probably
  composed into names, so their English must work as fragments).

## Item menu: live copy found, export/import done (19 Nov 2026, early hours)
- **Reaching it:** after the opening scenes (~160 s after the first-scene route) the player has control in the
  living room; **Triangle (V) or Square (Z)** opens the submenu desk. Its object labels (持ちもの, 採集セット,
  釣り道具, もどる, 設定) are images. The cursor's starting object varies; move to the bag, then press Cross to open
  the belongings screen.
- **Live copy (A/B marker):** `持ち物` set to "MKA" in `onmemdata.bin` > `subsys.bin` > `ItemBase.bms` and to
  "MKB" in `submenu/item/item.bin.gzx` section 3 (same length, no size change). The belongings screen's title
  showed **MKB**: the item menu reads `submenu/item/item.bin.gzx`; the `subsys.bin` copies are not used there
  (`work/screens/22_item_menu_AB_marker.png`).
- **The `.bms` "fixed-width records" are not fixed-width.** Every `.bms` and menu section seen is one of two
  index-addressed list formats (`mapfile.py`), with the section/file size exactly the data:
  - record list: entries ended by `0x8001`, one line each (`mapfile.records`): `ItemBase`, `ItemName`,
    `Button`, `SystemDataMsg`, `NickNameA/B`, `MusiName`, `MusiData`, `tate_yoko`; `item.bin` sections 3, 4;
    `nameentry` 1, 2, 6;
  - string list: entries ended by `0x8000`, `0x8001` = line break (`mapfile.strings`): `ItemItem`, `ItemCap`,
    `ItemGlass`, `JumboMsg`, `InsectList`; `item.bin` sections 5, 6, 7.
  All 14 `.bms` of `onmemdata.bin`/`subsys.bin` and `item.bin` sections 3-7 round-trip byte-identically.
  `tate_yoko.bms` is the vertical -> horizontal punctuation table used by the renderer's remap (`renderer.md`).
- `item.bin` and `subsys.bin` differ in one item name (24: 赤ちゃん牛のミルクバケツ vs 哺乳バケツ) and in
  `ItemCap` (real flag texts vs dummy ｘｘｘ text), consistent with `subsys.bin` being an older, unused copy.
- **Export/import:** `script.py` `MENUS` now covers `submenu/item/item.bin.gzx` (3 = title, 4 = item names,
  5 = item descriptions, 6 = bottle-cap descriptions, 7 = glass ornaments; 110 non-empty entries), keys
  `item:<section>:<index>`. Export rows carry `max_cells=N` in the voice column (the original's longest line in
  fixed cells); import accepts `|` line breaks in string-list entries, warns when a line is longer than
  `max_cells`, and verifies (other sections byte-identical, entry counts unchanged, entries exactly as written).
- **RPCS3 proof** (`work/screens/23_item_menu_english.png`): title "Items", names "Radio card" and "Box", and the
  description "Cool box, / fastest / slider!" showed on the belongings screen; the cursor worked. "Items" (5 cells)
  ran past its 3-cell title tab, as `max_cells` predicted; the 10-cell lines fitted the description box.
  Originals restored afterwards.
- Not covered yet: the insect list / jumbo / fish menus (`submenu/insect_list`, `insect_root`, `jumbo`, `fish`),
  the top-level `onmemdata.bin` `.bms` (Button, SystemDataMsg, NickName, MusiName: single copies, live use not
  checked), and proportional spacing for menus (needs the menu draw calls opted into orientation 3).

## Settings menu: `submenu/config` is NOT the live copy; menu tables inside the EBOOT (19 Nov 2026)
- All other `submenu/*.bin.gzx` text sections use the same two list formats (strict parse, byte-identical round
  trip): `config` 1 (settings: 設定 時間 ＮＥＷ虫マーク メッセージ 画面サイズ 画質 サウンド ボタン感度 変更 キャンセル),
  `clothes` 1, `diary_d`/`diary_n` 2 (絵日記を描いて寝ますか？|はい|いいえ), `fish` 1-5, `insect_list` 3,
  `insect_root` 3, `jumbo` 3. In `insect_root`/`jumbo`/`diary` the 0x8001 parts are separate messages and
  choices, not line breaks: an English version must keep their number.
- **RPCS3 negative test:** `config.bin.gzx` section 1 translated to English and installed: the settings screen opened
  from the title menu (設定, `work/screens/26_...`) **and** the one opened from the submenu desk (設定 object,
  `match.py cfg`, `27_...`) both stayed Japanese. `config.bin` is not read by either.
- **The EBOOT holds glyph-word menu tables** (data segment, around `0x100b2d40`, a pointer to it at `0x68068c`):
  the settings list in the record-list format (ending in もどる where `config.bin` has キャンセル), an alphanumeric
  grid, and a variant of the insect-cage messages (…標本を消しますか？|はい|いいえ). These are the live settings
  text. 5 of 6 `config` entries and 2 of 3 `clothes` entries also occur there.
- So `script.py` `MENUS` keeps only the live-proven `nameentry` and `item`; `config` is excluded as proven dead,
  and clothes/diary/fish/insect_list/insect_root/jumbo are excluded until a live check (they have variant copies in
  the EBOOT or `onmemdata.bin`; `fish` shares 12 entries with `onmemdata.bin`, `jumbo` 7).

## EBOOT glyph-word menu tables: structure traced; settings table editable, live-proven (19 Nov 2026)
- Region `0x100b2ae0`-`0x100b3000` (0x520 bytes) of the EBOOT data segment holds six glyph-word lists, each reached
  through exactly one aligned data pointer, with **no code-built address** (lis + addi/ori/load/store) into the region:
  | start | pointer at | slot | contents |
  |---|---|---|---|
  | `0x100b2aee` | `0x34dd38` (segment 1) | runs on | 9 spaces + 逃がしますか？\|はい\|いいえ (shares its tail with the next) |
  | `0x100b2b00` | `0x680fb4` | 256 | 逃がしますか？\|はい\|いいえ … (0x8000 strings) |
  | `0x100b2c00` | `0x680770` | 64 | clothes: 着替え\|シャツ\|くつ\|変更\|もどる (5 records) |
  | `0x100b2c40` | `0x680d70` | 256 | insect-cage messages (0x8000 string with parts) |
  | `0x100b2d40` | `0x68068c` | 128 | **settings: 10 records**, 94 bytes of data, zero to the slot end |
  | `0x100b2dc0` | `0x688988` | 576 | character grid (digits, Latin, kana) |
  The settings pointer sits in a table of pointers to UTF-8 strings (`0x1001f170`, …), consistent with a menu's
  string table. After each list the slot is all zero up to the next list.
- `eboot_strings.GLYPH_TABLES` lists only `settings` (its screen can be checked); `glyph_tables()` asserts the
  structure (one data pointer, no code-built address into the slot, record count, zero padding) and
  `eboot_strings.py selfcheck` adds a byte-identical no-op round trip. `export` writes `eboot_menus.tsv`
  (key `settings:<index>`, max_cells, Japanese); `build_eboot.py --strings` takes these keys: the record list
  is rebuilt and written in place (zero-padded) when it fits the slot, otherwise relocated to the string area
  and the single pointer repointed (old bytes untouched).
- **RPCS3 proof:** all 10 records in English (172 bytes > the 128-byte slot, so relocated): the title-menu
  settings screen showed Settings/Time/New-bug mark/Messages/Screen size/Quality/Sound/Button feel and the button
  legend ⓧChange ⓞBack (records 8, 9 are the legend) (`work/screens/30_eboot_settings_relocated.png`).
  "Settings" (8 cells) overran its 2-cell title tab, as max_cells predicts. Original EBOOT restored.
- Not editable yet, on purpose: clothes and cage lists (their screens are not reachable from a new game; whether
  the EBOOT or the `submenu` copy is live is unknown), the release prompt (a pointer in segment 1 and a shared
  tail), the character grid (name-entry data, not text).

## Top-level onmemdata.bin text lists: export/import (19 Nov 2026)
- `Button`, `SystemDataMsg`, `NickNameA`, `NickNameB`, `MusiName`, `MusiData` (.bms entries of `onmemdata.bin`) are
  0x8001-terminated record lists (`mapfile.records`, strict; entry size = data): 7 + 3 + 131 + 80 + 132 + 7 =
  **360 records**. `tate_yoko.bms` has the same format but is the punctuation remap table (not text); the
  `subsys.bin` lists are an unused older copy. Whether other copies of these lists exist is not established.
- **Live:** with `Button.bms` set to markers, the belongings screen's legend showed **ⓞBT1** (record 1 = もどる)
  (`work/screens/31_button_bms_live.png`). The others are not seen on screen yet.
- `script.py` exports them (file `onmem`, keys `onmem:<List>:<index>`, `max_cells`) and imports them into one
  rebuilt `onmemdata.bin` together with the dinner-call copy (`import_onmem`, `verify_onmem`: list record counts
  unchanged, records exactly as written, every other entry byte-identical, canonical). `script.py selftest`:
  no-op rebuild byte-identical, a marker in all 360 records verified with the 40 untouched entries identical,
  three broken rebuilds caught. `install.py` already accepts `.bms` changes with unchanged record counts.

## Remaining submenus: live copy not reachable from a new game (19 Nov 2026)
One bounded RPCS3 run with position-coded markers (e.g. `CL1:0` = clothes section 1 entry 0) installed in
`clothes`, `fish`, `insect_list`, `insect_root`, `jumbo`, `diary_d`, `diary_n` (`|` part counts kept), then the
submenu desk walked object by object (Cross, Right, Circle, Left; `match.py desk` to recover the desk):
- The desk cursor only ever reaches five objects: 採集セット, 持ちもの, もどる, 釣り道具, 設定 (all runs). The
  hanging shirt (clothes) is not selectable at this point.
- Cross on 採集セット (insect list) does nothing at the start (no insects yet): 10 passes, no screen, no marker
  (`work/screens/29_desk_objects_ab_run.png`). Cross on 釣り道具 (fish) also does nothing (`it_02`/`it_03`:
  the desk stays with 釣り道具 selected): the player has no fishing rod until 「釣竿を手に入れた！」 later.
- The insect-cage messages, jumbo and the bedtime diary prompt need captured insects or the end of a day.
- **Result: inconclusive, not negative.** No marker showed because no screen opened. Their live copy needs a save
  from later in the game (or a lot of gameplay); until then they stay out of `script.py` `MENUS`. Originals
  restored afterwards. `match.py` refs added for the desk (`desk`) and the fishing-gear bubble (`fishtool`).

## August 16 save (`SAVE15`): live vs dead submenu & insect copies proven (26 Nov 2026)
- **Clothes (`translation/en/submenus_0001.tsv`):** EBOOT glyph table `clothes` at `0x100b2c00` (5 records ending in
  `もどる`, `eboot_strings.GLYPH_TABLES["clothes"]`) is **live** (`live_v_clothes1..2.png`); `submenu/clothes/clothes.bin.gzx`
  section 1 (ending in `キャンセル`) is dead. The shirt/shoe wheel labels inside the green board (`クマちゃん`, `おサカナ`,
  `はく`/`はかない`) are baked TIM2 textures (`img_clothes_base.tm2`), not glyph text.
- **Fishing Gear (`translation/en/submenus_0001.tsv`):** `submenu/fish/fish.bin.gzx` sections **2, 3, 4, 5** are **live**
  (`script.MENUS["fish"]`, `live_v_fish_menu..rigs.png`, `live_v_catch0..2.png`); section **1** (`変更|キャンセル|カメラ操作`)
  is dead — `CSubmenuFish` (`0x1ee738`) reads `onmem:Button` (`r4 = 8`) instead. Rig selector graphics (`ミャク`/`毛ばり`/`浮き`)
  and Catch stat labels/units (`最大:`, `平均サイズ:`, `センチ`, `匹`) are baked TIM2 textures.
- **Insects & `SystemDataMsg` (`translation/en/insects_0001.tsv`):** top-level `onmemdata.bin` `.bms` lists (`MusiName`,
  `MusiData`, `NickNameA`, `NickNameB`, `SystemDataMsg`) and the 211 EBOOT UTF-8 insect strings (`0x1001c3e8`–`0x1001d2e0`)
  are imported and live-verified across `CInsectList`, `CJumbo`, and `CBookProc` (`live_i_list.png`, `live_v_magnum_fix.png`,
  `live_v_spec1.png`). Shared uid `ニホンザリガニ` (`eb6cbcf6d6`) translates to `Nihon Zarigani` for `MusiName` with location
  override `item:4:13 -> Crayfish` so the fixed 14-cell Bag item list stays within budget. The `ミリ` size unit (`34ミリ`,
  `50ミリ`) is a baked TIM2 sprite (`img_specimen_parts.tm2`, `jumbo_bg.tm2`, `list_bg.tm2`).
- **Tweezers sort popups & cage prompts (identified, not yet in `MENUS`):** `onmem/onmemdata.bin -> subsys.bin`
  (`JumboMsg.bms` and `InsectList.bms`, 8 sort options including `価値の高い順にならべる`, drawn via `0x224c54`) are **live**
  on the Tweezers sort popup (`live_jumbo_tweezers.png`), whereas `submenu/jumbo/jumbo.bin.gzx` (4 options) and
  `submenu/insect_list/insect_list.bin.gzx` (7 options) are older dead copies. EBOOT `0x100b2b00` and `0x100b2c40`
  hold the live release/cage-full strings (`submenu/insect_root/insect_root.bin.gzx` sec 3 is an older variant).

## Unlocked submenu/choice containers & UI sprite atlas audit (26 Nov 2026, night)
- **Live text containers wired in `script.py`, `eboot_strings.py`, and `install.py`:**
  - `onmem/onmemdata.bin -> subsys.bin` (`JumboMsg.bms` 11 strings, `InsectList.bms` 2 strings): live Tweezers 8-option sort popups (`0x224c54`) and end-of-summer Favorite-beetle prompts (`0x21b7d0`/`0x21b898`), translated in `translation/en/submenus_0001.tsv`.
  - `onmem/onmemdata.bin -> evsys.bin`: live `釣りをやめますか？|はい|いいえ` inline-header choice (`evsys:0:4`, choice layout `[8]` with `cur_col = 1`; padded in place to preserve 128-byte alignment of sibling items at `0x100`/`0x400`), translated in `translation/en/choices_0001.tsv`.
  - `submenu/diary/diary_d.bin.gzx` & `diary_n.bin.gzx` section 2: bedtime diary prompt `絵日記を描いて寝ますか？|はい|いいえ` (`4cad107a82`, choice layout `[6]`), translated in `translation/en/submenus_0001.tsv`.
  - EBOOT `GLYPH_STRING_LISTS["cage_catch"]` (`0x100b2b00`, 5 strings) & `GLYPH_STRINGS["cage_msg"]` (`0x100b2c40`, 11-part prompt string): field bug-catching / cage-full / specimen-discard prompts (`0x217430`–`0x217e34` and choice layouts `[2, 3, 4]`), translated in `translation/en/submenus_0001.tsv`.
  - Scrollable 24/25-option topic choices (`33e08f1b95` Hayato's 24 insect topics, `ff97581866` Rei's 25 Hokkaido-slang & bug-sumo topics): drawn horizontally by `0x2aa480`–`0x2aa690` (`0x2aa580`/`0x2aa648` switched to orientation 3; trailing `0x8001` sentinel before `0x8000` preserved in `encode_choice`), translated in `translation/en/choices_0001.tsv`.
  - `settings:0` (`設定` -> `Config` in `submenus_0001.tsv`): fits cleanly inside the 126-px green title tab once `CConfigProc` (`0x1f2138`..`0x1f285c`) is switched to orientation 4 (`live_spr2_cfg.png`).
- **Proven dead containers (unreferenced in `EBOOT.elf`):** `submenu/clothes/clothes.bin.gzx`, `submenu/config/config.bin.gzx`, `submenu/jumbo/jumbo.bin.gzx`, `submenu/insect_list/insect_list.bin.gzx`, `submenu/insect_root/insect_root.bin.gzx`, `submenu/cage/cage.bin.gzx`, and developer test map `map/M_K90000.bin.gzx` (`b"K90000"` / `b"M_K9"` absent from `EBOOT.elf`).
- **Where `ミリ` and `センチ` actually live:** `CBookProc` (`0x1fb400: li r4, 10 -> bl 0xac434`) draws `ミリ` from **`onmem/onmemdata.bin -> onmemtex.tm2`** `BUV[5]` `(216, 92, 432, 128)` (`0123456789ミリ`), and field `センチ` from `BUV[23]` `(672, 48, 944, 84)` (`0123456789. :センチ`). Built into English (`mm`, `cm`) along with 22 other UI `TIM2` sheets by `tools/ui_images.py` (`docs/translation/IMAGES.md`).

## Haiku subsystem (`onmemdata.bin -> haiku_data.bin`), voice-verified proper nouns, & `nameentry:1:5` (27 Nov 2026)
- **`onmem/onmemdata.bin -> haiku_data.bin` container structure:** `haiku_data.bin` is a standard 4-entry `archive.py` named archive (`tango.bin`, `fixed_point.bin`, `fixed_title.bms`, `title_msg.bin` — `0x8200` is the name-table offset), and its nested `title_msg.bin` is a standard 68-entry `archive.py` named archive (`title01.bms`..`title68.bms` — `0x6580 + 12*i` are name-table offsets).
  - `fixed_title.bms` is a `mapfile.strings` list of `68` `0x8000`-terminated haiku titles (`onmem:HaikuTitle:0..67`).
  - Each `title01.bms`..`title68.bms` inside `title_msg.bin` is a single raw `0x8000`-terminated `u16` script string (`haiku_msg:title01..68:0`, no `ALIGN_ITEM` zero padding) carrying the bus driver's progressive `<qN>` syllable/title reveal speeches.
  - `script.py` exports, width-checks, and imports both `fixed_title.bms` and `title_msg.bin` canonically inside `haiku_data.bin` -> `onmemdata.bin` while keeping `tango.bin` and `fixed_point.bin` byte-identical (`script.py selftest` asserts no-op byte identity and edited round-trip; `install.py` verifies `haiku_data.bin` structurally). All `193` haiku strings (`45` verse fragments + `12` UI strings + `68` titles + `68` reveal speeches) are translated in `translation/en/haiku_0001.tsv`.
- **Run-on `0x8001`-terminated signature items (`01b375c2d3` `- {name}|`, `4a2d6ce4e3` `- Hiromi|`):** map items that end with `0x8001` (line break into the next item) instead of `0x8000` are normalized in `mapedit.wrap()`, `mapedit.line_widths()`, and `script.page_lines()` so width checks and imports preserve their trailing `0x8001` cleanly.
- **Voice-verified character & place readings (`docs/translation/glossary.tsv`, `translation/en/names_0001.tsv`):** all `6` remaining readings (`39` rows) were verified directly against spoken `.sgb` audio tracks in `USRDIR/voice/`: `良` = `Ryo`, `猪茂別` = `Imobetsu`, `大神` = `Ogami`, `雪野内` = `Yukinonai`, `楡杏寺` = `Yuuanji`, and `保田` = `Yasuda`.
- **Proportional `nameentry` & `nameentry:1:5` (`Class & Name`):** opting all `20` single-line `title/nameentry` draw sites (`0x313440`–`0x3148d0`) into orientation 4 (`PROPORTIONAL_MENUS` on `nameentry:1`, `nameentry:2`, `nameentry:6`, `onmem:Button`) unlocks `nameentry:1:5` (`30804a2c58` `クラスと名前` -> `Class & Name` in `submenus_0001.tsv`, live-verified in `live_s2_04_confirm_class_and_name.png`).
- **Memories (`CSaveLoadBase::funcList` `0x31f928`):** `Continue` (`mode == 0`) filters `SAVEDATA_LIST_PARAM` for `listParam[0] == 'G'` (`BCJS30010-SAVE01`/`SAVE02`/`SAVE15`), whereas `Memories` (`mode == 1`) filters exclusively for clear-game `CLR` saves.
