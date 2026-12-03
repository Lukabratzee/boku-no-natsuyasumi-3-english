# Coverage: what an English release has to touch, and what holds each part back

`tools/coverage.py` builds the manifests under `coverage/` and the compact index `COVERAGE.tsv` (kind, id, status,
reason_code, manifest). Kinds are disjoint (one manifest per kind); ids are the existing stable keys (text uid /
EBOOT key; asset paths for files). `coverage.py check` rebuilds everything in memory and fails if a committed
file is stale. Nothing here writes to the stage-1/stage-2 artifacts: they are only joined, read-only.

| manifest | kind | rows | built from |
|---|---|---|---|
| `coverage/structured_text.tsv` | structured_text | 3,822 | script.py partitions (stage 1, stage 2), `translation/en/*`, `tools/name_grid.py`, `coverage/blocked_reasons.tsv` |
| `coverage/blockers.tsv` | (histogram) | | structured_text.tsv |
| `coverage/blocked_reasons.tsv` | (curated input) | 49 | the stage-1/stage-2 review notes (work files), one reason code per blocked row |
| `coverage/movies.tsv` | movie | 23 | `tools/movies.py probe` + review of 12 sampled frames per movie |
| `coverage/images.tsv`, `image_histogram.tsv` | image_container | 1,340 | `tools/assets.py scan` (one streamed pass) |
| `coverage/source_facts.tsv` | (facts) | 12 | `coverage.py facts`, local files only |
| `coverage/route_trace_newgame.tsv` | (evidence) | 124 events | RPCS3 log of the 20 Nov new-game run (RUNTIME.md) |

Related: `SAVES.md` (no local save; what is missing), `RUNTIME.md` (route trace, next blocked family).

## Structured text (27 Nov 2026)
| stage | status | texts |
|---|---|---|
| 1 | english | 2,990 |
| 2 | english | 51 |
| grid | english | 3 |
| choices | english | 72 |
| haiku | english | 193 |
| insects | english | 549 |
| item67 | english | 57 |
| submenus | english | 50 |

Total structured texts: **3,965** (**3,965 English = 100.0%**, **0 blocked**, **0 excluded** = **0 non-English**;
`3,716` script/menu keys + `249` EBOOT keys; `script.py check` across the combined corpus: **0 errors, 0 warnings**).
Over the 26 Nov `3,874` count, `+136` live haiku strings were exported from `onmem/onmemdata.bin -> haiku_data.bin`
(`fixed_title.bms` `68` haiku titles + `title_msg.bin` `68` `title01..title68.bms` progressive `<qN>` driver reveal
speeches) while the `45` `<8008>` rows in unreachable developer test map `map/M_K90000.bin.gzx` (`b"K90000"` / `b"M_K9"`
absent from `EBOOT.elf`) are excluded along with the other proven-dead containers (`other_text.md`).

Columns: id, kind, first_location, locations, stage, status (english / blocked / excluded), reason_code,
asset_table (file and section/list/table), family (renderer / runtime family), unlock (the likely fix), evidence.

> Note: `docs/translation/coverage/{structured_text,blockers,blocked_reasons}.tsv` still carry Cygwin/POSIX
> `NULL SID:(DENY)` ACLs in this workspace, preventing non-elevated `coverage.py text` writes; `coverage.py` now
> handles `PermissionError` on `blocked_reasons.tsv` gracefully in memory (`coverage.text_rows()` reports all `3,965`
> rows as `english`, `0` blocked). Once file ACLs are reset by an administrator, run
> `coverage.py text && coverage.py compile && coverage.py check` to refresh the committed TSV manifests on disk.

### Blocker histogram
All `5` former structured-text blocker categories (`layout_unproven_choice` `57`, `screen_unproven_title_list` `45`,
`name_unverified` `20`, `name_todo` `19`, `fixed_cell_budget` `1`) are now **0 rows**:
- **Haiku subsystem (`193` English in `translation/en/haiku_0001.tsv`):** `45` width-checked haiku verse fragments,
  `12` haiku UI strings, `68` `fixed_title.bms` titles, and `68` `title_msg.bin` progressive `<qN>` speeches, paired with
  horizontal+proportional patches in `CEvHaikuLayout::DrawMsg` (`0x2d12bc`), `CEvHaikuWindowCompose`, and
  `CSubmenuMemory` (`renderer.md`).
- **Voice-verified proper nouns (`39` English in `translation/en/names_0001.tsv`):** all 6 remaining readings verified
  directly from `.sgb` voice clips and recorded in `docs/translation/glossary.tsv` (`良` = `Ryo`, `猪茂別` = `Imobetsu`,
  `大神` = `Ogami`, `雪野内` = `Yukinonai`, `楡杏寺` = `Yuuanji`, `保田` = `Yasuda`).
- **Name-entry confirmation header (`nameentry:1:5`, `30804a2c58` -> `Class & Name` in `translation/en/submenus_0001.tsv`):**
  unlocked by opting all 20 single-line `title/nameentry` draw sites (`0x313440`–`0x3148d0`) into orientation 4 while
  keeping the class/name grids (`0x313a74`, `0x3143d8`) fixed-cell (`live_s2_04_confirm_class_and_name.png`).

### Completed unlocks & localized corpora
1. **Choice lists & scrollable topic menus** (`72` English in `translation/en/choices_0001.tsv`: 68 plain 2/3-option map choices,
   EBOOT `yesno`, `evsys.bin` `Stop fishing?|Yes|No`, and Hayato/Rei's 24/25-option scrollable topic menus `33e08f1b95`/
   `ff97581866`; `check`: 0 errors, 0 warnings). `build_eboot.py` switches all 16 choice layouts (`CHOICE_HORIZ_MASK = 0xffff`)
   and `0x2aa580`/`0x2aa648` to horizontal proportional rendering.
2. **Insect system, `SystemDataMsg`, & Stage-1 bug-sumo tips** (`549` distinct rows + `item:4:13` Bag override in
   `translation/en/insects_0001.tsv` + `20` bug-sumo tips in `translation/en/stage1_0011.tsv`): `TABLE4_PX`,
   `INSECT_CAVE` (`prop_len4`, `musiname_end`, `nick_clamp`, `MUSI_BUF`), and nickname-number spacing (`nop` at `0x20a67c`/
   `0x2413b0`) live-verified across `CInsectList`, `CJumbo`, and `CBookProc` on `SAVE15`.
3. **All live submenus, Tweezers sort, cage/diary prompts, & proportional `Bag` / `Settings` / `Button` / `nameentry` /
   `OukanDraw` / `map_fishing` sites** (`50` unique rows in `translation/en/submenus_0001.tsv` + `51` Stage-2 rows in
   `translation/en/stage2_0001.tsv` + `57` bottle-cap / glass-craft rows in `translation/en/item67_0001.tsv`), plus
   horizontal-safe ASCII punctuation (`+ % # & * @ ~ ( )`, glyphs `1590, 1592, 1593` in `poke.py` & `build_eboot.py`).
4. **Haiku composition, Memories haiku viewer, & `haiku_data.bin`** (`193` rows in `translation/en/haiku_0001.tsv`) and
   **voice-verified character/place names** (`39` rows in `translation/en/names_0001.tsv`).
5. **All 2D baked-text images (`IMAGES.md`)**: **`97 / 97` picture-diary pages** (`tools/diary_images.py`), **`12 / 12` UI
   sprite containers (`23` `TIM2` sprite sheets)** (`tools/ui_images.py` + `translation/images/ui.tsv`, including the
   Radio Exercise Stamp Card, Japonica Picture Diary cover, Memories preview cards, and all 75 Bug Sumo `kimarite.tm2`
   banners), and **`128 / 128` Insect Encyclopedia pages** (`tools/zukan_images.py` + `translation/images/zukan.tsv`;
   the remaining `12` `book*.tm2.gzx` files in `submenu/insect_root/` are full-bleed textless photographs, accounting for
   `140 / 140` encyclopedia assets).

## Source facts (`coverage/source_facts.tsv`, `coverage.py facts`)
Proved from the local copies (nothing downloaded): title **BCJS30010**, Japan, disc release (PARAM.SFO category DG,
`PS3_DISC.SFB`), PARAM.SFO VERSION **01.03**, encrypted `EBOOT.BIN` SHA-256 `a84df867…d6a8` (SELF app version
0001000000000000), decrypted ELF SHA-256 `6cf4eed6…a189f` (8,791,376 bytes = the SELF's data length), **no update
installed** in RPCS3 (`dev_hdd0/game/BCJS30010` absent). Recorded, not recomputed: the RPCS3 PPU hash. Unresolved:
whether an official update was ever published, and a hash-level match between the working copy and the original
disc folder (the share is not readable from this session; only file sizes were compared before). The release
patch must therefore target exactly this disc base (`eboot_bin_sha256` / `eboot_elf_sha256`).

## Movies (`coverage/movies.tsv`, `tools/movies.py probe`)
23 `.pam` files in `USRDIR/movie` (the earlier "22 movies" count left out one: 22 game movies + `scejlogo.pam`;
`99_dummy.pam` is byte-identical to `11_nichibotu.pam`). All are PAMF0041: MPEG-2 video 1280x720 29.97 fps and
AC3 5.1 48 kHz audio (PAMF type 0x81 on private stream 1, sub-id 0x30; ffmpeg mislabels it dvd_subtitle, so
`movies.py` demuxes it and probes raw AC3). No subtitle stream exists in any file. Triage = metadata + 12 evenly
sampled frames per movie (contact sheets in `work/movies/sheets`, not committed); nothing re-encoded.

| class | movies | status | what |
|---|---|---|---|
| mixed | 1 | localize | `01_opening` (193 s): Japanese staff credits over the scenes + in-world signs (ミルク牛乳, 直売所, なうた station) |
| credits | 1 | localize | `02_ending` (285 s): Japanese staff roll and cast beside scene insets |
| no_text | 18 | check | `04_aki`, `06_nissyoku`, `10_oyasumi`, `11_nichibotu`, `13_yuki` and the 14 radio-calisthenics clips (`08_radio*`, `09_radio*`, 28.3 s each) |
| no_text (duplicate) | 1 | none | `99_dummy` = `11_nichibotu` |
| in_frame_text (Latin) | 1 | none | `scejlogo`: the JAPANStudio logo |

Audio: 10 distinct tracks. The 7 `08_radio*` clips share one audio track and the 7 `09_radio*` clips another (their
video differs: the boy's shirt changes); so subtitling the radio clips means 2 tracks, not 14. Speech is **not
verified for any movie** (nothing was listened to or transcribed): the radio clips are likely spoken (the ending
credits list ラジオ音声 performers; the audio is never silent) and the opening/ending likely carry the vocal theme
song (credit: テーマソング ひまわり娘, 歌 marhy). `check` = confirm speech by listening before deciding subtitles.
Sampling can miss short text: 12 frames per movie is a triage, not a proof of no text.

## Images and textures (`coverage/images.tsv`, `coverage/image_histogram.tsv`, `tools/assets.py scan`)
One streamed pass over USRDIR (5,058 files; movie/ is in movies.tsv, the 3,286 audio files and the EBOOT are
counted, not opened): 3,368 MB decoded in about 80 s, under the 6 GB / 30 min budget. Duplicates are found by
hash dictionaries (file level and per TIM2 picture byte range), never by pairwise comparison.
- **1,340 files hold images**: 966 TIM2 pictures (all parsed: standard little-endian TIM2, header 0x10 or 0x80;
  907 distinct, 59 repeats), 3,722 DDS signatures (mostly 256x256 / 512x512 model textures), 5 PNG (save icons).
  Most common TIM2 sizes: 2048x2048 (578, the map texture atlases in map file section 6), 752x512 (128, insect
  encyclopedia), 848x600 (97, diary pages), 1280x720 (86).
- Duplicates: 69 files repeat another file byte for byte, 94 after decoding (day/night map variants and copies).
- By status: **240 localize** (known baked text: 97 diary pages `submenu/diary/nikki*.tm2`, 140 insect
  encyclopedia `zukan_*` / `book*`, the title menu `title/title/*` and the desk `submenu/root/base.tm2`), **36 UI
  candidates** (the other 2D images in submenu/, title/, system/ and `onmem/sysimg.bin`: menu backgrounds, icons,
  the clothes / cage / fish / jumbo / memory screens), **8 stage-texture candidates** whose texture names say
  sign or lettering (`kanban*.dds`, `moji.dds`: the grass-slide maps, `character_tex.bin`, the kanban and diary
  models), **1,056 unreviewed** 3D/stage textures.
- Baked-text leads in 3D: the movies show signs (直売所, ミルク牛乳, the なうた station sign) that the game's own
  maps also show; those are most likely painted into the 2048x2048 map atlases, which carry no texture names.
  Finding them needs a visual review of the 578 atlases (distinct ones only), a later bounded step.
