# Text renderer: findings (Boku no Natsuyasumi 3, PS3, BCJS30010)

Static analysis of the decrypted EBOOT (`work/EBOOT.elf`, PPU hash `PPU-9be88bc3716c8778d89aa239c2fe08f7434cbc4d`)
with `tools/ppc.py` (Capstone), checked in RPCS3 with patches. Addresses are virtual addresses.
Code uses 32-bit pointers; each function loads its module TOC base into r30 with `lwz r30, -0x7df0(r2)`
(r2 = 0x6be8a8, so r30 = 0x67f2c8 for all of the text code below).

## Result
**The renderer already has a horizontal mode, and dialogue can be switched to it with RPCS3 patches.** Proven on screen
(`work/screens/12_horizontal_latin_layout_patched.png`): おば「Hello there / World drawn left to right at the lower left,
with the drop shadow and the 0x8001 line break working. Patch: `patches/rpcs3/BCJS30010_patch.yml`.
**Proportional Latin also works**, in a patched EBOOT built by `tools/build_eboot.py` (section "Patched EBOOT").

## Call chain (dialogue)
| addr | what |
|---|---|
| `0xb3144` | message window update/draw (object in r4/r31). Calls `0xb08d4`, `0xb0b10` (page/typewriter logic: handles 0x8000/0x8002/0x800a/0x800b), `0xb2b54` (window background quad), then, when field `0x58 == 0xff`, draws the text at `0xb3280`-`0xb32b8` |
| `0xb3280` | loads the layout globals and calls `0xb1e1c` with **orientation = word at `0x101dbe98`** (`lwz r0,0(r9)` at **`0xb3294`**) |
| `0xb1e1c` | wrapper 1: multi-line draw. Counts glyphs per font page (`0xaf9f4`), then calls the renderer |
| `0xafe18` | **the renderer**: walks u16 glyphs, handles control codes, keeps the pen in f30 (x) / f31 (y) |
| `0xb0298` | per-texture-page draw of the queued glyph quads |

Other entry points: `0xb2030` = public "draw text" (r6 string, r7 orientation: 0 vertical, 1 horizontal, 2 = global
at `0x101dbe3c`; f1-f3 position, f4/f5 cell size, f6/f7 scale, f8-f11 colour, each defaulting from a table when 0.0;
a shadow byte draws it twice, offset). 23 callers; most pass 1 (horizontal). Vertical (r7=0) callers: `0xae9f4`/`0xaeb30`
(a text object at `0xae89c`, drawn with a +2,+2 shadow; *not* the dialogue, patching it changed nothing seen so far),
`0x2064b4`/`0x206504`; `0x2cda10` reads r7 from a global. `0xb228c` = wrapper 2 (single line, optional end-align),
`0xb2758` = wrapper 3 (one glyph; used by `0xb2950` "draw one glyph", 25 callers). These are candidates for the other
vertical screens (diary? examine text?) and should be checked when those screens are looked at.

## The renderer `0xafe18`
Arguments that matter: f1/f2 start x/y (copied to f30/f31 and kept in f29/f28), f10 = **cell width** (f27),
f11 = **cell height** (f26), stack word at caller `0x9c` = **orientation** (r26), byte at `0xa7` = stop at first 0x8001,
byte at `0xaf` = draw one glyph only, word at `0xb4` = end-align (uses `0xafd78`, a glyph counter).

| | orientation != 0 (horizontal) | orientation == 0 (vertical) |
|---|---|---|
| each glyph (`0xb010c`) | `x += cell width` (`0xb0130` `fadds f30,f30,f27`) | `y += cell height` (`0xb0110` `fadds f31,f31,f26`) |
| `0x8001` (`0xb0118`) | `y += cell height; x = start x` (`0xb0138`) | `x -= cell width; y = start y` (`0xb0124`) |

Control codes in the renderer: `0x8000` end; `0x8001` new line/column; `0x8002` and `0x800b` stop drawing (page end:
the page logic in `0xb0b10` handles them; both have one argument word: the next-page finder `0xafb68` treats 0x800b
exactly like 0x8002 and starts the next page after the argument); `0x0000` advances without drawing;
`0x8003`-`0x8007` are skipped without advancing (probably carry no drawing effect: voice/wait/etc.); `0x8008` sets a
colour from a pointer (bytes 3-5 = RGB) and `0x8009` ends it (guess: highlighted words). Glyph = `index` in
`bn3font.fnt`; the page is `index / glyphs_per_page` (`0xafad0`). **Every glyph advances by the same cell size**:
there is no width table, so Latin is monospaced.

## Layout values (dialogue)
Globals (all in BSS, set per message):

| global | TOC slot (r30=0x67f2c8) | passed as |
|---|---|---|
| `0x101dbebc` position x,y,z | -0x7f84 | f1-f3 |
| `0x101dbeac` colour RGBA | -0x7f70 | f4-f7 |
| `0x101dbea4` scale x,y | -0x7f64 | f8, f9 |
| `0x101dbe9c` cell w,h | -0x7f58 | f10, f11 |
| `0x101dbe98` orientation | -0x7f44 | stack (renderer r26) |

`0xb0d40`-`0xb0e80` copies them per message from the **layout table at `0x100a4584`** (TOC -0x7ecc): 3 entries of
0x2c bytes (11 floats), entry chosen by display mode (0 when a width field is 0x500 = 1280, i.e. 720p):

| entry | pos x | pos y | scale x | scale y | cell w | cell h | bg x | ? | cursor x | cursor y | cursor size |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 (720p) | 1185 | 54 | 30.4 | 30.4 | 43.6 | 33.2 | 1125 | 84 | 1070 | 656 | 8 |
| 1 | 637 | 45 | 21 | 21 | 28 | 21.8 | 572 | 16 | 558 | 425 | 4 |
| 2 | 656 | 39 | 18 | 21 | 24 | 21.8 | 595 | 16 | 582 | 418 | 4 |

(Last three are converted to ints; the ▼ page cursor at `0xb2fd4` uses them.) Screen space is 1280x720.
The defaults initialiser `0xb06b0` sets other values (x 1214, y 38, cell 46x35, scale 32, orientation 0), but they are
overwritten per message from the table: patching them had no effect.
The orientation global has one setter, `0xb1454` (`stw r4, 0(r9)`), reachable only through its descriptor at
`0x698c08`; nothing references that descriptor directly (probably a script command table). Sibling setters follow it
(`0xb146c` scale; the cell-size store is at `0xb1490`; position at `0xb1110`).

## Patched EBOOT (`tools/build_eboot.py` -> `build/EBOOT.elf`)
The first proof used an RPCS3 patch (`patches/rpcs3/BCJS30010_patch.yml`: `0xb3294` -> `li r0,1`, table x/y, cell
width 20; RPCS3 logged `PAT: Applied patch ... (<- 4)`). It is superseded by a patched ELF, which RPCS3 boots directly
as `USRDIR/EBOOT.BIN` (it loads plain ELFs; new PPU hash `PPU-0701...` for the first build, so the RPCS3 patch no
longer applies) and which can later be signed for real hardware. The build:
- `0xb3294` `lwz r0,0(r9)` -> `li r0,3`: dialogue orientation 3 = horizontal (the renderer only tests != 0) +
  proportional (the new code acts only on 3, so every other text keeps fixed cells; the name-entry grid needs them).
- Layout table entry 0: x 80, y 520 (cell size unchanged: Japanese glyphs keep 43.6 px).
- **Code cave**: the file has a zero gap after code segment 1 (`0x668a80`-`0x670000`, file offset = vaddr - 0x10000,
  nothing else there). New code at `0x668b00`, metrics table at `0x668c00`; program header 0's `p_filesz`/`p_memsz`
  are extended to `0x659070` so the loader (and RPCS3's PPU analyser) cover it. (Since 19 Nov: code at `0x668a80`,
  a second table for menus, sizes extended to the end of that table: see "Menus" below.)
- `0xb005c` `fmr f1,f30` -> `bl pre`: x to draw at = pen x - left ink offset x scale.
- `0xb0130` `fadds f30,f30,f27` -> `bl post`: pen x += (ink width + 3 px gap) x scale; glyphs not in the table use
  the old fixed advance.
- Table: 142 entries of (left/32, advance/32) floats for glyphs 0-127 and 1587-1600 (entries 128-141), measured from
  `bn3font.fnt` (ink = alpha > 48); space = 9 px; advance -1.0 = not proportional. Proportional: space, ， ． ： ；
  ？ ！ ／ ‘ ’ ＋ － % # & * @, digits, A-Z, a-z, 1587-1600. The vertical-form punctuation (1, 2, 13, 14, 16, 18,
  21-28) is left alone: horizontal mode remaps it at draw time (`0xa32f0`, a from/to list filled at run time).
- Gotcha met while writing the cave: `addi rD, r0, x` reads the constant 0, not r0 (it disassembles as `li`).
  `build_eboot.py` refuses `li` and `(r0)` in the cave, checks every patched word's original value, and checks
  the cave area is empty.
Result (`work/screens/14_proportional_dialogue.png`, `15_proportional_zoom.png`): "Yes, a girl! / Hina." and
"Call her Hi" (the page after ▼) are cleanly proportional; Japanese lines still read correctly (horizontal, fixed
cells); the name-entry grid is unchanged (`16_nameentry_with_patched_eboot.png`).
Install for testing: copy `build/EBOOT.elf` over `USRDIR/EBOOT.BIN` in the RPCS3 working copy (keep
`EBOOT.BIN.orig`). The first boot of a new build spends ~40 s compiling before the autosave notice.

## Menus: which draw call draws what, and a narrow proportional opt-in (19 Nov 2026)
**Probe.** The 18 `li r7, 1` sites before draw-text (`0xb2030`) calls (`build_eboot.ORIENT_SITES`; each checked to
reach its call with r7 untouched) were switched to `li r7, 0` (vertical, a visible marker) in five builds, site i
in build b iff bit b of i+1 is set (`build_eboot.py --orient`: title-menu settings, the
title flow, the belongings screen with a description). Result (`work/screens/34_*`, `35_*`):
| screen text | vertical in builds | site |
|---|---|---|
| belongings item description | 0, 1 | `0x1ed024` |
| class grid (何組ですか？ A1…I9) | 0, 4 | `0x313a74` |
| name-entry kana grid | 1, 4 | `0x3143d8` |
| settings list and title, item title/names, title-flow prompts, confirm/subtitle choices, button legends | never | not drawn by any of these sites |
So of the live-proven menu texts only the item description goes through an opt-in-able draw-text call; the
others draw elsewhere (candidates: the 25 one-glyph `0xb2950` callers, `0x1f22a4`…`0x2486ac`; not probed yet).
**Orientation 4 (menu Latin).** Mode 3 would change Japanese: 33 of the 83 Japanese descriptions use 、。ー…？！,
digits or ｘ, which mode 3 draws narrow. The cave now selects a table by orientation: 3 = the dialogue table, 4 = a
menu table (`TABLE4`, `metrics4`) in which only Latin letters and the ASCII-like punctuation Japanese descriptions
do not use (， ． ： ； ／ ‘ ’ ＋ － % # & * @) are proportional, plus glyph **1834** (one of 215 empty glyphs from
1834 on, used by no text) as the English space (`script.MENU_SPACE`; `encode_menu` writes it for proportional
lists). The full-width space, ？！, digits and 、。ー… keep their cells. Layout: cave `0x668a80`-`0x668b84`, table 3
`0x668c00`, table 4 `0x669080`-`0x6694f8`, relocated EBOOT strings from `0x669500` (`eboot_strings.STR_BASE`).
`build_eboot.MENU_PROPORTIONAL = [0x1ed024]` (`li r7, 4`); the grid sites are never opted in.
**Live proof** (RPCS3, originals restored after each run, no `.orig` left):
- Japanese files + mode-4 EBOOT (`j4`): the Japanese description region is pixel-identical to the baseline (max
  difference 0); the class and kana grids, settings, confirm and subtitle screens differ only in the animated
  cursor and grass (`work/screens/33_*`, `36_*`, `37_*`).
- English `item:5:21` "My cool cardboard box! / I slide faster than / anyone. Whoosh!" (`e4`): proportional, inside
  the box; the widest line, 13.3 units of `script.prop_cells`, fits (`work/screens/32_*`). So
  `script.PROPORTIONAL_MENUS = {"item:5": 13}` (capacity per line, 3 lines); check measures item:5 in those units.
- Not opted in, and why: item names/title, settings, title-flow prompts and legends are not drawn through these
  sites (probe above); bottle caps / glass ornaments (`item:6`, `item:7`) share the same description box + count-badge
  layout (live-checked 25 Nov on `SAVE15`: `live_bag_caps3.png`, `live_bag_glass.png`). Note: items with a left count
  badge (`[N個]`/`[N匹]`) shift the description right, reducing clean width from `13.0` to **`11.3` `prop_cells`**
  (`live_bag_item1.png` vs `live_bag_caps2.png` / `live_v2_milk3.png`).

## Choice panel (`0xae89c`–`0xaf600`, 25 Nov 2026)
The previously noted vertical `0xb2030` callers at `0xae9f4`/`0xaeb30` are the **choice panel** class (`0xae448`–`0xaf600`):
- `0x100a43f0` holds 16 layout entries of 20 bytes (`>hhhhhhhhbbbb`: `box_x, box_y, box_w, box_h, text_x, text_y,
  cell_w, cell_h, n_options, default_idx, cur_col, cur_row`). Event choices use indices `0, 1, 5, 7, 9..15` (`[1]` =
  EBOOT `はい|いいえ` at `0x100a4530`, ptr `0x6772c4`, shifted by `0xaf538` to `(550, 200)`; `[5]` = `0x2ad45c`;
  `[9..15]` = event script opcode `0x2a1a70`). Submenu dialogs (`2, 3, 4, 6, 8`) also draw a vertical Japanese prompt
  title (`0x10(r31)` via `0xaed2c`).
- `build_eboot.py` adds `CHOICE_CAVE` at `0x669500` and patches five
  sites (`0xae9c4`, `0xaeb00`, `0xaecb8`, `0xaf240`, `0xaf24c`) plus `CHOICE_LAYOUT_PATCHES` for `CHOICE_HORIZ_MASK =
  0xfea3` (leaving submenu indices `2, 3, 4, 6, 8` vertical): orientation `3` (horizontal + proportional), centered
  `704 px` boxes (`text_x = box_x + 104`, `572 px` inner width at scale `32.0`, `cell_h = 54`; `264 px` for `[1]`),
  right-pointing hand cursor (`r4 = 0`, `x = text_x + off_x + bounce - 82`, `y = text_y + off_y + sel * cell_h - 6`),
  and Up/Down (`0x13`/`0x11`) D-pad navigation. Live-proven in RPCS3 (`RUNTIME.md`).

## Single-line wrapper `0xb24d4`, insect cave, and submenu cursor clearance (26 Nov 2026)
- **Orientation-4 digits & `?!`:** `MENU_GLYPHS` now includes `8, 9, 52..61` (`？`, `！`, `０`–`９`) so digits and `!/ ?` in
  opted-in menu descriptions (`MENU_PROPORTIONAL = [0x1ed024, 0x1ee6a0]`, item and fish/lure descriptions) advance
  proportionally (`20 years!`, `easy to spot!`) while `　 、 ー ぁ` stay fixed.
- **Single-line menu wrapper `0xb24d4` (`LINE_PROPORTIONAL`):** `0xb24d4` takes orientation in `r8` (`li r8, 1` ->
  `li r8, 4` across 39 call sites): Clothes (`0x1f6a40`–`0x1f6bd4`), Fishing Gear headers and species names
  (`0x1ee394`–`0x1ee534`), insect UI strings (`MusiName`, `NickNameA/B`, `MusiData:4`), and all 11 `onmem:Button`
  legend sites (`0x1ed4e4`, `0x1ee7a4`–`0x1ee994`, `0x21d4c0`–`0x21d514`, `0x246e60`, `0x2489b0`–`0x248a54`).
- **`TABLE4_PX`, `INSECT_CAVE`, and `MUSI_BUF`:**
  - `TABLE4_PX` (`0x669600`, `u8[143]`): integer 32-px advances (`34` for fixed cells) matching `TABLE4`.
  - `INSECT_CAVE` (`0x669690`–`0x669788`; `eboot_strings.STR_BASE` moved to `0x669900`): `prop_len4` sums `TABLE4_PX`
    and returns `(px + 31) // 34` (exact identity on fixed cells, ceiling-like on Latin) across 15 `0xafd78` sites plus
    `musiname_end` (`0xad868`/`0xad8b4`), `nick_clamp` (`0x1fb958`), and `li r28, 68` at `0x1fae7c` (centers >11-cell
    `CBookProc` names on the Specimen Box notepad).
  - Dropping `addi r29, r29, -1` (`nop` at `0x20a67c` in `CInsectLoupe`/`CBookProc` and `0x2413b0` in `CJumbo`/`CSumo`)
    prevents the right-aligned nickname number sprite (`0xac588`) from overlapping `NickNameB` (`(AKA: Black Magnum 1)`,
    `live_v_magnum_fix.png`).
  - `MUSI_BUF` (`0x1022cf00`, 256-byte `.bss` buffer extending segment 3 `p_memsz` from `0x18cef8` to `0x18d000`)
    replaces the 14-halfword stack buffers in all six `0xad7ac` callers (`musibuf_27/23/29/18/31` at `0x20a970`,
    `0x226618`, `0x240844`, `0x242b0c`, `0x242c98`, `0x246b48`), fixing >13-character truncation/overflow in
    `CInsectList`.
- **Submenu cursor clearance (`FLOAT_PATCHES`):** shifting list `x` right by `+12 px` on `CSubmenuFish` (`0x6803b4`:
  `310 -> 322`, `0x6803e0`: `376 -> 388`) and `CSubmenuClothes` (`0x1001f218`/`0x1001f220`: `244 -> 256`) gives clean
  gap past the pointing-hand fingertip (`live_v_clothes1..2.png`, `live_v_fish_menu..2.png`, `live_v_catch0..2.png`).

## All 16 choice layouts, scrollable topic menus, and proportional Bag / Settings / Cage sites (26 Nov 2026, night)
- **All 16 choice panel layouts (`CHOICE_HORIZ_MASK = 0xffff`):** extended `CHOICE_LAYOUT_PATCHES` and `CHOICE_CAVE` to cover
  submenu/field/diary/fishing indices `2, 3, 4, 6, 8` (`_CHT2` titled 2-option box, `_CHR2` right-side field catch box,
  `_CHH2` inline-header box for `[8]` `evsys.bin`), added `choice_title_x` (`box_x + 48`), `choice_title_y` (`box_y + 30`),
  and `0xaee6c` `li r8, 3` so `0xaed2c` header titles render horizontally & proportionally above the options, and added
  `cur_col` (`0x12(r11)`) to `choice_cursor` so `[8]` (`Stop fishing?|Yes|No`, `cur_col = 1`) places the hand on rows 1–2.
  `TABLE4_PX` moved to `0x669640`, `INSECT_CAVE` to `0x6696d0` (`STR_BASE` unchanged at `0x669900`).
- **Tweezers sort & cage multi-line sites (`MENU_PROPORTIONAL`):** opted in `0x217430, 0x217658, 0x217aec, 0x217b50,
  0x217dd0, 0x217e34, 0x21b7d0, 0x21b898, 0x224c54` (`li r7, 4`), plus `0x2aa580, 0x2aa648` (`li r8, 3`) for the 24/25-option
  scrollable topic menu (`0x2aa480`).
- **Bag (`CItemProc`), Settings (`CConfigProc`), and Bug Cage (`CCageProc`) single-line sites (`LINE_PROPORTIONAL`):**
  added `0x1ecef8, 0x1ed1a0` (`Bag` title + 108 item names), `0x1f2138, 0x1f21bc, 0x1f23ec, 0x1f2484, 0x1f2528, 0x1f25cc,
  0x1f2670, 0x1f2714, 0x1f27b8, 0x1f285c` (`Config` title + 7 setting names + `Change`/`Back`), and `0x22f294, 0x22f488,
  0x22f530` (`□ View` legend inside Bug Cage), with `MENU_SPACE` (`1834`) enabled on `item:3`, `item:4`, and `settings`
  (`live_spr2_cfg.png`, `live_spr_cage_in.png`).

## Horizontal ASCII punctuation, `nameentry` / `OukanDraw` / `map_fishing` opt-in, and Haiku subsystem (27 Nov 2026)
- **Horizontal-safe ASCII punctuation (`poke.py`, `build_eboot.py`):** added ASCII `+`, `%`, `#`, `&`, `*`, `@` plus horizontal-only `~` (`1590`), `(` (`1592`), and `)` (`1593`) to `poke.ASCII_MAP` and `build_eboot.MENU_GLYPHS` (`metrics4`), avoiding vertical-form bracket glyphs (`13`/`14`) that `0xa32f0` remaps differently between vertical and horizontal callers (`live_s15_12_zukan_next3.png`, haiku/fishing strings).
- **`OukanDraw`, `map_fishing`, and `title/nameentry` proportional opt-in:**
  - `OukanDraw` (`0x295a48` in `MENU_PROPORTIONAL` + `0x2957bc`–`0x295dac` in `LINE_PROPORTIONAL`): crown/achievement award overlay strings.
  - `map_fishing.cpp` (`0x2c5310`–`0x2c5d18` in `LINE_PROPORTIONAL`): field fishing HUD fish/rig labels.
  - `title/nameentry` (`20` single-line sites `0x313440`–`0x3148d0` in `LINE_PROPORTIONAL`, leaving the class and character grid calls `0x313a74` and `0x3143d8` fixed-cell): renders `Sign in diary`, `Class?`, `Name?`, `Class & Name`, `Is it OK?`, `Which name for subtitles?`, and `× OK  ○ Cancel` / `○ Back` proportionally (`live_s4_01_menu.png`, `live_s4_03_load_list.png`, `live_s2_04_confirm_class_and_name.png`, `live_s2_05_subtitles.png`).
- **Haiku composition & Memories haiku viewer (`CEvHaikuLayout`, `CEvHaikuWindowCompose`, `CSubmenuMemory`):**
  - `CEvHaikuLayout::DrawMsg` (`0x2d12bc`): switched from vertical to horizontal proportional rendering for in-event haiku composition and bus-driver poem reveals.
  - `CEvHaikuWindowCompose` (`0x10029b00`–`0x10029b34`): adjusted compose-window layout floats for horizontal 3-line verse slots.
  - `CSubmenuMemory` (`0x2064a0`, `0x2064d8`, `0x2064dc` + `mem_haiku_y` in `INSECT_CAVE`): switched the Memories haiku album viewer from vertical columns (`r7 = 0` previously noted at `0x2064b4`/`0x206504`) to horizontal proportional rows with vertical line-step `mem_haiku_y`.

## Remaining future-hardware / optional items
1. **SD layouts** (layout table entries 1 and 2 at `0x100a4584`) if 480p output is targeted in addition to 720p.
2. **Real PS3 hardware:** sign `build/EBOOT.elf` as a fake-signed SELF (`scetool` / `make_fself`) for CFW/HEN consoles, or ship the binary patch against the user's own decrypted `BCJS30010` disc `EBOOT.BIN`.
3. **Optional kerning / 3D stage atlases / `.pam` movie subtitles:** proportional advances use fixed `3 px` inter-glyph gap + `9 px` space (no pair kerning); 3D background sign atlases (`COVERAGE.md`) and `.pam` opening/ending credit videos remain separate optional scope.
