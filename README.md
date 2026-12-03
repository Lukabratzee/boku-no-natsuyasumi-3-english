# Boku no Natsuyasumi 3 (PS3, BCJS30010): English translation

An English translation of ぼくのなつやすみ3 北国篇 ～小さなボクの大草原～ (*My Summer Vacation 3: North Country
— Little Boku's Big Prairie*, SCE 2007, PS3, Japan only), built from the Japanese disc release 01.03 and played in
RPCS3.

**[Download the patch](../../releases)** · [apply it](#getting-the-patch) ·
[improve the translation](CONTRIBUTING.md) · [build it yourself](docs/BUILDING.md)

## Status (3 Dec 2026)
- **Text: 3,965 of 3,965 structured texts in English.** That covers event dialogue and narration, dinner calls, choices,
  haiku, insect names and data, items, menus, button legends, title flow and EBOOT system messages.
  `script.py check` reports 0 errors and 0 warnings.
- **Pictures:** 97 picture-diary pages, 128 insect-encyclopedia pages and 12 UI containers (title menu, desk,
  settings, HUD prompts, banners, and others) redrawn in English.
- **Display:** dialogue is horizontal at the lower left with proportional Latin and a dark outline for legibility.
  Menus, choices and insect screens use proportional Latin.
- **Verified live in RPCS3** on a new game and two mid-game saves (see `docs/BUILDING.md`, section 3).
- **Still Japanese, by choice or out of scope:**
  - the logo;
  - text baked into 3D textures (desk calendar, box labels);
  - the opening and ending credit movies;
  - save-list titles, which the game writes into each save.
- **Release patch:** implemented and clean-base round-trip verified (`docs/BUILDING.md` section 6). The patched
  RPCS3 copy still needs a final user play test. A signed EBOOT for real hardware is not yet tested.

Nothing from the game is distributed here. The release contains only xdelta differences, hashes and the patching
script; you need your own copy of the Japanese BCJS30010 disc.

## Getting the patch

The patch is on the project's **[Releases page](../../releases)**. It supports the Japanese disc release
**BCJS30010, version 01.03**, with no game update installed.

1. Extract your own disc to a folder containing `PS3_GAME/USRDIR/EBOOT.BIN`.
2. Decrypt that original EBOOT with a current RPCS3 build:
   `rpcs3.exe --headless --decrypt <game folder>/PS3_GAME/USRDIR/EBOOT.BIN`.
3. Download and extract the release ZIP, then put `xdelta3` beside `apply_release_patch.py` or on your `PATH`.
4. Check your files without changing them:
   `python apply_release_patch.py "<game folder>" --elf "<EBOOT.elf>" --check`.
5. Apply the patch with the same command without `--check`, then add or boot the game in RPCS3.

The script verifies every original before changing anything and keeps each one as `<file>.orig`. Run
`python apply_release_patch.py "<game folder>" --restore` to undo the patch. Real PS3 hardware needs a signed
EBOOT and is not supported by this release.

## Why this project exists

*Boku no Natsuyasumi 3* has a warmth and sense of place that deserve to be accessible beyond Japan. What began
as an attempt to understand its vertical text renderer grew into a complete translation, image-redrawing and
reverse-engineering project. It has been a genuine passion project: the goal was not simply to replace words, but
to make the game comfortable to play in English while preserving its Japanese setting, voices and character.

Publishing the tools and translation means other players can finally experience it, inspect how it works, and
help make the English better.

— Luke Clayton, December 2026

## Translation approach

This is a translation rather than a wholesale localization. Names, cultural details and the Japanese voices are
kept; English lines aim to preserve meaning, tone and character. The full structured script was decoded with scene
context, translated in batches against a shared glossary, reviewed row by row, checked automatically for control
codes and layout limits, rebuilt, and tested in game. The renderer was extended so English does not have to be cut
down merely to fit the original vertical layout.

The accepted English lives in `translation/en/` and `translation/images/`. The process and validation contract are
documented in [TRANSLATING.md](docs/TRANSLATING.md) and
[BATCH_CONTRACT.md](docs/translation/BATCH_CONTRACT.md).

## Build it
You need your own copy of the game and its EBOOT decrypted with RPCS3. Then run:
```
py -3.12 tools/build_all.py --install    # build, verify, install into the game copy
py -3.12 tools/install.py --restore      # back to the original files
```
Full instructions (inputs, hashes, every step, test, patch packaging): **[docs/BUILDING.md](docs/BUILDING.md)**.

## How it was done
1. **Recon:**
   - inventory the disc;
   - decode the font (`bn3font.fnt`: a 2048×2048 A8 texture, 1,833 glyphs of 32×32), label every glyph, and prove
     the text encoding (u16 glyph indices + `0x80xx` control codes);
   - decode the whole script to readable Japanese;
   - decrypt the EBOOT.

   (`docs/findings/text.md`)
2. **Renderer:** found the text renderer by static analysis (Capstone). Its control-code compares led to the text
   module at `0xaf9e0`–`0xb3340`. The renderer already had a horizontal mode. `tools/build_eboot.py` adds code and
   glyph-metric tables in a zero gap after code segment 1. This gives horizontal dialogue, proportional Latin
   (opt-in per draw site, so Japanese layouts and the name grid are unchanged), choice-panel layouts and insect-UI
   helpers. (`docs/findings/renderer.md`)
3. **Containers:**
   - mapped the map-file format so text can change length (`tools/mapfile.py`, `mapedit.py`);
   - mapped the named archives (`archive.py`), the `.bms` record lists, the EBOOT glyph tables and the EBOOT UTF-8
     strings (relocated and repointed when longer: `eboot_strings.py`);
   - mapped the game's file table, which must match the file sizes (`bn3idx.py`).

   (`docs/findings/script.md`, `other_text.md`)
4. **Pipeline:** `script.py` exports every text with a stable key (SHA-1 of the Japanese, plus optional
   per-location overrides), validates translations, imports them with wrapping and page checks, and rebuilds
   files. `install.py` verifies each output against its original before installing and restores the originals.
   (`docs/translation/BATCH_CONTRACT.md`)
5. **Translation:**
   - context-rich draft batches with row-by-row review against the Japanese;
   - a glossary (`docs/translation/glossary.tsv`);
   - names verified against the voice acting;
   - fixed-cell menus within measured cell budgets.

   (`docs/TRANSLATING.md`, `docs/translation/BATCH_CONTRACT.md`, `docs/translation/COVERAGE.md`)
6. **Pictures:** a lossless TIM2 exporter/importer (`tim2.py`) that keeps header and palette, and per-asset redraw
   scripts. (`docs/translation/IMAGES.md`)
7. **Live proof:** the complete build was checked in RPCS3 through boot, title flow, settings, a new game and two
   mid-game saves. Originals were restored after every test.

## Contributing

Corrections, better phrasing, technical fixes and documentation improvements are welcome. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. In particular, never commit game files,
decrypted executables, extracted Japanese assets or saves.

## Related projects and credit

- [jeapostrophe/boku-ps1](https://github.com/jeapostrophe/boku-ps1) — English translation of the PlayStation
  original and a model for publishing a complete, inspectable patch project.
- [HilltopWorks/BokuNoNatsuyasumi2](https://github.com/HilltopWorks/BokuNoNatsuyasumi2) — English translation of
  the PlayStation 2 sequel.
- [pleonex/Boku-no-Natsuyasumi](https://github.com/pleonex/Boku-no-Natsuyasumi) and
  [GriffithVIII/Boku-no-Natsuyasumi-ESP](https://github.com/GriffithVIII/Boku-no-Natsuyasumi-ESP) — format work
  and translation work on *Boku no Natsuyasumi Portable*.

## Licence

Tools, scripts and code patches are [MIT licensed](LICENSE). The English translation and translation notes are
available under [CC BY-SA 4.0](LICENSE-translation). *Boku no Natsuyasumi 3* is © Sony Interactive Entertainment;
this fan project is not affiliated with or endorsed by Sony or Millennium Kitchen and distributes no game data.

## Repository map
| path | what |
|---|---|
| `translation/en/*.tsv` | the English (key, English), 23 files, 3,965 rows |
| `translation/images/*.tsv` | picture translations (diary, encyclopedia, UI) |
| `translation/glyphs.tsv` | the font's glyph table |
| `tools/` | the toolchain (each tool's docstring says what it does). Entry point: `build_all.py` |
| `docs/BUILDING.md` | build, test and release-patch instructions |
| `docs/findings/` | technical findings: text encoding, renderer, script format, other text locations |
| `docs/translation/` | translation contract, glossary, coverage and image-localization notes |
| `docs/TRANSLATING.md` | how to review and improve the accepted English |

Not in the repository, and never committed: the game, its decrypted EBOOT, extracted Japanese text and graphics,
`work/`, `build/` and saves.
