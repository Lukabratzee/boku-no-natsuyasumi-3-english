"""Build a patched EBOOT.elf for Boku no Natsuyasumi 3 (BCJS30010): horizontal dialogue + proportional Latin.

usage: python build_eboot.py [--elf work/EBOOT.elf] [--font extract/PS3_GAME/USRDIR/system/bn3font.fnt] [--out build/EBOOT.elf]
                             [--strings <eboot translations.tsv>] [--outline off] [--page-wait 1.25]
  --outline off: plain dialogue (default: dark outline behind dialogue text, DLG_PASSES).
  --page-wait N: timed dialogue pages wait N x as long (1.0 .. 3.0, steps of 0.25; default 1.0 = original).
  --strings: also replace Japanese UTF-8 strings in place (system-dialog messages etc.; tools/eboot_strings.py:
  addr <TAB> English; in place when it fits, else relocated and repointed).

What it does (details: docs/findings/renderer.md):
- dialogue drawn horizontally (message window passes orientation 1) and moved to the lower left;
- new code + a glyph metrics table in the zero gap after code segment 1 (0x668a80..0x670000, same offsets in the file),
  with segment 1's sizes extended to cover it;
- the renderer (0xafe18) calls that code: before drawing a glyph (0xb005c) to shift it left by its ink offset, and
  instead of the fixed advance (0xb0130) to advance by the glyph's ink width + a gap. Only glyphs in the table
  (Latin, digits, ASCII-like punctuation, horizontal punctuation 1587-1600) change; vertical layout, single-glyph
  draws and every other glyph keep the original behaviour.
- Proportional spacing is opt-in: the renderer only tests orientation != 0, so orientation 3 means "horizontal +
  proportional" and the cave code acts only on 3. The dialogue passes 3; every other text (orientation 0/1/2) is
  drawn exactly as before (e.g. the name-entry grid relies on fixed cells). Orientation 4 = menu Latin: a second
  table (Latin letters, ASCII-like punctuation and MENU_SPACE only), so Japanese text drawn by an opted-in menu call
  is unchanged; MENU_PROPORTIONAL lists the draw-text call sites switched to it (`li r7, 1` -> `li r7, 4`).
  `--orient 0x...=n,...` (diagnostics) sets ORIENT_SITES orientations instead: 0 = vertical, a visible marker.
The output ELF boots in RPCS3 as USRDIR/EBOOT.BIN; real hardware needs it signed (fake-signed SELF).
Needs: keystone-engine, capstone, pyelftools, numpy.
"""
import struct, sys
from pathlib import Path
from keystone import Ks, KS_ARCH_PPC, KS_MODE_PPC64, KS_MODE_BIG_ENDIAN
from capstone import Cs, CS_ARCH_PPC, CS_MODE_64, CS_MODE_BIG_ENDIAN

sys.path.insert(0, str(Path(__file__).parent))
import fnt, paths  # noqa: E402

SEG1_VADDR, SEG1_END = 0x10000, 0x668a80     # code segment 1 (file offset = vaddr - 0x10000)
CAVE = 0x668a80                              # new code (the zero gap starts at SEG1_END)
TABLE = 0x668c00                             # metrics: 143 entries x (pre, adv) floats, in units of the 32 px cell
TABLE_N = 143                                # glyphs 0..127, 1587..1600 as entries 128..141, MENU_SPACE as 142
TABLE4 = 0x669080                            # the same for orientation 4 (menu Latin): only MENU_GLYPHS + MENU_SPACE
CHOICE_CAVE = 0x669500                       # choice-panel helpers (horizontal + proportional choices, 0x669500..0x669640)
TABLE4_PX = 0x669640                         # u8[143] (+1 pad) integer 32 px advances for orientation 4 (34 for fixed cells)
INSECT_CAVE = 0x6696d0                       # proportional cell-width + buffer helpers for insect UI (0x6696d0..0x669900)
DLG_CAVE = 0x669900                          # dialogue outline + page-wait helpers (0x669900..DLG_TAB)
DLG_TAB = 0x669a20                           # DLG_PASSES as (dx, dy, colour factor) f32 triples (..eboot_strings.STR_BASE)
MUSI_BUF = 0x1022cf00                        # 256-byte u16 buffer at end of segment 3 .bss (replaces 14-word stack buffers)
SEG3_VADDR, SEG3_MEMSZ, SEG3_NEW_MEMSZ = 0x100a0000, 0x18cef8, 0x18d000
CHOICE_TABLE = 0x100a43f0                    # 16 choice-panel layout entries x 20 bytes (>hhhhhhhhbbbb)
# All 16 choice-panel layout indices converted to horizontal + proportional (event choices 0, 1, 5, 7, 9..15 +
# submenu/field/diary/fishing dialogs 2, 3, 4, 6, 8, whose 0xaed2c title is also switched to horizontal proportional).
CHOICE_HORIZ_MASK = 0xffff
HI_FIRST = 1587
MENU_SPACE = 1834                            # an empty font glyph no Japanese text uses: the English space in mode-4 menus
# Orientation 4 (opted-in menus): proportional only for Latin letters and the ASCII-like punctuation Japanese menu
# text does not use (， ． ： ； ／ ‘ ’ ＋ － % # & * @), plus MENU_SPACE. The full-width space, ？ ！, digits and the
# horizontal punctuation 、。ー… keep their fixed cells, so Japanese text drawn by an opted-in call is unchanged.
# ？ ！ and the digits ０-９ (8, 9, 52..61) joined on 26 Nov: every orientation-4 site now draws English (fish
# descriptions showed `２０ years！` as wide cells); Japanese still drawn by those sites only loses fixed spacing.
MENU_GLYPHS = [3, 4, 6, 7, 8, 9, 15, 19, 20, 29, 30, 40, 41, 42, 43, 44, *range(52, 62), *range(62, 114), 1590, 1592, 1593]
GAP, SPACE = 3, 9                            # px (in 32 px glyph cells): gap after each glyph, width of a space
# Glyphs that get proportional metrics: space, ， ． ： ； ？ ！ ／ ‘ ’ ＋ － % # & * @, digits, A-Z a-z, and the
# horizontal punctuation forms. (Vertical forms 1, 2, 13, 14, 16, 18, 21-28 are remapped in horizontal mode, keep them.)
PROPORTIONAL = [0, 3, 4, 6, 7, 8, 9, 15, 19, 20, 29, 30, 40, 41, 42, 43, 44, *range(52, 114), *range(1587, 1601)]

# (vaddr, original word, new word or asm) - checked against the original before writing
CODE_PATCHES = [
    (0xb3294, 0x80090000, "li 0, 3"),        # message window: orientation = 3 (horizontal + proportional) instead of the global
    (0xb005c, 0xfc20f090, "bl pre"),         # renderer: fmr f1,f30 -> x to draw at (shifted by the ink offset)
    (0xb0130, 0xefded82a, "bl post"),        # renderer: fadds f30,f30,f27 -> proportional advance
    (0xae9c4, 0x38e00000, "bl choice_orient"),  # choice shadow: orientation 3 for event choices, 0 for submenus
    (0xaeb00, 0x38e00000, "bl choice_orient"),  # choice text: orientation 3 for event choices, 0 for submenus
    (0xaecb8, 0x4bffd64d, "bl choice_cursor"),  # choice cursor: right-pointing hand left of selected row for event choices
    (0xaf240, 0x57bb04a4, "bl choice_prev"),    # choice input: Up (0x1000) for event choices, Right (0x2000) for vertical
    (0xaf24c, 0x57a00420, "bl choice_next"),    # choice input: Down (0x4000) for event choices, Left (0x8000) for vertical
    (0xaed5c, 0xa01f0030, "bl choice_title_x"), # choice prompt title x: box_x + 48 (+ off_x)
    (0xaed94, 0xa01f0032, "bl choice_title_y"), # choice prompt title y: box_y + 30 (+ off_y)
    (0xaee6c, 0x39000000, "li 8, 3"),           # choice prompt title orientation: horizontal + proportional
    (0x2aa580, 0x39000001, "li 8, 3"),          # Hayato/Rei scrollable topic menu header: proportional
    (0x2aa648, 0x39000001, "li 8, 3"),          # Hayato/Rei scrollable topic menu options: proportional
    (0xad868, 0xb0090000, "bl musiname_end"),   # 0xad7ac (no sex): store 0x8000 and return proportional cell count
    (0xad8b4, 0xb0090000, "bl musiname_end"),   # 0xad7ac (with sex): store 0x8000 and return proportional cell count
    (0x1fae7c, 0x3b800000, "li 28, 68"),        # CBookProc MusiName fallback x (12 cells): centered at x=68, not 0
    (0x1fb958, 0x2063000a, "bl nick_clamp"),    # CBookProc nickname x table index: clamp max(0, 10 - cells)
    (0x1fadb8, 0x4beb4fc1, "bl prop_len4"),     # CBookProc MusiName cell count
    (0x1fb91c, 0x4beb445d, "bl prop_len4"),     # CBookProc NickNameA cell count
    (0x1fb944, 0x4beb4435, "bl prop_len4"),     # CBookProc NickNameB cell count
    (0x20a5bc, 0x4bea57bd, "bl prop_len4"),     # CInsectLoupe/CBookProc NickNameA cell count
    (0x20a65c, 0x4bea571d, "bl prop_len4"),     # CInsectLoupe/CBookProc NickNameB cell count
    (0x2408f8, 0x4be6f481, "bl prop_len4"),     # Jumbo/Sumo MusiData:4 (" caught") cell count
    (0x2412c4, 0x4be6eab5, "bl prop_len4"),     # Jumbo/Sumo NickNameA cell count
    (0x241378, 0x4be6ea01, "bl prop_len4"),     # Jumbo/Sumo NickNameB cell count
    (0x242dc8, 0x4be6cfb1, "bl prop_len4"),     # Sumo NickNameA cell count
    (0x242e38, 0x4be6cf41, "bl prop_len4"),     # Sumo NickNameB cell count
    (0x245bb4, 0x4be6a1c5, "bl prop_len4"),     # Trade/Memo NickName cell count
    (0x2472d8, 0x4be68aa1, "bl prop_len4"),     # Trade/Memo NickNameA cell count
    (0x247920, 0x4be68459, "bl prop_len4"),     # Trade/Memo NickNameB cell count
    (0x248e3c, 0x4be66f3d, "bl prop_len4"),     # Nickname picker NickNameB cell count (1)
    (0x249460, 0x4be66919, "bl prop_len4"),     # Nickname picker NickNameB cell count (2)
    (0x20a970, 0x3b6100b4, "bl musibuf_27"),    # CInsectLoupe/CBookProc 0xad7ac buffer -> 256-byte MUSI_BUF
    (0x226618, 0x3ae100b4, "bl musibuf_23"),    # CInsectList 0xad7ac buffer -> 256-byte MUSI_BUF (fixes >13-char overflow)
    (0x240844, 0x3ba100c4, "bl musibuf_29"),    # Jumbo/Sumo 0xad7ac buffer -> 256-byte MUSI_BUF
    (0x242b0c, 0x3a4100b4, "bl musibuf_18"),    # Sumo 1 0xad7ac buffer -> 256-byte MUSI_BUF
    (0x242c98, 0x3a4100b4, "bl musibuf_18"),    # Sumo 2 0xad7ac buffer -> 256-byte MUSI_BUF
    (0x246b48, 0x3be100b2, "bl musibuf_31"),    # Trade/Memo 0xad7ac buffer -> 256-byte MUSI_BUF
    (0x20a67c, 0x3bbdffff, "nop"),              # CInsectLoupe/CBookProc NickNameB: drop -1 cell so count never overlaps
    (0x2413b0, 0x3bbdffff, "nop"),              # CJumbo/CSumo NickNameB: drop -1 cell so count never overlaps
    (0x2d12bc, 0x811f00d0, "li 8, 3"),          # CEvHaikuLayout::DrawMsg: horizontal + proportional across all haiku windows
    (0x2064a0, 0x38e00000, "li 7, 3"),          # CSubmenuMemory composed haiku lines: horizontal + proportional
    (0x2064dc, 0x38e00000, "li 7, 3"),          # CSubmenuMemory haiku author signature: horizontal + proportional
    (0x2064d8, 0xfc40e890, "bl mem_haiku_y"),   # CSubmenuMemory haiku author y: f2 = f29 + 4 * f26 (below 3-line haiku)
    # CConfigProc settings record 2 (originally ＮＥＷ虫マーク) draws its first three glyphs one by one (0xb2950) with
    # fixed advances tuned for full-width ＮＥＷ, then the rest from glyph 3: English "NEW bug" showed as "N EW bug".
    # Skip the single-glyph draws and draw the whole record from glyph 0 through 0xb24d4 (orientation 4, see
    # LINE_PROPORTIONAL 0x1f23ec) at the record's start x.
    (0x1f22a4, 0x4bec06ad, "b 0x1f238c"),       # first single-glyph draw -> straight to the whole-line draw
    (0x1f2394, 0xec3f202a, "fmr 1, 31"),        # x = start x (was start x + three fixed advances + f4)
    (0x1f23b8, 0x38ff0006, "addi 7, 31, 0"),    # text = record start (was glyph 3)
]
# `li r7, 1` (horizontal) before each draw-text (0xb2030) call outside the renderer: candidates for menu opt-in.
# Changing one to `li r7, 3` makes that call's Latin proportional; `li r7, 0` makes it vertical (a visible marker
# used to find out which screen draws which site: `--orient`).
ORIENT_SITES = [0x147654, 0x1478fc, 0x1ed024, 0x1ee6a0, 0x1fad2c, 0x217430, 0x217658, 0x217aec, 0x217b50,
                0x217dd0, 0x217e34, 0x21b7d0, 0x21b898, 0x224c54, 0x295a48, 0x313798, 0x313a74, 0x3143d8]
LI_R7_1 = 0x38e00001
# Live-identified (renderer.md "Menus"): 0x1ed024 = belongings-screen item description; 0x1ee6a0 = fish/lure
# descriptions; 0x217430..0x21b898 = insect-cage / favorite-beetle prompts; 0x224c54 = tweezers sort popup;
# 0x295a48 = field bottle-cap pickup description (OukanDraw);
# 0x313a74 = class grid, 0x3143d8 = name-entry kana grid (never opt these in: fixed cells).
MENU_PROPORTIONAL = [0x1ed024, 0x1ee6a0, 0x217430, 0x217658, 0x217aec, 0x217b50, 0x217dd0, 0x217e34,
                     0x21b7d0, 0x21b898, 0x224c54, 0x295a48]
# Single-line menu wrapper 0xb24d4 takes orientation in r8 (`li r8, 1` = 0x39000001). Insect UI records (MusiName,
# NickNameA/B, MusiData:4), Clothes, Fish headers/names, OukanDraw, field fishing, title/nameentry prompts/tabs/legend,
# and onmem:Button legends use orientation 4:
LI_R8_1 = 0x39000001
LINE_PROPORTIONAL = [
    0x1ecef8, 0x1ed1a0, 0x1ed4e4,
    0x1ee394, 0x1ee3d0, 0x1ee420, 0x1ee498, 0x1ee534,
    0x1ee7a4, 0x1ee850, 0x1ee88c, 0x1ee918, 0x1ee994,
    0x1f2138, 0x1f21bc, 0x1f23ec, 0x1f2484, 0x1f2528,
    0x1f25cc, 0x1f2670, 0x1f2714, 0x1f27b8, 0x1f285c,
    0x1f6a40, 0x1f6ac8, 0x1f6b1c, 0x1f6b80, 0x1f6bd4,
    0x1faf40, 0x1fb2c4, 0x209dd4, 0x20a5e4, 0x20a69c, 0x20a9fc, 0x20b04c,
    0x21d4c0, 0x21d514, 0x226720, 0x22f294, 0x22f488, 0x22f530,
    0x240888, 0x24091c, 0x241310, 0x2413a8, 0x241f3c, 0x24454c, 0x246c70, 0x246e60,
    0x2489b0, 0x248a54, 0x248cbc, 0x248db8, 0x24925c, 0x2493dc, 0x249ec4,
    0x2957bc, 0x2957f4, 0x295844, 0x295c70, 0x295cc0, 0x295d34, 0x295dac,
    0x2c5310, 0x2c5460, 0x2c5a00, 0x2c5a44, 0x2c5a8c, 0x2c5ad8, 0x2c5c38, 0x2c5c84, 0x2c5ccc, 0x2c5d18,
    0x313440, 0x313598, 0x313638, 0x313828, 0x3139d0, 0x313b78, 0x313c1c, 0x313d4c, 0x313e24, 0x313ed4,
    0x31407c, 0x314158, 0x314234, 0x314310, 0x3144bc, 0x31457c, 0x314670, 0x314748, 0x314820, 0x3148d0,
]
FLOAT_PATCHES = [  # (vaddr, original, new): dialogue layout at 0x100a4584 + +12 px cursor clearance + horizontal haiku
    (0x100a4584, 1185.0, 80.0),              # dialogue start x
    (0x100a4588, 54.0, 520.0),               # dialogue start y
    (0x6803b4, 310.0, 322.0),                # CSubmenuFish Catch / Fishing Rigs x (+12 px past hand cursor)
    (0x6803e0, 376.0, 388.0),                # CSubmenuFish fish species list x (+12 px past hand cursor)
    (0x1001f218, 244.0, 256.0),              # CSubmenuClothes Shirts x (+12 px past hand cursor)
    (0x1001f220, 244.0, 256.0),              # CSubmenuClothes Shoes x (+12 px past hand cursor)
    (0x680fb8, 1088.0, 836.0),               # CSubmenuMemory haiku start x (inside 812..1163 box)
    (0x680fc0, 155.0, 210.0),                # CSubmenuMemory haiku start y
    (0x680fe8, 951.0, 960.0),                # CSubmenuMemory haiku author x
    (0x10029b00, 704.0, 460.0),              # CEvHaikuWindowCompose line 1 x
    (0x10029b04, 118.0, 180.0),              # CEvHaikuWindowCompose line 1 y
    (0x10029b10, 641.0, 460.0),              # CEvHaikuWindowCompose line 2 x
    (0x10029b14, 118.0, 240.0),              # CEvHaikuWindowCompose line 2 y
    (0x10029b20, 578.0, 460.0),              # CEvHaikuWindowCompose line 3 x
    (0x10029b24, 118.0, 300.0),              # CEvHaikuWindowCompose line 3 y
    (0x10029b30, 516.0, 590.0),              # CEvHaikuWindowCompose author x
    (0x10029b34, 433.0, 375.0),              # CEvHaikuWindowCompose author y
]
# Choice layout table entries at 0x100a43f0 (only box/text/cell s16[8]; n_options/default/cursor bytes kept):
# index -> (original 8 shorts, new 8 shorts: box_x, box_y, box_w, box_h, text_x, text_y, cell_w, cell_h).
# Event 2-opt (0,7,9,10,11) and 3-opt (5,12,13,14,15): centered 704 px box (x=288..992), text_x=392 -> 572 px
# inner width with 28 px right margin; cell_h=54, well above dialogue (y=520). [1] (yes/no via 0xaf538 -> x=550,y=200):
# compact 264 px box (text_x - box_x = 104 -> 132 px inner width).
_CH2 = (288, 240, 704, 152, 392, 274, 36, 54)
_CH3 = (288, 212, 704, 206, 392, 246, 36, 54)
_CHYN = (520, 240, 264, 152, 624, 274, 36, 54)
_CHT2 = (288, 200, 704, 212, 392, 294, 36, 54)  # titled 2-opt prompt (title at box_y+30, options at +94, +148)
_CHR2 = (848, 306, 352, 152, 952, 340, 36, 54)  # right-side field catch Keep/Let go (leaves caught bug uncovered)
_CHH2 = (392, 196, 496, 206, 496, 230, 36, 54)  # inline-header 2-opt prompt (evsys Stop fishing?|Yes|No, cur_col=1)
CHOICE_LAYOUT_PATCHES = {
    0:  ((512,  47, 256, 640, 671, 100, 94, 35), _CH2),
    1:  ((512, 244, 256, 214, 671, 300, 94, 35), _CHYN),
    2:  ((492, 112, 295, 471, 617, 259, 76, 35), _CHT2),
    3:  ((939, 306, 189, 237, 1053, 372, 76, 35), _CHR2),
    4:  ((868, 110, 295, 559, 994, 259, 76, 35), _CHT2),
    5:  ((492, 112, 295, 471, 698, 180, 76, 35), _CH3),
    6:  ((492, 112, 295, 559, 617, 259, 76, 35), _CHT2),
    7:  ((542,  88, 195, 367, 662, 148, 76, 36), _CH2),
    8:  ((492, 112, 295, 471, 698, 180, 76, 35), _CHH2),
    9:  ((512, 152, 255, 295, 671, 200, 94, 35), _CH2),
    10: ((512, 120, 255, 407, 671, 168, 94, 35), _CH2),
    11: ((512,  88, 255, 543, 671, 136, 94, 35), _CH2),
    12: ((488, 192, 303, 231, 702, 240, 78, 35), _CH3),
    13: ((488, 152, 303, 327, 702, 200, 78, 35), _CH3),
    14: ((488, 104, 303, 471, 702, 152, 78, 35), _CH3),
    15: ((488, 104, 303, 543, 702, 152, 78, 35), _CH3),
}

# The glyph goes in r11, not r0: `addi rD, r0, x` reads the constant 0, not r0. r9 = the table of the mode
# (SELECT); MENU_SPACE maps to entry 142, glyphs 1587..1600 to entries 128..141.
SELECT = """
    cmpwi   7, 26, 3
    bne     7, {p}_4
    lis     9, {t3_hi}
    ori     9, 9, {t3_lo}
    b       {p}_go
{p}_4:
    cmpwi   7, 26, 4
    bne     7, {miss}
    lis     9, {t4_hi}
    ori     9, 9, {t4_lo}
{p}_go:
"""
LOOKUP = """
    lhz     11, 0(31)
    cmplwi  7, 11, {space}
    bne     7, {p}_n
    addi    11, 11, {sp_adj}
    b       {p}_in
{p}_n:
    cmplwi  7, 11, 128
    blt     7, {p}_in
    addi    11, 11, {lo_adj}
    cmplwi  7, 11, 128
    blt     7, {miss}
    cmplwi  7, 11, {hi_n}
    bge     7, {miss}
{p}_in:
    slwi    11, 11, 3
    add     9, 9, 11
    lwz     0, 4(9)
    cmpwi   7, 0, 0
    blt     7, {miss}
"""
_F = dict(t3_hi=TABLE >> 16, t3_lo=TABLE & 0xffff, t4_hi=TABLE4 >> 16, t4_lo=TABLE4 & 0xffff, space=MENU_SPACE,
          sp_adj=142 - MENU_SPACE, lo_adj=128 - HI_FIRST, hi_n=142)
# Registers: r0, r9, r11, f0, cr7 are free at both call sites; r3 must survive `pre` (it holds the texture page).
# f30/f31 = pen x/y, f24 = glyph size (scale x), f27 = cell width, r26 = orientation, r27 = one-glyph flag,
# r31 -> current glyph. Orientation 3 = dialogue table, 4 = menu table, anything else = original behaviour.
CAVE_ASM = """
pre:
    fmr     1, 30
    cmpdi   7, 27, 0
    bnelr   7
""" + SELECT.format(p="pre", miss="pre_ret", **_F) + LOOKUP.format(p="pre", miss="pre_ret", **_F) + """
    lfs     0, 0(9)
    fmuls   0, 0, 24
    fsubs   1, 30, 0
pre_ret:
    blr
post:
""" + SELECT.format(p="post", miss="post_def", **_F) + LOOKUP.format(p="post", miss="post_def", **_F) + """
    lfs     0, 4(9)
    fmuls   0, 0, 24
    fadds   30, 30, 0
    blr
post_def:
    fadds   30, 30, 27
    blr
"""

# Choice-panel helpers at CHOICE_CAVE (0x669500): r31 = choice object, 0x18(r31) = layout index 0..15.
# Tests bit idx of CHOICE_HORIZ_MASK (0xfea3): horizontal + proportional for event choices, original vertical for
# submenu dialogs (2, 3, 4, 6, 8). No `li` or `(r0)` (same safety invariant as CAVE_ASM).
_CH_TEST = f"""
    lbz     11, 0x18(31)
    xor     0, 0, 0
    ori     0, 0, {CHOICE_HORIZ_MASK:#x}
    srw     0, 0, 11
    rlwinm  0, 0, 0, 31, 31
    cmpwi   7, 0, 0
"""
CHOICE_CAVE_ASM = (
    "choice_orient:\n" + _CH_TEST + """
    xor     7, 7, 7
    beqlr   7
    ori     7, 7, 3
    blr
choice_prev:
""" + _CH_TEST + """
    beq     7, cp_vert
    rlwinm  27, 29, 0, 19, 19
    blr
cp_vert:
    rlwinm  27, 29, 0, 18, 18
    blr
choice_next:
""" + _CH_TEST + """
    beq     7, cn_vert
    rlwinm  0, 29, 0, 17, 17
    blr
cn_vert:
    rlwinm  0, 29, 0, 16, 16
    blr
choice_cursor:
""" + _CH_TEST + """
    beq     7, cc_orig
    lwz     11, 0x1c(31)
    xor     4, 4, 4
    lhz     5, 8(11)
    extsh   5, 5
    lhz     9, 0x20(31)
    extsh   9, 9
    add     5, 5, 9
    lwz     9, 0x28(31)
    add     5, 5, 9
    addi    5, 5, -82
    extsh   5, 5
    lhz     6, 0xa(11)
    extsh   6, 6
    lhz     9, 0x22(31)
    extsh   9, 9
    add     6, 6, 9
    lbz     9, 0x19(31)
    extsb   9, 9
    lbz     12, 0x12(11)
    extsb   12, 12
    add     9, 9, 12
    lhz     10, 0xe(11)
    extsh   10, 10
    mullw   9, 9, 10
    add     6, 6, 9
    addi    6, 6, -6
    extsh   6, 6
cc_orig:
    b       0xac304
choice_title_x:
    lwz     11, 0x1c(31)
    lhz     11, 0(11)
    addi    0, 11, 48
    blr
choice_title_y:
    lwz     11, 0x1c(31)
    lhz     11, 2(11)
    addi    0, 11, 30
    blr
"""
)

# Insect cell-width helpers at INSECT_CAVE (0x669690): prop_len4 replaces 0xafd78 on orientation-4 insect strings,
# summing TABLE4_PX (32 px advances, 34 for fixed cells) and returning (px + 31) // 34 (exact identity N on Japanese,
# ceiling-like on Latin so trailing count sprites and NickNameB never overlap).
# Clobbers only volatile r0, r3, r5, r6, r9, cr7; obeys the cave no-`li` / only-`lis r9` / no-`(r0)` invariant.
INSECT_CAVE_ASM = f"""
prop_len4:
    cmpdi   7, 3, 0
    beqlr   7
    xor     5, 5, 5
pl_loop:
    lhz     6, 0(3)
    addi    3, 3, 2
    clrldi  3, 3, 32
    xori    9, 6, 0x8000
    cmplwi  7, 9, 1
    ble     7, pl_done
    addi    9, 9, -3
    clrlwi  9, 9, 16
    cmplwi  7, 9, 4
    ble     7, pl_loop
    cmplwi  7, 6, {MENU_SPACE}
    bne     7, pl_not_sp
    addi    6, 6, {142 - MENU_SPACE}
    b       pl_tab
pl_not_sp:
    cmplwi  7, 6, 128
    blt     7, pl_tab
    addi    6, 6, {128 - HI_FIRST}
    cmplwi  7, 6, 128
    blt     7, pl_def
    cmplwi  7, 6, 142
    bge     7, pl_def
pl_tab:
    lis     9, {TABLE4_PX >> 16:#x}
    ori     9, 9, {TABLE4_PX & 0xffff:#x}
    lbzx    6, 9, 6
    add     5, 5, 6
    b       pl_loop
pl_def:
    addi    5, 5, 34
    b       pl_loop
pl_done:
    addi    5, 5, 31
    xor     6, 6, 6
    ori     6, 6, 34
    divwu   3, 5, 6
    extsw   3, 3
    blr
musiname_end:
    sth     0, 0(9)
    slwi    3, 10, 1
    subf    3, 3, 9
    clrldi  3, 3, 32
    b       prop_len4
nick_clamp:
    subfic  3, 3, 10
    cmpwi   7, 3, 0
    bgelr   7
    xor     3, 3, 3
    blr
musibuf_27:
    lis     9, {MUSI_BUF >> 16:#x}
    ori     27, 9, {MUSI_BUF & 0xffff:#x}
    blr
musibuf_23:
    lis     9, {MUSI_BUF >> 16:#x}
    ori     23, 9, {MUSI_BUF & 0xffff:#x}
    blr
musibuf_29:
    lis     9, {MUSI_BUF >> 16:#x}
    ori     29, 9, {MUSI_BUF & 0xffff:#x}
    blr
musibuf_18:
    lis     9, {MUSI_BUF >> 16:#x}
    ori     18, 9, {MUSI_BUF & 0xffff:#x}
    blr
musibuf_31:
    lis     9, {MUSI_BUF >> 16:#x}
    ori     31, 9, {MUSI_BUF & 0xffff:#x}
    blr
mem_haiku_y:
    fadds   2, 29, 26
    fadds   2, 2, 26
    fadds   2, 2, 26
    fadds   2, 2, 26
    blr
"""

# Dialogue legibility (DLG_CAVE). The message window (0xb32b8) draws its text once with 0xb1e1c: plain white glyphs,
# no shadow, no box, hard to read over bright scenes. dlg_outline replaces that call and draws the text once per
# DLG_PASSES entry (dx, dy, colour factor): the dark passes (RGB x 0 = black, alpha kept) first, the text itself
# (0, 0, 1.0, the last entry, which ends the loop) on top. 0xb1e1c args: f1-f3 position, f4-f7 colour RGBA, f8/f9
# scale, f10/f11 cell, r6 text, caller stack 0x90 = orientation (read as 0x234 in its 0x1a0 frame); it uses no other
# argument. Words coloured by 0x8008..0x8009 (3 dialogue lines) keep their colour in the dark passes too.
DLG_PASSES = [(-2.0, 0.0, 0.0), (2.0, 0.0, 0.0), (0.0, -2.0, 0.0), (0.0, 2.0, 0.0), (2.0, 3.0, 0.0), (0.0, 0.0, 1.0)]
_DLG_FREGS = range(1, 12)
DLG_CAVE_ASM = f"""
dlg_outline:
    mflr    0
    std     0, 0x10(1)
    stdu    1, -0x110(1)
    std     31, 0x100(1)
    ld      11, 0x1a0(1)
    std     11, 0x90(1)
""" + "".join(f"    stfd    {f}, {0x98 + 8 * f:#x}(1)\n" for f in _DLG_FREGS) + f"""
    std     6, 0xf8(1)
    lis     9, {DLG_TAB >> 16:#x}
    ori     31, 9, {DLG_TAB & 0xffff:#x}
dlg_loop:
""" + "".join(f"    lfd     {f}, {0x98 + 8 * f:#x}(1)\n" for f in _DLG_FREGS) + """
    ld      6, 0xf8(1)
    lfs     0, 0(31)
    fadds   1, 1, 0
    lfs     0, 4(31)
    fadds   2, 2, 0
    lfs     0, 8(31)
    fmuls   4, 4, 0
    fmuls   5, 5, 0
    fmuls   6, 6, 0
    lwz     11, 8(31)
    addi    31, 31, 12
    cmpwi   7, 11, 0
    bne     7, dlg_last
    bl      0xb1e1c
    b       dlg_loop
dlg_last:
    bl      0xb1e1c
    ld      31, 0x100(1)
    addi    1, 1, 0x110
    ld      0, 0x10(1)
    mtlr    0
    blr
page_wait:
    srwi    11, 9, 2
    mulli   11, 11, @Q@
    add     9, 9, 11
    stw     9, 0x60(31)
    blr
"""
# Optional slower auto-advance for timed dialogue pages (`--page-wait 1.25`): 0xb0a90 stores each page's wait
# (the <pXX> argument, in frames: 0xb0b10 counts 0x68 up to 0x60 and then turns the page) at 0xb0afc; page_wait
# stores wait + wait // 4 * quarters instead. Off by default: event scenes are timed against voice and animation.
PAGE_WAIT_SITE = (0xb0afc, 0x913f0060, "bl page_wait")
DLG_OUTLINE_SITE = (0xb32b8, 0x4bffeb65, "bl dlg_outline")  # message window text: bl 0xb1e1c -> outline + text


def metrics(font_path):
    """(pre, adv) per table entry, in units of the 32 px cell; adv -1.0 = keep the original fixed advance."""
    import numpy as np
    g = fnt.glyphs(fnt.load(font_path))
    table = [(0.0, -1.0)] * TABLE_N
    for i in PROPORTIONAL:
        e = i if i < 128 else i - HI_FIRST + 128
        if i == 0:
            table[e] = (0.0, SPACE / 32)
            continue
        cols = np.where(g[i].max(0) > 48)[0]
        assert len(cols), f"glyph {i} is empty"
        left, right = int(cols[0]), int(cols[-1])
        table[e] = (left / 32, (right - left + 1 + GAP) / 32)
    table[142] = (0.0, SPACE / 32)  # MENU_SPACE (only menus use it)
    return table


def metrics4(table):
    """The orientation-4 (menu) table: MENU_GLYPHS and MENU_SPACE keep their metrics, everything else is fixed."""
    keep = {g if g < 128 else g - HI_FIRST + 128 for g in MENU_GLYPHS} | {142}
    return [m if e in keep else (0.0, -1.0) for e, m in enumerate(table)]


def assemble(asm, addr):
    ks = Ks(KS_ARCH_PPC, KS_MODE_PPC64 | KS_MODE_BIG_ENDIAN)
    enc, _ = ks.asm(asm, addr)
    return bytes(enc)


def labels(asm, addr):
    """Address of each label (every non-label, non-blank line is one 4-byte instruction)."""
    out, a = {}, addr
    for line in asm.splitlines():
        s = line.strip()
        if not s: continue
        if s.endswith(":"): out[s[:-1]] = a
        else: a += 4
    return out


def dlg_asm(page_wait_quarters=0):
    return DLG_CAVE_ASM.replace("@Q@", str(page_wait_quarters))


def build(elf_in, font_path, orient=None, page_wait_quarters=0, outline=True):
    """orient: {site: orientation} for ORIENT_SITES; default: MENU_PROPORTIONAL sites -> 4.
    page_wait_quarters: timed dialogue pages wait (1 + n/4) x as long (0 = original); outline: dialogue outline."""
    d = bytearray(open(elf_in, "rb").read())
    orient = {s: 4 for s in MENU_PROPORTIONAL} if orient is None else orient
    for va, n in orient.items():
        assert va in ORIENT_SITES and n in (0, 1, 3, 4), f"{va:#x}={n}: not an orientation site / value"
        o = va - SEG1_VADDR
        assert struct.unpack_from(">I", d, o)[0] == LI_R7_1, f"{va:#x}: not li r7,1"
        struct.pack_into(">I", d, o, LI_R7_1 - 1 + n)
    for va in LINE_PROPORTIONAL:
        o = va - SEG1_VADDR
        assert struct.unpack_from(">I", d, o)[0] == LI_R8_1, f"{va:#x}: not li r8,1"
        struct.pack_into(">I", d, o, LI_R8_1 - 1 + 4)
    off = lambda v: (v - SEG1_VADDR if SEG1_VADDR <= v < 0x6b9218
                     else v - 0x10000000 + 0x6b0000 if 0x10000000 <= v < 0x10096080
                     else v - 0x100a0000 + 0x750000)
    cave = assemble(CAVE_ASM, CAVE)
    assert CAVE + len(cave) <= TABLE, "cave code overlaps the table"
    choice_cave = assemble(CHOICE_CAVE_ASM, CHOICE_CAVE)
    insect_cave = assemble(INSECT_CAVE_ASM, INSECT_CAVE)
    dlg_cave = assemble(dlg_asm(page_wait_quarters), DLG_CAVE)
    lab = {**labels(CAVE_ASM, CAVE), **labels(CHOICE_CAVE_ASM, CHOICE_CAVE), **labels(INSECT_CAVE_ASM, INSECT_CAVE),
           **labels(DLG_CAVE_ASM, DLG_CAVE)}
    import eboot_strings
    dlg_tab = b"".join(struct.pack(">fff", *p) for p in DLG_PASSES)
    assert DLG_PASSES[-1] == (0.0, 0.0, 1.0) and all(p[2] == 0.0 for p in DLG_PASSES[:-1])
    assert INSECT_CAVE + len(insect_cave) <= DLG_CAVE and DLG_CAVE + len(dlg_cave) <= DLG_TAB
    assert DLG_TAB + len(dlg_tab) <= eboot_strings.STR_BASE, "dialogue cave/table overlap the string area"
    end = DLG_TAB + len(dlg_tab)
    assert TABLE + 8 * TABLE_N <= TABLE4 and TABLE4 + 8 * TABLE_N <= CHOICE_CAVE, "tables/caves overlap"
    assert CHOICE_CAVE + len(choice_cave) <= TABLE4_PX and TABLE4_PX + TABLE_N <= INSECT_CAVE, "choice/insect caves overlap"
    assert d[off(CAVE):off(end)] == bytes(off(end) - off(CAVE)), "cave area not empty"
    d[off(CAVE):off(CAVE) + len(cave)] = cave
    d[off(CHOICE_CAVE):off(CHOICE_CAVE) + len(choice_cave)] = choice_cave
    d[off(INSECT_CAVE):off(INSECT_CAVE) + len(insect_cave)] = insect_cave
    d[off(DLG_CAVE):off(DLG_CAVE) + len(dlg_cave)] = dlg_cave
    d[off(DLG_TAB):off(DLG_TAB) + len(dlg_tab)] = dlg_tab
    t3 = metrics(font_path)
    t4 = metrics4(t3)
    for base, tbl in ((TABLE, t3), (TABLE4, t4)):
        tab = b"".join(struct.pack(">ff", p, a) for p, a in tbl)
        d[off(base):off(base) + len(tab)] = tab
    px4 = bytes(34 if a < 0 else round(a * 32) for _, a in t4)
    d[off(TABLE4_PX):off(TABLE4_PX) + len(px4)] = px4
    extra = ([DLG_OUTLINE_SITE] if outline else []) + ([PAGE_WAIT_SITE] if page_wait_quarters else [])
    for va, orig, asm in CODE_PATCHES + extra:
        cur = struct.unpack_from(">I", d, off(va))[0]
        assert cur == orig, f"{va:#x}: found {cur:#010x}, expected {orig:#010x}"
        for name, a in lab.items(): asm = asm.replace(f"bl {name}", f"bl {a:#x}")
        new = assemble(asm, va)
        assert len(new) == 4
        d[off(va):off(va) + 4] = new
    for va, orig, new in FLOAT_PATCHES:
        cur = struct.unpack_from(">f", d, off(va))[0]
        assert abs(cur - orig) < 1e-3, f"{va:#x}: found {cur}, expected {orig}"
        struct.pack_into(">f", d, off(va), new)
    for idx, (orig_vals, new_vals) in CHOICE_LAYOUT_PATCHES.items():
        va = CHOICE_TABLE + idx * 20
        cur = struct.unpack_from(">8h", d, off(va))
        assert cur == orig_vals, f"choice layout [{idx}]: found {cur}, expected {orig_vals}"
        struct.pack_into(">8h", d, off(va), *new_vals)
    # extend program header 0 (code segment 1) over the cave: Elf64_Phdr p_filesz at +32, p_memsz at +40
    phoff = struct.unpack_from(">Q", d, 0x20)[0]
    ptype, flags, poff, vaddr = struct.unpack_from(">IIQQ", d, phoff)
    filesz, memsz = struct.unpack_from(">QQ", d, phoff + 32)
    assert (ptype, vaddr, vaddr + filesz) == (1, SEG1_VADDR, SEG1_END), (ptype, hex(vaddr), hex(filesz))
    new_size = end - SEG1_VADDR
    struct.pack_into(">QQ", d, phoff + 32, new_size, new_size)
    # extend program header 3 (.data/.bss) p_memsz to cover MUSI_BUF (0x1022cf00..0x1022d000)
    phent = struct.unpack_from(">H", d, 0x36)[0]
    ph3 = phoff + 3 * phent
    pt3, _, _, va3 = struct.unpack_from(">IIQQ", d, ph3)
    fsz3, msz3 = struct.unpack_from(">QQ", d, ph3 + 32)
    assert (pt3, va3, msz3) == (1, SEG3_VADDR, SEG3_MEMSZ), (pt3, hex(va3), hex(msz3))
    assert va3 + msz3 <= MUSI_BUF and MUSI_BUF + 0x100 <= va3 + SEG3_NEW_MEMSZ
    struct.pack_into(">QQ", d, ph3 + 32, fsz3, SEG3_NEW_MEMSZ)
    return d, lab


def selfcheck():
    md = Cs(CS_ARCH_PPC, CS_MODE_64 | CS_MODE_BIG_ENDIAN)
    for base, src, tail in ((CAVE, CAVE_ASM, 8), (CHOICE_CAVE, CHOICE_CAVE_ASM, 16), (INSECT_CAVE, INSECT_CAVE_ASM, 20),
                            (DLG_CAVE, dlg_asm(1), 20)):
        code = assemble(src, base)
        dis = list(md.disasm(code, base))
        assert len(dis) * 4 == len(code), f"cave at {base:#x} did not disassemble cleanly"
        lab = labels(src, base)
        assert len(code) == (max(lab.values()) - base) + tail, f"label/instruction count mismatch at {base:#x}"
        # rA = r0 means the constant 0 in addi/addis and in d(rA) loads: the cave must have no `li` (an addi with
        # rA = r0 disassembles as li), only `lis r9` for the table address, and no (r0) base
        for i in dis:
            assert i.mnemonic != "li" and (i.mnemonic != "lis" or i.op_str.startswith("r9")), f"{i.address:#x}: {i.mnemonic} {i.op_str}"
            assert "(r0)" not in i.op_str, f"{i.address:#x}: {i.mnemonic} {i.op_str}"
    assert assemble("bl 0x668b00", 0xb005c).hex() == "485b8aa5"
    import eboot_strings
    assert CHOICE_CAVE + len(assemble(CHOICE_CAVE_ASM, CHOICE_CAVE)) <= TABLE4_PX and TABLE4_PX + TABLE_N <= INSECT_CAVE
    assert INSECT_CAVE + len(assemble(INSECT_CAVE_ASM, INSECT_CAVE)) <= eboot_strings.STR_BASE, "relocated strings would overlap insect cave"
    assert sum(1 << i for i in CHOICE_LAYOUT_PATCHES) == CHOICE_HORIZ_MASK
    m4 = metrics4([(0.0, float(e)) for e in range(TABLE_N)])
    assert m4[62][1] == 62 and m4[8][1] == 8 and m4[52][1] == 52 and m4[142][1] == 142
    assert m4[0][1] == -1.0 and m4[1][1] == -1.0 and m4[13][1] == -1.0 and m4[114][1] == -1.0  # 　、ー ぁ stay fixed


if __name__ == "__main__":
    selfcheck()
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    elf_in = args.get("--elf", str(paths.WORK / "EBOOT.elf"))
    font = args.get("--font", str(paths.USRDIR / "system" / "bn3font.fnt"))
    out = Path(args.get("--out", str(paths.BUILD / "EBOOT.elf")))
    orient = None
    if "--orient" in args:  # diagnostics: --orient 0x217430=0,0x313798=3 (replaces MENU_PROPORTIONAL)
        orient = {int(k, 16): int(v) for k, v in (x.split("=") for x in args["--orient"].split(",") if x)}
    # --page-wait 1.25: timed dialogue pages stay up 1.25x as long (quarter steps 1.0..3.0); --outline off: plain dialogue
    q = (float(args.get("--page-wait", "1")) - 1) * 4
    quarters = round(q)
    assert abs(q - quarters) < 1e-9 and 0 <= quarters <= 8, "--page-wait must be 1.0 .. 3.0 in steps of 0.25"
    d, lab = build(elf_in, font, orient, quarters, outline=args.get("--outline", "on") != "off")
    if "--strings" in args:
        import eboot_strings
        n_in, n_rel = eboot_strings.apply(d, elf_in, eboot_strings.load_translations(args["--strings"]))
        print(f"EBOOT strings: {n_in} in place, {n_rel} relocated + repointed (verified: no other byte changed)")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(d)
    print(f"wrote {out} ({len(d)} bytes); cave labels: " + ", ".join(f"{k}={v:#x}" for k, v in lab.items()))
