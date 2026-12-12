"""USRDIR/index/bn3.idx: the game's file table (one record per file/folder, with each file's size).

usage: python bn3idx.py [<bn3.idx>]   list record counts and check every uniquely named game file's size

Layout (big-endian u32): "DFI\\0", 2, 0, 0, then 16-byte records (kind, name offset, sector, size) up to the names.
kind >> 16 = 1 for a folder, 0 for a file; the name offset is relative to the record itself; size = the file's
size in bytes (the .gzx file size for compressed files). All 4,315 uniquely named files match their originals.
The game sizes its load buffers from these records: onmem/onmemdata.bin grown by 0x980 bytes with an unchanged
record hung the game at boot. So install.py keeps the record of every replaced file at the new file's size.
"""
import struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import paths  # noqa: E402


def records(idx):
    """[(record offset, kind, name, sector, size)] up to the names area."""
    out, o = [], 16
    while o + 16 <= len(idx):
        kind, noff, sector, size = struct.unpack_from(">IIII", idx, o)
        p = o + noff
        if not 0 < p < len(idx): break
        name = idx[p:idx.find(b"\0", p)]
        if not name or not all(32 <= c < 127 for c in name): break
        out.append((o, kind, name.decode("ascii"), sector, size))
        o += 16
    return out


def with_sizes(idx, changes):
    """bn3.idx bytes with file sizes changed; changes = {(file name, old size): new size}. Each key must match
    exactly one file record (names repeat across folders, so the old size is part of the key)."""
    out = bytearray(idx)
    files = [r for r in records(idx) if r[1] >> 16 == 0]
    for (name, old), new in changes.items():
        hits = [r for r in files if r[2] == name and r[4] == old] or [r for r in files if r[2] == name]
        assert len(hits) == 1, f"bn3.idx: {len(hits)} records for {name} of size {old:#x}"
        struct.pack_into(">I", out, hits[0][0] + 12, new)
    return bytes(out)


def disc_size_ok(idx, name, size):
    """True if the disc's table has a file record `name` of `size` bytes (or no record of that name at all).
    Use with the *original* bn3.idx to check that a file about to be treated as a disc original really is one: on
    21 Nov 2026 six diary pages were overwritten in the game copy without a backup, later kept as .orig, and the
    3 Dec release patch was built against them (GitHub issue #1)."""
    sizes = [r[4] for r in records(idx) if r[1] >> 16 == 0 and r[2] == name]
    return not sizes or size in sizes


def demo():
    names = b"a.bin\0"
    idx = bytearray(b"DFI\0" + struct.pack(">III", 2, 0, 0) + struct.pack(">IIII", 1, 16, 7, 0x10)) + names
    assert records(bytes(idx)) == [(16, 1, "a.bin", 7, 0x10)]
    assert records(with_sizes(bytes(idx), {("a.bin", 0x10): 0x20}))[0][4] == 0x20
    assert disc_size_ok(bytes(idx), "a.bin", 0x10) and not disc_size_ok(bytes(idx), "a.bin", 0x11)
    assert disc_size_ok(bytes(idx), "b.bin", 5)


if __name__ == "__main__":
    demo()
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else paths.USRDIR / "index" / "bn3.idx"
    recs = records(p.read_bytes())
    files = [r for r in recs if r[1] >> 16 == 0]
    print(f"{len(recs)} records: {len(files)} files, {len(recs) - len(files)} folders")
