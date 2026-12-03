"""Turn scan_text.py's --dump output into readable Japanese using translation/glyphs.tsv.

usage: python3 dump_text.py <strings.tsv> <glyphs.tsv> [--unique]
Output: file<TAB>offset<TAB>text, with 0x8001 as "/", 0x8002 as "▼". Vertical-form punctuation comes out as
its normal character (the table stores the plain character for both forms).
"""
import sys

CTRL = {0x8001: "/", 0x8002: "▼"}


def load_glyphs(path):
    g = {}
    for line in open(path, encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        if f[0].isdigit():
            g[int(f[0])] = f[1]
    return g


def decode(words, g):
    return "".join(CTRL.get(w) or g.get(w, f"<{w:x}>") for w in words)


def demo():
    g = {0: "　", 115: "あ", 25: "『"}
    assert decode([25, 115, 0x8001, 0, 115, 0x8002], g) == "『あ/　あ▼"
    assert decode([0x9999], g) == "<9999>"


if __name__ == "__main__":
    demo()
    strings, glyphs = sys.argv[1:3]
    unique = "--unique" in sys.argv
    g = load_glyphs(glyphs)
    seen = set()
    for line in open(strings):
        f, off, ws = line.rstrip("\n").split("\t")
        w = [int(x, 16) for x in ws.split()]
        if sum(1 for x in w if 0 < x <= 1833) < 5 or (unique and tuple(w) in seen):
            continue
        seen.add(tuple(w))
        print(f"{f.split('USRDIR/')[-1]}\t{off}\t{decode(w, g)}")
