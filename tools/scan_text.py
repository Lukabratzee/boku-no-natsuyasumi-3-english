"""Find on-screen strings in Boku no Natsuyasumi 3 script data (map/*.bin.gzx etc).

Text is u16 big-endian glyph indices into system/bn3font.fnt (see fnt.py):
  0x0000          blank cell (full-width space)
  1..MAXG         glyph
  0x8001          line break (usually followed by 0x0000 as an indent)
  0x8002          page break / wait (inferred: common inside dialogue, not yet seen on screen)
  0x8000          end of string
Strings sit inline in the script bytecode, so they are found by walking back from each
0x8000 terminator while the words are text. ponytail: heuristic, replace with a real
opcode parser once the script format is known (it gives exact string starts).

usage: python3 scan_text.py <file-or-dir>... [--dump out.tsv]
  .gzx files are 4-byte little-endian size + gzip stream.
"""
import sys, os, zlib

MAXG = 1833
KANA = range(114, 290)          # hiragana + katakana block in the font (approx.)


def load(path):
    d = open(path, "rb").read()
    return zlib.decompress(d[4:], 31) if path.endswith(".gzx") else d


def is_text(w):
    return w <= MAXG or w in (0x8001, 0x8002)


def strings(d, min_glyphs=2):
    """Yield (offset, [u16 words]) for each string ending in 0x8000."""
    pos = d.find(b"\x80\x00")
    while pos != -1:
        words, i = [], pos - 2
        while i >= 0:
            w = int.from_bytes(d[i:i + 2], "big")
            if not is_text(w):
                break
            words.append(w)
            i -= 2
        words.reverse()
        while words and words[0] == 0:          # leading zeros are padding/opcode args
            words.pop(0)
        glyphs = [w for w in words if 0 < w <= MAXG]
        if len(glyphs) >= min_glyphs and any(w in KANA for w in glyphs):
            yield pos - 2 * len(words), words
        pos = d.find(b"\x80\x00", pos + 1)


def demo():
    # script bytes, then 『大きな』 style string with a line break + indent, then terminator
    # (prefix copied from M_A01000 at 0x810: opcode word 0x1801, zero args)
    d = bytes.fromhex("1801 0000 0000 0019 0158 007e 8001 0000 009b 001a 8000 0000")
    got = list(strings(d))
    assert got == [(6, [0x19, 0x158, 0x7e, 0x8001, 0, 0x9b, 0x1a])], got
    assert list(strings(bytes.fromhex("12345678 8000"))) == []   # no kana -> not text


if __name__ == "__main__":
    demo()
    args = sys.argv[1:]
    dump = None
    if "--dump" in args:
        k = args.index("--dump"); dump = open(args[k + 1], "w"); del args[k:k + 2]
    files = []
    for a in args:
        files += sorted(os.path.join(r, f) for r, _, fs in os.walk(a) for f in fs) if os.path.isdir(a) else [a]
    total_s = total_g = 0
    for f in files:
        try:
            d = load(f)
        except Exception as e:
            print(f"skip {f}: {e}", file=sys.stderr); continue
        ss = list(strings(d))
        g = sum(sum(1 for w in s if 0 < w <= MAXG) for _, s in ss)
        if ss:
            print(f"{len(ss):5d} strings {g:7d} glyphs  {f}")
        total_s += len(ss); total_g += g
        if dump:
            for off, s in ss:
                dump.write(f"{f}\t{off:#x}\t{' '.join(f'{w:x}' for w in s)}\n")
    print(f"TOTAL {total_s} strings, {total_g} glyphs in {len(files)} files")
