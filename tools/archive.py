"""Named archives of Boku 3 (onmem/onmemdata.bin, onmem/ozicall.bin, onmemdata's subsys.bin, map_musi.bin, ...).

usage: python archive.py <file> [--check]   list the entries; --check: rebuild unchanged and require identical bytes

Layout (big-endian u32; docs/findings/other_text.md): n, then n x (offset, size, name offset); an unused slot is
(0, 0, 0). Entry data follows the table at 0x80 alignment, in table order; then the NUL-terminated names, in table
order, at 0x80 alignment (an unused slot still takes an empty name, one NUL byte); the file is padded with zeros
to 0x80. rebuild() writes exactly that layout, so an
unchanged rebuild is byte-identical to the original (checked for ozicall.bin and onmemdata.bin).
"""
import struct, sys
from pathlib import Path

ALIGN = 0x80


def parse(d):
    """[(name, data)] in table order; an unused slot is ("", None)."""
    n = struct.unpack_from(">I", d, 0)[0]
    out = []
    for i in range(n):
        o, s, no = struct.unpack_from(">III", d, 4 + 12 * i)
        if (o, s, no) == (0, 0, 0):
            out.append(("", None)); continue
        out.append((d[no:d.index(b"\0", no)].decode("ascii"), d[o:o + s]))
    return out


def build(entries):
    """Archive bytes for [(name, data or None)]."""
    n = len(entries)
    out = bytearray(4 + 12 * n)
    struct.pack_into(">I", out, 0, n)
    pos = []
    for name, data in entries:
        if data is None: pos.append(None); continue
        out += bytes(-len(out) % ALIGN)
        pos.append((len(out), len(data)))
        out += data
    out += bytes(-len(out) % ALIGN)
    for i, (name, data) in enumerate(entries):
        if data is not None:
            struct.pack_into(">III", out, 4 + 12 * i, pos[i][0], pos[i][1], len(out))
        out += name.encode("ascii") + b"\0"  # an unused slot still takes an empty name ("\0") in the names block
    out += bytes(-len(out) % ALIGN)
    return bytes(out)


def rebuild(d, replace):
    """Archive bytes with the named entries' data replaced ({name: bytes}); every other entry is kept as is."""
    entries = parse(d)
    names = {n for n, _ in entries}
    missing = set(replace) - names
    assert not missing, f"no entry named {sorted(missing)}"
    return build([(n, replace.get(n, data)) if data is not None else (n, None) for n, data in entries])


def demo():
    a = build([("a.bin", b"x" * 5), ("", None), ("bb.bin", b"yz")])
    assert parse(a) == [("a.bin", b"x" * 5), ("", None), ("bb.bin", b"yz")]
    assert len(a) % ALIGN == 0 and rebuild(a, {}) == a
    assert parse(rebuild(a, {"bb.bin": b"q" * 300}))[2] == ("bb.bin", b"q" * 300)


if __name__ == "__main__":
    demo()
    d = Path(sys.argv[1]).read_bytes()
    for i, (name, data) in enumerate(parse(d)):
        print(f"{i:3d} {name or '(unused)':22s} {len(data) if data is not None else 0:#9x}")
    if "--check" in sys.argv:
        assert rebuild(d, {}) == d, "an unchanged rebuild differs from the file"
        print("unchanged rebuild is byte-identical")
