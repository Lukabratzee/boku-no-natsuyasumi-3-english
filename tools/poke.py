"""Overwrite glyphs in place in a Boku 3 data file (.gzx or raw), for test builds.

usage: python3 poke.py <in> <out> <offset> <ascii text> [<offset> <text> ...]
  offset = byte offset of the first glyph in the *decompressed* data (as scan_text.py reports).
  Text is written as u16 BE glyph indices: A-Z -> 62.., a-z -> 88.., 0-9 -> 52.., space -> 0,
  . , : ; ? ! / ' - -> the horizontal-safe glyphs 4 3 6 7 8 9 15 20 30; {n} = glyph n (e.g. {1591} for the
  horizontal ellipsis).
  Same length only: nothing moves, so no pointers/sizes change.
"""
import re, sys, zlib

PUNCT = {
    " ": 0, ",": 3, ".": 4, ":": 6, ";": 7, "?": 8, "!": 9, "/": 15, "'": 20,
    "+": 29, "-": 30, "%": 40, "#": 41, "&": 42, "*": 43, "@": 44,
    "~": 1590, "(": 1592, ")": 1593,
}


def glyph(ch):
    if "A" <= ch <= "Z": return 62 + ord(ch) - 65
    if "a" <= ch <= "z": return 88 + ord(ch) - 97
    if "0" <= ch <= "9": return 52 + ord(ch) - 48
    if ch in PUNCT: return PUNCT[ch]
    raise ValueError(f"no glyph for {ch!r}")


def encode(text):
    """Glyph list for text; {n} inserts glyph n."""
    return [int(t[1:-1]) if t.startswith("{") else glyph(t) for t in re.findall(r"\{\d+\}|.", text)]


def unpack(raw, gz):
    return bytearray(zlib.decompress(raw[4:], 31) if gz else raw)


def gzip_header(raw):
    """The original gzip header (10 bytes + NUL-terminated file name when FNAME is set), kept as-is."""
    g = raw[4:]
    assert g[:3] == b"\x1f\x8b\x08" and not g[3] & ~0x08, f"unexpected gzip flags {g[3]:#x}"
    return g[:g.index(b"\0", 10) + 1] if g[3] & 0x08 else g[:10]


def pack(d, gz, header=b"\x1f\x8b\x08\x00\0\0\0\0\x00\x03"):
    """.gzx = u32 little-endian uncompressed size + gzip stream (header reused from the original)."""
    if not gz:
        return bytes(d)
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    body = c.compress(bytes(d)) + c.flush()
    tail = zlib.crc32(d).to_bytes(4, "little") + (len(d) & 0xffffffff).to_bytes(4, "little")
    return len(d).to_bytes(4, "little") + header + body + tail


def poke(d, off, text):
    for k, g in enumerate(encode(text)):
        old = int.from_bytes(d[off + 2 * k: off + 2 * k + 2], "big")
        assert old <= 1833, f"word at {off + 2 * k:#x} is {old:#x}, not a glyph: string shorter than text?"
        d[off + 2 * k: off + 2 * k + 2] = g.to_bytes(2, "big")


def demo():
    assert [glyph(c) for c in "AZaz09 "] == [62, 87, 88, 113, 52, 61, 0]
    assert encode("It's {1591}!") == [70, 107, 20, 106, 0, 1591, 9]
    assert encode("(A+B) & 50%~") == [1592, 62, 29, 63, 1593, 0, 42, 0, 57, 52, 40, 1590]
    d = bytearray.fromhex("1801 0158 007e 8000")
    poke(d, 2, "OK")
    assert d.hex() == "1801" + "004c" + "0048" + "8000", d.hex()  # O=62+14, K=62+10
    raw = pack(d, True)
    assert unpack(raw, True) == d and int.from_bytes(raw[:4], "little") == len(d)
    named = pack(d, True, b"\x1f\x8b\x08\x08\0\0\0\0\x00\x0bx.bin\0")
    assert gzip_header(named) == b"\x1f\x8b\x08\x08\0\0\0\0\x00\x0bx.bin\0" and unpack(named, True) == d


if __name__ == "__main__":
    demo()
    src, dst, *edits = sys.argv[1:]
    raw = open(src, "rb").read()
    gz = raw[4:7] == b"\x1f\x8b\x08"  # by content, so a backup named .gzx.orig works too
    d = unpack(raw, gz)
    n = len(d)
    for off, text in zip(edits[::2], edits[1::2]):
        poke(d, int(off, 0), text)
    assert len(d) == n
    open(dst, "wb").write(pack(d, gz, gzip_header(raw)) if gz else bytes(d))
    print(f"wrote {dst}")
