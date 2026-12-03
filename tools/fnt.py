"""Decode system/bn3font.fnt (Boku no Natsuyasumi 3, PS3).

Layout: 128-byte fnt header, then a DDS (2048x2048, A8, 8bpp alpha) whose pixels are
Morton (Z-order) swizzled, as RSX textures usually are; the file name trails the data.
Glyphs are 32x32 cells, 32 per row in the left 1024 px; glyph index = row*32 + col.

usage: python3 fnt.py <bn3font.fnt> <out_dir>   -> font.png (unswizzled), sheet.png (indexed)
"""
import sys
import numpy as np
from PIL import Image, ImageDraw

N, CELL, COLS = 2048, 32, 32


def compact(v):
    """Take every other bit of v (bit 0, 2, 4, ...) and pack them together."""
    v = v & 0x55555555
    v = (v | (v >> 1)) & 0x33333333
    v = (v | (v >> 2)) & 0x0F0F0F0F
    v = (v | (v >> 4)) & 0x00FF00FF
    return (v | (v >> 8)) & 0x0000FFFF


def unswizzle(raw, n=N):
    i = np.arange(n * n, dtype=np.uint32)
    img = np.zeros((n, n), np.uint8)
    img[compact(i >> 1), compact(i)] = raw
    return img


def load(path):
    d = open(path, "rb").read()
    dds = d[0x80:]
    assert dds[:4] == b"DDS ", "expected a DDS header at 0x80"
    h, w = int.from_bytes(dds[12:16], "little"), int.from_bytes(dds[16:20], "little")
    assert (w, h) == (N, N), (w, h)
    return unswizzle(np.frombuffer(dds[128:128 + N * N], np.uint8))


def glyphs(img):
    """List of 32x32 arrays, index = glyph number."""
    rows = img[:, :COLS * CELL].reshape(N // CELL, CELL, COLS, CELL).swapaxes(1, 2)
    return list(rows.reshape(-1, CELL, CELL))


def demo():
    # Morton round trip on a small texture: swizzle a gradient, unswizzle it, get it back.
    n = 8
    src = np.arange(n * n, dtype=np.uint8).reshape(n, n)
    i = np.arange(n * n, dtype=np.uint32)
    raw = src[compact(i >> 1), compact(i)]
    assert (unswizzle(raw, n) == src).all()
    assert compact(np.uint32(0b0101)) == 0b11  # bits 0 and 2


if __name__ == "__main__":
    demo()
    img = load(sys.argv[1])
    out = sys.argv[2]
    Image.fromarray(img).save(f"{out}/font.png")
    g = glyphs(img)
    last = max(i for i, a in enumerate(g) if a.any())
    rows = last // COLS + 1
    sheet = Image.new("L", (COLS * 40 + 40, rows * 40), 0)
    dr = ImageDraw.Draw(sheet)
    for r in range(rows):
        dr.text((2, r * 40 + 12), str(r * COLS), fill=128)
        for c in range(COLS):
            sheet.paste(Image.fromarray(g[r * COLS + c]), (40 + c * 40, r * 40 + 4))
    sheet.save(f"{out}/sheet.png")
    print(f"glyphs 0..{last}, {sum(a.any() for a in g)} non-empty -> {out}/font.png, sheet.png")
