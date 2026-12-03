# Text and font: findings (Boku no Natsuyasumi 3, PS3, BCJS30010)

Status 2026-11-17: font decoded and fully labelled; text format proven; the whole script decodes to readable Japanese
(`work/script_ja.tsv`); EBOOT decrypted. **Dialogue is drawn vertically (tategaki)** - see "Vertical text".

## Disc
- Extracted disc folder (PS3_GAME/USRDIR); data files are loose and readable. `USRDIR/EBOOT.BIN` is an encrypted SELF;
  decrypted with RPCS3 0.0.39 on the GPU PC (`rpcs3.exe --headless --decrypt EBOOT.BIN` -> `EBOOT.elf`, PPC64 BE,
  8,791,376 bytes; kept in `extract/`, git-ignored).
- `*.gzx` = **4-byte little-endian** uncompressed size + gzip stream: `zlib.decompress(d[4:], 31)`.
  (The handoff said big-endian; `M_A01000.bin.gzx` starts `80 5b 40 00` = 4,217,728 LE = its decompressed size.)
- `index/bn3.idx` (magic `DFI\0`, version 2) is a file-system index, not text: 16-byte entries
  `u16 is_dir, u16 child_count, u32 name_ptr (relative to the entry), u32 offset (2048-byte units), u32 size`,
  names from 0x16d40. 5,843 entries (133 dirs). Sizes are uncompressed sizes.

## Font: `system/bn3font.fnt`
- 0x00: 128-byte fnt header (`u32 1, u32 0x80, u16 64,128,64,256` - meaning of the u16s not yet known).
- 0x80: a DDS header: 2048x2048, A8 (8-bit alpha, mask 0xff). Pixels at 0x100, 4 MiB. File name `bn3font.dds` at 0x400100.
- Pixels are **Morton (Z-order) swizzled** (usual for RSX textures). Unswizzled: 16 grey levels (values n*17).
- **32x32 cells, 32 per row in the left 1024 px; glyph index = row*32 + col.** 1,833 glyphs (1..1833); 0 is blank.
  The right half of the texture is empty: room for an added Latin/proportional font.
- Order: 0-31 JIS row-1 punctuation **in vertical-writing forms**, `× ÷ = < > ♂ ♀ ¥ % # & * @ ○ □ △ → ← ↑ ↓`,
  full-width digits (０ = 52), Ａ-Ｚ (62), ａ-ｚ (88), hiragana from 114 and katakana (JIS order but a **subset**: ゐ ゑ ヰ ヱ
  missing), then 一 (279) and ~1,550 kanji **in order of first appearance in the script** (船頭 富海町 元気 失礼 健康 ...),
  with extras mixed in near the end: horizontal 、。ー～…（）「」『』 at 1587-1597, ★ ♥ ♪ ‼, a 3-cell "(PS3)" logo.
- **Full table: `translation/font_order.txt`** (read by eye from contact sheets, one texture row per line) and
  `translation/glyphs.tsv` (index, char, sha1 of the tile, matcher score). `tools/label_glyphs.py` rebuilds the tsv and
  flags readings a Hiragino template match disagrees with; the remaining flags were checked at 4x zoom (see the file's NOTES).
  Template matching alone was only ~80% right on kanji (look-alikes), so the by-eye reading is the source of truth.
- Tool: `tools/fnt.py <bn3font.fnt> <out>` writes `font.png` and an indexed `sheet.png` (output goes to `work/`, git-ignored).

## Text encoding (proven by rendering `map/M_A01000.bin.gzx` 0x818-0x910)
- **u16 big-endian glyph indices** inline in script bytecode.
- `0x0000` blank cell (full-width space), `0x8001` line break (seen followed by `0x0000` = indent), `0x8000` end of string,
  `0x8002` + one argument word = page break / wait (the argument decodes as a stray kana, e.g. `▼た`; meaning unknown).
  `0x0017`/`0x0018` are 「」 and `0x0019`/`0x001a` 『』 (vertical forms): 「」 for speech, 『』 for narration/examine text.
- Example (examine text): 『大きな靴箱の上に / 大きな熊の木彫りがある』, 『夏だというのにスキーがある / 赤い大きな道具は / 冬の雪よけに使うものらしい』.
- Dialogue has the speaker's name before the quote: 緑「また来たんだ」, 緑「ゴム飛びしよっか？」; choices are short strings
  (うん もちろん！ / しないよ, ゆっくり / ちょっと速く). (`map/M_E14001.bin.gzx`.)
- Preceding script bytes look like opcodes (`... 18 01 00 00 00 00 00 00` before a string) - not yet parsed.
- Tool: `tools/scan_text.py <files/dirs> [--dump out.tsv]` finds strings by walking back from each 0x8000 (heuristic).
- Tool: `tools/dump_text.py work/strings_all.tsv translation/glyphs.tsv --unique > work/script_ja.tsv` - readable script
  (3,227 unique strings; zero unmapped glyphs). A few entries are junk from binary data (heuristic false positives);
  `onmem/onmemdata.bin` also holds developer dummy text (ｘｘｘｘ ダミー文).
- Speakers seen: 緑 (Midori), 良, めぐみ, 未知, 勇人, おじ, じいちゃ, おばあ.

## Vertical text
The font's punctuation (0-31) is in vertical-writing forms: 、。 drawn top-right, ー ― ～ … drawn vertically, （）「」『』【】
rotated. Dialogue strings use these (スキー uses glyph 13 = vertical ー), so **dialogue is rendered top-to-bottom,
right-to-left**. The horizontal forms at 1587-1597 are probably for menus. Consequences for English:
- Latin text in vertical columns is unreadable; the text renderer in the EBOOT has to be found and switched to (or
  patched for) horizontal layout, or text boxes redrawn. This is the main technical risk of the project.

### Confirmed in RPCS3 (17 Nov 2026, Windows PC; screenshots in `work/screens/`, git-ignored)
- **Dialogue is vertical.** Scene dialogue (first scene after the opening movie, `map/M_D03000.bin.gzx`) is drawn
  top-to-bottom in columns at the top-right of the screen, read right to left: the speaker name heads the first column
  (おば「そうよ、女の子で日向って / 言うんだわ), a page holds about 3 columns of ~10 cells, and `0x8001` starts a new
  column (the `0x0000` after it is a visible one-cell indent).
- **Latin in dialogue is stacked upright, one letter per cell.** Test: `0x23ae` "Hello there " and `0x23ca` "World"
  poked into that line (same length, `tools/poke.py`) showed "Hello there" down column 1 and "World" down column 2.
  Readable only letter by letter: the renderer needs a horizontal layout for English. Test build kept at
  `work/test_dialogue/M_D03000.bin.gzx`.
- **Horizontal screens:** the title-flow prompts (日記帳に名前を書きましょう, 何組ですか？, 名前は？, クラスと名前 /
  これでいいかな？ はい いいえ, メッセージ（セリフ字幕）表示ではどちらを使いますか？) are horizontal, with horizontal （）.
  Title menu items (最初から始める ...) and the opening movie's credits are pictures/video, not glyph text.
- **Name entry** (`title/nameentry/nameentry.bin.gzx`): the grid you see and the characters a cell enters are separate
  tables. Poking `0x101d00` (hiragana row 1) to ABCDE changed the displayed grid, but selecting "A" still entered あ.
  The display tables are at `0x101d00` (hiragana) and `0x101e00` (katakana) in the spaced 5+5 layout; the unspaced copy
  at about `0x101f40` is probably the value table. Latin glyphs 62-113 display full-width in the grid.
  The other test edit (`0x101f00` 決定 -> OK) is the button legend under the notebook: it showed ⓧOK.
- **Dialogue can be made horizontal**: see `renderer.md`.
- Same-size repacks of `.gzx` files (new deflate stream, so a different compressed size) load fine: `index/bn3.idx`
  does not need updating for that.

## EBOOT (decrypted)
- 213 UTF-8 Japanese strings at 0x6cbf28-0x762608 (e.g. a list of nickname parts: ライダー, ザウルス, キング ... for the
  insect battles). So some text is UTF-8 in the EXE and must be converted to glyphs at run time, but no code->glyph
  table was found in the EBOOT or onmem/system data (searched UTF-16/UTF-8/SJIS, contiguous and (code, index) pairs).
- Glyph-index string hits in the EBOOT are false positives (code).
## Where the text is (scan of the local USRDIR copy, strings with >= 5 glyphs)
| where | strings | glyphs | notes |
|---|---|---|---|
| `map/M_*.bin.gzx` (479 files) | ~21,000 | ~385,000 | scene scripts: dialogue, examine text, choices. Heavy duplication (day/night variants of a scene share text) |
| `onmem/onmemdata.bin`, `onmem/ozicall.bin` | ~420 | ~8,200 | always-loaded text; ozicall = phone calls? |
| `submenu/*` (item, fish, jumbo, diary, insect_list, insect_root) | ~110 | ~4,400 | menus / encyclopaedia |
| `title/nameentry/nameentry.bin.gzx` | 4 | 715 | name-entry character grid |
| **unique strings overall** | **~3,230** | **~77,600** | rough size of the script to translate |

`model/` and `3dmap/` hits average ~2 glyphs per string: false positives from binary data.
Menus drawn as pictures (`.tm2`/`.dds`) and the 22 `.pam` movies are not covered by this scan.

## Next
See `docs/STATUS.md`.
