"""Parse Boku 3 map files (map/M_*.bin.gzx): section table, the event section's entries and their item lists.

usage: python mapfile.py <M_xxx.bin.gzx> [--items] [--glyphs translation/glyphs.tsv]

Layout found so far (big-endian u32 unless noted; see docs/findings/script.md):
  file header: u32 n_sections (14), then n x (offset, size); sections are 0x80-aligned.
  section 1 (index 1, offset 0x1c00 in M_D03000) = event data:
    u32 n_entries, then n x (id, size, offset) - offsets relative to the section;
    entry: u32 n_items, then n x u32 item offsets (relative to the entry), then the items.
  items are script chunks, SGXD voice-clip headers ("SGXD", little-endian fields) or glyph text (u16 BE, 0x8000 end);
  an item offset of 0 = no item (e.g. an unvoiced line has no SGXD header before its text).
  All 586 map files parse; 21,339 text items (the heuristic scan finds no other real text in map/).
"""
import struct, sys, zlib
from pathlib import Path


def load(path):
    raw = Path(path).read_bytes()
    return zlib.decompress(raw[4:], 31) if raw[4:7] == b"\x1f\x8b\x08" else raw


def u32(d, o): return struct.unpack_from(">I", d, o)[0]


def sections(d):
    n = u32(d, 0)
    return [(u32(d, 4 + 8 * i), u32(d, 8 + 8 * i)) for i in range(n)]


def entries(d, sec_off, sec_size):
    n = u32(d, sec_off)
    out = []
    for i in range(n):
        eid, size, off = struct.unpack_from(">III", d, sec_off + 4 + 12 * i)
        out.append((eid, size, off))
    return out


def items(d, ent_off, ent_size):
    """(start, end) per item, relative to the entry; offset 0 = no item (start = end = 0)."""
    n = u32(d, ent_off)
    offs = [u32(d, ent_off + 4 + 4 * i) for i in range(n)]
    starts = sorted(set(o for o in offs if o) | {ent_size})
    return [(o, starts[starts.index(o) + 1]) if o else (0, 0) for o in offs]


def classify(blob):
    if not blob: return "none"
    if blob[:4] == b"SGXD": return "sgxd"
    if len(blob) >= 4 and len(blob) % 2 == 0:
        ws = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
        while ws and ws[-1] == 0: ws.pop()
        # glyphs (<= 1833) and control codes only, ending in 0x8000 (end) or 0x8001 (a few items, e.g. in the haiku
        # minigame, end with a line break and run on into the next item); at least one glyph or a name placeholder.
        # Code never passes: its opcode words (0x1505, 0x0706, ...) are far above 1833.
        if ws and ws[-1] in (0x8000, 0x8001) and 0x8000 not in ws[:-1] \
                and all(w <= 1833 or 0x8001 <= w <= 0x800f for w in ws[:-1]) \
                and any(0 < w <= 1833 or w == 0x8003 for w in ws):
            return "text"
    return "code"


def records(body):
    """Records of a menu-string section (title/nameentry sections 1, 2, 6): glyph words, each record ended by
    0x8001, no 0x8000; the section size is exactly the data. Returns [[words], ...] without the 0x8001s."""
    assert len(body) % 2 == 0, "odd section size"
    ws = struct.unpack(">%dH" % (len(body) // 2), body)
    assert ws and ws[-1] == 0x8001 and 0x8000 not in ws, "not a 0x8001-separated record list"
    out, cur = [], []
    for w in ws:
        if w == 0x8001: out.append(cur); cur = []
        else: cur.append(w)
    return out


def join_records(recs):
    return b"".join(struct.pack(">%dH" % (len(r) + 1), *r, 0x8001) for r in recs)


def strings(body):
    """Strings of a string-list section (submenu/item/item.bin.gzx sections 5, 6, 7; ItemItem/ItemCap/... .bms):
    glyph words, each string ended by 0x8000, 0x8001 = line break inside; the section size is exactly the data.
    Returns [[words], ...] without the 0x8000s (an empty string = []); strings are addressed by index."""
    assert len(body) % 2 == 0, "odd section size"
    ws = struct.unpack(">%dH" % (len(body) // 2), body)
    assert ws and ws[-1] == 0x8000, "not a 0x8000-terminated string list"
    out, cur = [], []
    for w in ws:
        if w == 0x8000: out.append(cur); cur = []
        else: cur.append(w)
    return out


def join_strings(strs):
    return b"".join(struct.pack(">%dH" % (len(s) + 1), *s, 0x8000) for s in strs)


def glyph_names(path):
    names = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines()[1:]:
        f = line.split("\t")
        if len(f) > 1 and f[0].isdigit(): names[int(f[0])] = f[1]
    return names


def text_of(blob, names):
    ws = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
    while ws and ws[-1] == 0: ws.pop()
    out, k = [], 0
    while k < len(ws) and ws[k] != 0x8000:
        w = ws[k]
        if w == 0x8001: out.append("/")
        elif w == 0x8002: out.append(f"<p{ws[k + 1]:x}>"); k += 1
        elif w == 0x800b: out.append(f"<q{ws[k + 1]:x}>"); k += 1
        elif w > 0x8000: out.append(f"<{w:x}>")
        else: out.append(names.get(w, f"[{w}]"))
        k += 1
    return "".join(out)


if __name__ == "__main__":
    path = sys.argv[1]
    show_items = "--items" in sys.argv
    gpath = sys.argv[sys.argv.index("--glyphs") + 1] if "--glyphs" in sys.argv else "translation/glyphs.tsv"
    names = glyph_names(gpath)
    d = load(path)
    secs = sections(d)
    print(f"{path}: {len(d):#x} bytes, {len(secs)} sections")
    for i, (o, s) in enumerate(secs):
        if s: print(f"  section {i:2d}: {o:#08x} +{s:#x}")
    so, ss = secs[1]
    for eid, esize, eoff in entries(d, so, ss):
        base = so + eoff
        its = items(d, base, esize)
        kinds = [classify(d[base + a:base + b]) for a, b in its]
        print(f"  entry id {eid:#x} @ {base:#x} +{esize:#x}: {len(its)} items "
              f"({kinds.count('text')} text, {kinds.count('sgxd')} sgxd, {kinds.count('code')} code)")
        if show_items:
            for k, ((a, b), kind) in enumerate(zip(its, kinds)):
                if kind == "none":
                    print(f"    [{k:2d}] -"); continue
                blob = d[base + a:base + b]
                if kind == "text": desc = text_of(blob, names)
                elif kind == "sgxd": desc = "SGXD " + blob[blob.find(b"NAME") + 32:].split(b"\0")[0].decode("ascii", "replace")
                else: desc = blob[:24].hex(" ", 4)
                print(f"    [{k:2d}] {base + a:#08x} +{b - a:#5x} {kind:4s} {desc}")
