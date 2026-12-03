# Image-rendered text

The coverage census identifies 240 known baked-text files: 97 picture-diary pages, 140 insect-encyclopedia
pages, the title art and the submenu desk. These are a separate localization corpus from the 3,822 structured
text rows.

## Safe TIM2 workflow

`tools/tim2.py` supports the standalone indexed TIM2 v4 pictures used by the diary and insect encyclopedia:

```text
python tools/tim2.py export original.tm2.gzx page.png
# edit page.png without changing its dimensions
python tools/tim2.py import original.tm2.gzx page.png build/USRDIR/.../page.tm2.gzx
python tools/install.py --check
```

The importer preserves the original TIM2 header, dimensions and 256-colour RGBA palette. Pixels using new
colours are mapped to the nearest existing palette entry. `install.py` independently rejects a TIM2 build if its
layout, header or palette differs from the disc file. An unchanged exported PNG rebuilds to the exact original
compressed bytes.

Initial format proof (20 Nov 2026):

- `submenu/diary/nikki001.tm2.gzx`: 848x600, exported correctly and re-imported SHA-256-identical.
- `submenu/insect_root/zukan_001.tm2.gzx`: 752x512, exported correctly and re-imported SHA-256-identical.

## English pages

`translation/images/diary.tsv` is the reviewed source of truth for picture-diary translations.
`tools/diary_images.py` clears only the baked writing panel and small form labels, preserves the child's drawing,
clock faces and blue frame, lays out horizontal English in a handwriting-style font, then uses the guarded TIM2
importer. For reviewed illustration labels, `translation/images/diary_art.tsv` selects the original crayon ink by
colour and region, inpaints only those strokes, and draws the reviewed English label in a matching colour. The font
path is supplied with `--font` or `BN3_IMAGE_FONT`; no font file is redistributed.

- All 97 diary assets are **reviewed, visually inspected and build-verified**. Every guarded output passes
  `tim2.verify` against its untouched original. This includes 33 deterministic illustration-label redraws, the
  externally verified reading `未知` = Michi on pages 46-48, and dedicated full-page English layouts for the pasted
  encyclopedia pages 253-254. Live in-game proof still needs a later save.

Pages were reviewed in bounded batches: the prose was transcribed and translated with the full page visible, baked
illustration lettering was marked separately, and every accepted page was rendered and visually checked. Unsupported
name readings were rejected until external character references established them; in particular, 永井未知 is Nagai
Michi on pages 46-48. Pages 253-254 use dedicated layout code that preserves their illustrations and diary frame while
replacing the pasted Japanese reference text with reviewed English.

Progress: **97 / 97 diary pages**, **12 / 12 UI sprite containers (23 TIM2 sprite sheets)**, **128 / 128 insect-encyclopedia species pages (+ 12 textless `book*` photo pages = 140 / 140 `insect_root` assets)**.

## English UI sprite sheets (`tools/ui_images.py`, `translation/images/ui.tsv`, 26–27 Nov 2026)

Almost all 2D UI sprite sheets in `title/`, `submenu/`, `onmem/onmemdata.bin`, and `onmem/sysimg.bin` are **multi-CLUT 8-bit TIM2** (`image_type = 5`, `colors = K * 256`) whose extended header (`0x30..header_size`) holds a `BUV\0` sub-sprite table (`u32 count`, then `count` `<HHHHHH` records `(u, v, w, h, clut_index, tag)`), plus three 32-bit RGBA autosave banners (`image_type = 3`, `628x73`, 128-byte-padded `image_size`).

- **`tools/tim2.py` & `tools/install.py`:** extended `layout()`, `export_image()`, `import_image()`, and `verify()` to support single-CLUT 8-bit, `BUV\0` multi-CLUT 8-bit, and 32-bit RGBA TIM2 pictures. Untouched pixels keep their exact original indices; edited pixels in multi-CLUT sheets quantize strictly within each pixel's `BUV\0`-assigned 256-colour palette using premultiplied-alpha distance, keeping headers, `BUV\0` tables, and all palettes byte-identical. `install.py` verifies standalone `.tm2`, `.tm2.gzx`, `TIM2` sections inside `.bin.gzx`, `onmem/sysimg.bin`, and `onmemtex.tm2` inside `onmem/onmemdata.bin`, and `bn3idx.py` updates unique-name records even when 6 disc diary `.gzx` sizes differ from the original `bn3.idx`.
- **`tools/ui_images.py` (`translation/images/ui.tsv`, 12 containers / 23 TIM2 sheets):**
  1. `title/title/title.bin.gzx` sec 0 & `title/title/title_mrg.tm2.gzx`: `New Game` / `Continue` / `Memories` / `Settings` (green stroke + white core + halo) and transparent grass-knockout `North` pill + `Little Boku's Big Prairie` (`live_spr2_tmenu.png`, `live_s5_01_after_c1.png`).
  2. `onmem/onmemdata.bin -> onmemtex.tm2`: baseline-aligned `mm` (`ミリ` at `(396,92,432,128)`) and `cm` (`センチ` at `(888,48,944,84)`), `[VOICE]` badge, and all field HUD prompts (`* Reuse freely: at most 1 bug is used up per day *`, `Dive In`, `Take Out Rod`, `Cast Line`, `Catch & Rig`, `Stop`, `Spread Sugar Water`, `OK`, `Back`) (`live_spr_jumbo_mm.png`, `live_spr_spec_mm.png`).
  3. `submenu/root/base.tm2` & `onmem/sysimg.bin -> img_submenu_base.tm2`: Submenu Desk speech bubbles (`Settings`, `Bug Net`, `Bag`, `Tackle`, `Outfit`, `Bug Kit`, `Back`) (`live_spr_desk_ready.png`, `live_s15_08_desk_bag.png`).
  4. `onmem/sysimg.bin -> img_specimen_parts.tm2`, `submenu_icon.tm2`, `img_specimen_base.tm2`: all 13 Bug Kit & Specimen Box speech bubbles (`Jumbo Cage`, `Bug Cage`, `Release Bug`, `View List`, `Prev Page`, `Next Page`, `Erase Entry`, `Loupe`, `Syringe`, `Jar`, `Open Page`), `Sort` bubble, beetle wood `Pick` sign, and carved wood `Back` arrows (`live_spr_bugkit_top.png`, `live_s15_01_zukan_hover.png`, `live_s15_03_zukan_p2.png`, `live_s15_04_zukan_p3.png`).
  5. `submenu/fish/fish.bin.gzx` sec 0: Catch stat strip (`Max: [..] . [.] cm / Aug [..]` and `[..] caught  Avg: [..] . [.] cm`, preserving exact dynamic number slots), teal woven-mat rig labels (`Tight-line`, `Fly`, `Float`), and wood `Back` (`live_spr_fish_catch.png`, `live_spr_fish_rigs.png`).
  6. `onmem/sysimg.bin -> img_clothes_base.tm2`: all 10 small & large shirt/shoe labels on green woven mat (`Shoes On`, `Barefoot`, `Teddy Bear`, `Puppy`, `Fishy`, `Plain White`, `Battler 7`, `Jet Cider`, `Original`, `Shirtless`) + wood `Back` (`live_spr_clothes_shirts.png`).
  7. `onmem/sysimg.bin -> img_config_parts.tm2`: all 7 Settings option mats & selected strips on vignette-matched red woven mat (`Relaxed`/`Normal`/`Instant`, `Always On`/`With Net Only`/`Hidden`, `Voice + Subs`/`Voice Only`/`Subs Only`, `Large`/`Small`/`Mini`, `Crisp`/`Normal`/`Soft`, `Low`/`Normal`/`High`, `Normal`/`Midnight Mode`) + wood `Back` (`live_spr_settings_open.png`, `live_spr2_cfg.png`).
  8. `submenu/item/item.bin.gzx` sec 0 & sec 2: **Radio Exercise Stamp Card** (`BUV[0]` `Radio Exercise / Stamp Card` + `* Have a lively summer vacation! *`, preserving the attendance grid so red hanko stamps align cleanly: `live_s15_09_bag_stamp_card.png`), wood `Back`/`Use`/`Eat` signs (`live_s15_10_bag_milk_caramels.png`), cleaned count tags (`匹`/`枚`/`個`), 7 `Glass Craft:` headers, and all 50 bottle-cap country headers (`01. Japan`..`50. Republic of Chile`).
  9. `title/nameentry/nameentry.bin.gzx` sec 0: **Japonica Picture Diary cover** (`BUV[30]` `Illustrated Nature Series / Japonica Study Book`, `[Note] Picture Diary`, `4 th Grade  Class  Name` with pencil-slot alignment) + Name-Entry wood `Done` arrow (`live_s4_01_menu.png`, `live_s4_03_load_list.png`).
  10. `submenu/memory/img_memory_root.bin.gzx` & `okiniiri_top.bin.gzx` sec 0: Memories/Favorites wood `Back` arrows, plus the 3 Memories preview cards (`Ageha Cho 11 / Aug 10 86 mm` specimen card, mini Aug 1 diary spread, and glowing `Sweet breeze / at this house tonight, / Jingisukan! - Hiromi` haiku card).
  11. `onmem/sysimg.bin -> kimarite.tm2` & `img_sumo_00.tm2`: all **75 upright `64xH` Bug Sumo winning-move (`決まり手`) banners** (`FINISHER`, `HORN SPEAR`, `SCYTHE DROP`, `DUNG ROLL`, `RING OUT`, etc., with fused black strokes + cream fill) plus Bug Sumo & Trade bubbles/chalk/notebook valuation lines.
  12. `submenu/diary/diary_d.bin.gzx` & `diary_n.bin.gzx` (`diary_[dn].bin.gzx` sec 0–1) and `onmem/sysimg.bin -> now_system_save.tm2`, `system_save_k.tm2`, `system_save_m.tm2`: Diary bubbles (`Sleep`, `Next Page`, `Prev Page`) + `Su`..`Sa` weekday stamps, and the three 32-bit RGBA autosave banners.

## English Insect Encyclopedia (`tools/zukan_images.py`, `translation/images/zukan.tsv`, 27 Nov 2026)

`submenu/insect_root/` contains `140` `.tm2.gzx` textures: `12` `book*.tm2.gzx` full-bleed textless photographs (`0` Japanese glyphs, untouched) and **`128` `zukan_001..128.tm2.gzx` species spreads** (`752x512` single-CLUT 8-bit `TIM2`). Every species page has been inspected at 1:1 resolution, translated in `translation/images/zukan.tsv` with species names matched 1:1 to `onmem:MusiName:0..127`, and rebuilt through `tim2.import_image` + `tim2.verify`.

- **Three open-book spread layouts (`R` / `L` / `S`):**
  - **`R` (`87` pages):** left-page insect photograph(s) + page number; right-page vertical species strip along the outer margin, `Sci:` scientific name, order/family line above the curved divider rule, and 5–7 line English field note (`zukan_001`, `zukan_002`, `zukan_006`, `zukan_010`: `live_s15_01_zukan_hover.png`, `live_s15_02_zukan_p1.png`, `live_s15_11_zukan_next1.png`, `live_s15_12_zukan_next3.png`).
  - **`L` (`25` pages):** left-page outer species strip, `Sci:` header, order/family rule, and English field note; right-page full-height photograph.
  - **`S` (`16` pages):** right-page species strip, `Sci:` header (`#088` centered `Sci. Name`), order/family rule, and lower-right photograph, paired with a lower-left English field note (`zukan_013` `Sujiguro Shirocho`: `live_s15_13_zukan_next6.png`).
- **Preservation guarantees:** paper grain is sampled locally per region so only baked Japanese ink is cleared; colored corner category tabs, curved divider rules, scientific names, page numbers, and insect photographs remain untouched, and every rebuilt `.tm2.gzx` passes `install.py --check`.
