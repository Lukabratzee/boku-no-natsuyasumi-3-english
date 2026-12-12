# Building the English translation, and making the release patch

How to turn this repository plus a legitimate copy of the game into the English build, check it, play it in RPCS3,
and package it as a patch that contains no game data. The project overview is in `../README.md`. Technical findings
are in `findings/`, and the translation process is in `translation/`.

## 1. Inputs (never committed)
| input | what | how to get it | check |
|---|---|---|---|
| Game copy | the extracted disc folder of **BCJS30010** (Japan, disc, PARAM.SFO VERSION 01.03, no update installed): `PS3_DISC.SFB`, `PS3_GAME/` | your own disc, dumped to a folder | `PS3_GAME/USRDIR/EBOOT.BIN` SHA-256 `a84df867d2c541c3…d6a8` |
| Decrypted EBOOT | the plain PPC64 ELF of that `EBOOT.BIN` | `rpcs3.exe --headless --decrypt <USRDIR>/EBOOT.BIN` (RPCS3 0.0.39+) | 8,791,376 bytes, SHA-256 `6cf4eed6…a189f` (`translation/COVERAGE.md`, "Source facts") |

Layout used by the tools (`tools/paths.py`): `extract/` = the game copy (`extract/PS3_GAME/USRDIR/...`) and
`work/` = a scratch folder holding `EBOOT.elf`. On Windows both are junctions to real folders
(`mklink /J extract <game copy>`, `mklink /J work <work folder>`); `BN3_EXTRACT` / `BN3_WORK` override them;
`py -3.12 tools/paths.py` prints what the tools will use.

Software: Python 3.12 with numpy, Pillow, capstone, pyelftools and keystone-engine. `tools/ui_images.py` draws
English UI labels with Windows fonts (Segoe UI Bold / Semibold, Segoe Print; `BN3_UI_FONT` overrides). Different
fonts give different image bytes, so build the release on the machine that made the reference build, or record the
font files. Every tool runs its own self-check first.

## 2. Build
```
py -3.12 tools/build_all.py              # build into build/ and verify; installs nothing
py -3.12 tools/build_all.py --install    # ... then install into the game copy (originals kept as <file>.orig)
py -3.12 tools/install.py --restore      # put every original back
```
`build_all.py` empties `build/` (unless `--keep-build`) and stops at the first failing step:

| # | step | tool | output |
|---|---|---|---|
| 1 | combine the 23 files `translation/en/*.tsv` (3,965 rows, one header; duplicate keys refused) | `build_all.py` | `work/all_en.tsv` |
| 2 | validate: tokens, page breaks, encodable glyphs, line/page widths, EBOOT printf fields; 0 errors required | `script.py check` | `work/all_en.tsv.report.tsv` |
| 3 | import event text (586 map files), dinner calls (`onmem/ozicall.bin` + its copy in `onmemdata.bin`), menu `.bms` lists, haiku data, title-flow records | `script.py import` | `build/USRDIR/map/`, `build/USRDIR/onmem/`, `submenu/`, `title/` |
| 4 | English name-entry grid (ABC / abc tabs, default name Boku) | `name_grid.py` | `build/USRDIR/title/nameentry/nameentry.bin.gzx` |
| 5 | patched EBOOT: code patches + EBOOT strings (204 in place, 28 relocated) | `build_eboot.py --strings` | `build/EBOOT.elf` |
| 6 | picture text: 97 picture-diary pages, 12 UI containers (23 TIM2 sheets), 128 encyclopedia pages | `diary_images.py`, `ui_images.py`, `zukan_images.py` | `build/USRDIR/submenu/...`, `onmem/...`, `title/...` |
| 7 | verify every output against its original (below) | `install.py --check` | listing only |

Result (27 Nov 2026): **661 files** (`EBOOT.elf` + 660 data files: 430 `.bin.gzx`, 226 `.tm2.gzx`, 3 `.bin`,
1 `.tm2`), about 450 MB, built in about 10 minutes. Installing also rewrites `index/bn3.idx`: the game sizes its
load buffers from that file table, and 654 file sizes change.

EBOOT options (passed through by `build_all.py`; both are optional):
- `--outline off`: plain white dialogue, as in the original. The default draws a dark outline (six passes) behind
  dialogue text. See section 5.
- `--page-wait 1.25`: timed dialogue pages stay up 1.25x as long (1.0 to 3.0, in steps of 0.25). Off by default.
  See section 5.

### What `install.py` verifies before copying
- EBOOT: a big-endian PPC64 ELF with every `build_eboot.py` code patch in place.
- `.gzx`: the gzip stream decompresses to the size in its 4-byte header.
- Standalone TIM2 pictures: dimensions, header and palette byte-identical to the original.
- Map files: they parse and keep the original's entries and item counts.
- `onmem/ozicall.bin` and `onmem/onmemdata.bin`: the same archive entries and item counts. Every `onmemdata`
  entry is identical except the ones the tools are allowed to change.
- `nameentry`: only the menu-record sections change, plus the exact name-grid output.
- After copying: the SHA-1 of each copy equals its build output.

`--restore` puts every `.orig` back and regenerates `bn3.idx`. A clean restore leaves `EBOOT.BIN` SHA-256
`a84df867…` and no `.orig` files.

## 3. Play / test in RPCS3
RPCS3 boots the plain patched ELF installed as `USRDIR/EBOOT.BIN`. Use no patch file and no signing. The first
boot of a new EBOOT compiles PPU code for about 40 s.
- Pad (default keyboard pad): Enter = Start, X = Cross (confirm), C = Circle (back), V = Triangle (desk/menu),
  Z = Square, Q / E = L1 / R1, arrows = D-pad, W/A/S/D = left stick.
- Live verification (27 Nov 2026): boot, title, Settings, new game / title flow, Memories, and two saves (Aug 2,
  Aug 16) through dialogue, desk, Bug Kit, cages, specimen box, bag and encyclopedia.
- Real PS3 hardware (CFW/HEN) needs `build/EBOOT.elf` signed as a fake-signed SELF (`scetool` / `make_fself`).
  This is untested.

## 4. What the build changes (where each part is documented)
| part | how | details |
|---|---|---|
| Dialogue | drawn horizontally at the lower left with proportional Latin (a new metrics table and code in a free gap of the ELF), English wrapped to 3-line pages | `findings/renderer.md`, `findings/script.md` |
| Event text, dinner calls | map files rebuilt at any text length (tables relocated) | `findings/script.md`, `tools/mapedit.py` |
| Menus | glyph-word records in `.bms` lists and EBOOT tables; 100+ draw sites switched to proportional Latin ("orientation 4") | `findings/other_text.md`, `findings/renderer.md` "Menus" |
| Choices | all 16 choice-panel layouts horizontal and proportional, with Up/Down input | `findings/renderer.md` |
| Insect UI | proportional cell counts, a larger name buffer, nickname layout | `build_eboot.py` `INSECT_CAVE` |
| System messages | 232 EBOOT UTF-8 strings in place or relocated and repointed | `tools/eboot_strings.py` |
| Pictures | TIM2 pages and sprite sheets redrawn in English (palette and header preserved) | `translation/IMAGES.md` |
| Not translated | the `ぼくのなつやすみ3` logo; 3D desk/box textures (calendar, box side labels); the two credit movies (`01_opening`, `02_ending`); save-list titles, which each save writes itself | `translation/COVERAGE.md` |

## 5. Display fixes and options added 27 Nov 2026 (`tools/build_eboot.py`, `tools/ui_images.py`)
- **Settings `NEW bug` showed as `N EW bug`.** `CConfigProc` draws settings record 2 (originally ＮＥＷ虫マーク)
  as three single glyphs with fixed advances tuned for full-width ＮＥＷ, then the rest from glyph 3. Three code
  patches (`0x1f22a4`, `0x1f2394`, `0x1f23b8`) skip the single-glyph draws and draw the whole record proportionally
  from its first glyph.
- **Bug Cage legend `□ View` was letter-spaced.** The `onmem:Button` legend site `0x209dd4` (`CInsectLoupe`) was
  missing from `LINE_PROPORTIONAL`.
- **Specimen-box card unit `mm` was a black smear.** The original digit and unit sprites in `onmemtex.tm2` are
  plain white with alpha and no outline, and the game tints them: white in lists, black on the card. The English
  `mm` / `cm` had a dark stroke that the black tint filled in. They are now drawn white with alpha only, like
  the digits.
- **Dialogue outline (default on).** The message window draws its text once (`0xb32b8` -> `0xb1e1c`), plain
  white with no shadow or box, so it is hard to read over bright scenes. `dlg_outline` (`DLG_CAVE` at
  `0x669900`, its pass table at `DLG_TAB` `0x669a20`) draws the text five times in black, offset by
  (±2, 0), (0, ±2) and (+2, +3) px, then the normal text on top. Seen live on the Aug 16 dinner scene.
  Words coloured with `<8008>` (3 dialogue lines) get an outline in their own colour.
- **Page wait (opt-in, not live-tested).** `0xb0a90` stores each page's wait (the `<pXX>` argument, in frames:
  `0xb0b10` counts up to it, then turns the page) at `0xb0afc`. With `--page-wait`, `page_wait` scales that value.
  It is off by default because event scenes are timed against voice and animation: a longer page could be cut off
  by the scene moving on. Test a few event scenes before turning it on for a release. The game has no message-speed
  setting of its own: settings `Time` (時間) is how fast in-game time passes.
- Relocated EBOOT strings now start at `0x669a80` (`eboot_strings.STR_BASE`, was `0x669900`) to make room.

## 6. Making the release patch
Goal: a patch that someone with their own copy can apply, containing **only the translation's changes, not game
data**.

Implemented by `tools/build_release_patch.py` and `tools/apply_release_patch.py`. Build the ZIP with:
```
py -3.12 tools/build_release_patch.py --xdelta <xdelta3>
```
The 27 Nov reference build produced 661 deltas plus the regenerated index manifest. On 3 Dec the packaged applier
was tested against a clean original-file fixture: all 662 base hashes passed, all 661 reconstructed files plus
`index/bn3.idx` matched the reference build byte-for-byte, and `--restore` returned all 662 base hashes with no
`.orig` files left behind. The leak scan found no copied 32-byte source-game slices. Live RPCS3 testing of the
package-staged game copy is the remaining release check.

**Defect in `v0.9.0-playtest`, fixed in `v0.9.1` (GitHub issue #1, 12 Dec).** On a Redump-verified disc, 656 of 662 files
verify but `submenu/diary/nikki066`, `067`, `068`, `069`, `074` and `077` fail with `not the original`. Cause: on
21 Nov (commit `3daea1c`, "gemini batch 5, 6 accepted") those six pages were written into the game copy without a
backup. Later installs kept the already-English files as `.orig`, so the package's base hashes and deltas for them
start from an English test page, not the disc. Evidence: those six `.orig` files are dated 21 Nov 15:15, are
reproduced byte-for-byte by `poke.pack` (the 91 other diary originals are not), and are smaller than the sizes in the
disc's `index/bn3.idx` and `work/disc_filelist.tsv`. All other 5,059 files match the disc's sizes. The original
fixture in the 3 Dec round trip was copied from the same game copy, so it could not catch this. Guards added:
`install.py` and `build_release_patch.py` now refuse any base whose size differs from the original `bn3.idx`
(`bn3idx.disc_size_ok`).

Fix (12 Dec, `v0.9.1`):
- Restored the game copy, then copied the six files from the original disc folder. A SHA-1 compare of
  all 5,065 files then showed the game copy byte-identical to the disc.
- Rebuilt: 661 files, `install.py --check` clean, 658 `bn3.idx` sizes. The six pages are now drawn over the
  Japanese originals, checked visually.
- `build_release_patch.py --version v0.9.1`: 661 deltas (7.4 MB), zip 6,480,109 bytes, SHA-256
  `12596de3e4fa899f35c9ba700991218248994acbb55b853f2c6567967006f4fb`. All 660 data files are reproduced
  byte-for-byte and the leak scan found 0 copied slices.
- Round trip with the fixture copied **straight from the disc folder**, and the package extracted from the zip:
  662/662 manifest base hashes match the disc; 661 files plus `bn3.idx` are byte-identical to `build/`; a re-apply
  works; `--restore` returns the disc's files with nothing left behind.
- Live in RPCS3 after applying the zip: boot, English title menu, save list, the Aug 15 save at breakfast with
  outlined English dialogue. Then `--restore`.


### Base and target
- Base: the game copy and decrypted EBOOT in section 1. Check their hashes first, because a patch made against any
  other base will not apply. The hashes of every original file the build touches can be listed from the game copy
  before installing (`install.py` keeps originals only as `.orig` during a test install).
- Target: the `build/` tree of a clean `build_all.py` run at a tagged commit, plus the regenerated `index/bn3.idx`.
  `install.py` writes `bn3.idx` into the game copy, and its rule is in `tools/bn3idx.py`.

### Why plain xdelta on the files is not enough
- **EBOOT:** a delta from the encrypted `EBOOT.BIN` to the patched ELF would contain the whole decrypted program.
  Make the EBOOT delta from the user's **decrypted** `EBOOT.elf` (SHA-256 `6cf4eed6…`) to `build/EBOOT.elf`. That
  delta holds only the patches, the caves, the tables and the strings. The user decrypts with RPCS3 first, and the
  result is installed as `USRDIR/EBOOT.BIN` (RPCS3), or fake-signed for hardware.
- **`.gzx` files (656 of 660 data files):** every rebuilt file is recompressed, so the compressed bytes differ from
  the first changed byte onward. A delta of the compressed files would carry most of each game file. Make the
  deltas on the **decompressed payloads** instead: `.gzx` = 4-byte little-endian size + gzip stream,
  `zlib.decompress(d[4:], 31)`. The applier recompresses each patched payload the way the build does:
  `tools/poke.py pack` (raw deflate, level 9, the original's gzip header, CRC32 and size trailer).
- **Recompression can differ between zlib builds** (e.g. zlib-ng). The patch therefore needs a manifest with the
  SHA-1 of each decompressed result, which is what must match. The applier must not assume the compressed bytes
  match. It then regenerates `index/bn3.idx` from the final file sizes (`tools/bn3idx.py`), because the game sizes
  its load buffers from that table.

### Recommended package
1. `manifest.tsv`: path, base SHA-1 (compressed original), base payload SHA-1, target payload SHA-1, and compressed
   or not.
2. One VCDIFF delta per file, base payload -> target payload: `xdelta3 -e -9 -s <base> <target> <delta>`. Use a
   delta for the EBOOT too, from the decrypted ELF.
3. An apply script, a small Python file built from `tools/poke.py` and `tools/bn3idx.py`. For each manifest row it:
   - verifies the base;
   - decompresses it;
   - runs `xdelta3 -d`;
   - verifies the target payload hash;
   - recompresses and writes the file;
   - backs up the original.
   Then it rewrites `bn3.idx`, and has a `--restore`.
4. Optional, for users without Python: a single `xdelta3` patch of an archive of the patched payloads is possible.
   It still needs the recompress and `bn3.idx` steps, so the script is the simpler route.
5. Before publishing:
   - apply the package to a fresh copy of the base;
   - compare every decompressed file with `build/`;
   - boot it in RPCS3;
   - run the section 3 checks;
   - check that no file in the package holds a long run of bytes copied from the game. The deltas should contain
     the English text, the redrawn picture regions and the EBOOT changes, and almost nothing else.

What is committed here: the English text (`translation/en/`), image translation tables (`translation/images/`),
glossary, tools and documents. The game copy, the decrypted EBOOT, `work/` and `build/` stay local
(`.gitignore`).
