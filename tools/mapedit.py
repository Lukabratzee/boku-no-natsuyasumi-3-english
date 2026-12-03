"""Replace a text item in a Boku 3 map file with text of any length, rebuilding the tables that locate it.

usage: python mapedit.py <in.bin.gzx> <out.bin.gzx> <entry_id_hex> <item_index> "<text>" [<entry> <item> "<text>" ...]
       python mapedit.py <in.bin.gzx> <out.bin.gzx> --tsv edits.tsv   (entry <TAB> item <TAB> text per line)
  text: ASCII letters/digits/punctuation as in poke.py, {n} = glyph n, | = line break (0x8001),
        <pXXX> = page break with argument XXX (0x8002 XXX, hex), <qXXX> = page end 0x800b XXX (its argument word is
        consumed like 0x8002's: findings/renderer.md), <XXXX> = raw control word (hex, e.g. <8003>).
  The text item is padded to 16 bytes. Then: later items in the entry move (item offset list updated), the entry's
  size and later entries' offsets (event-section table) change, the event section's size changes, and later
  sections are re-placed at 0x80 alignment (file header table updated). Nothing else in the file is touched.
Layout: tools/mapfile.py, docs/findings/script.md.
"""
import re, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mapfile, paths, poke  # noqa: E402

EVENT = 1          # index of the event section in the file header table
ALIGN_SEC, ALIGN_ITEM = 0x80, 0x10


def encode_text(s):
    words = []
    for tok in re.findall(r"<[pq][0-9a-fA-F]+>|<[0-9a-fA-F]{4}>|\{\d+\}|\||.", s):
        if tok == "|": words.append(0x8001)
        elif tok.startswith("<p"): words += [0x8002, int(tok[2:-1], 16)]
        elif tok.startswith("<q"): words += [0x800b, int(tok[2:-1], 16)]
        elif tok.startswith("<"): words.append(int(tok[1:-1], 16))
        else: words += poke.encode(tok)
    words.append(0x8000)
    b = struct.pack(">%dH" % len(words), *words)
    return b + bytes(-len(b) % ALIGN_ITEM)


SCALE, CELL_W, MAX_W = 30.4, 43.6, 1120  # 720p dialogue: glyph size, fixed cell width, usable line width (px)


def line_widths(blob, font=None):
    """Pixel width of each line of an encoded text, as the patched renderer draws it (orientation 3)."""
    import build_eboot
    global _METRICS
    if "_METRICS" not in globals(): _METRICS = build_eboot.metrics(font or paths.USRDIR / "system" / "bn3font.fnt")
    ws = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
    while ws and ws[-1] == 0: ws.pop()
    if ws and ws[-1] == 0x8001: ws[-1] = 0x8000
    widths, w, k = [], 0.0, 0
    while k < len(ws) and ws[k] != 0x8000:
        g = ws[k]
        if g in (0x8001, 0x8002, 0x800b):
            widths.append(round(w)); w = 0.0
            k += 2 if g in (0x8002, 0x800b) else 1
            continue
        if g < 0x8000:
            e = g if g < 128 else g - build_eboot.HI_FIRST + 128
            adv = _METRICS[e][1] if 0 <= e < build_eboot.TABLE_N and (g < 128 or g >= build_eboot.HI_FIRST) else -1
            w += adv * SCALE if adv >= 0 else CELL_W
        k += 1
    widths.append(round(w))
    return widths


def put32(d, o, v): struct.pack_into(">I", d, o, v)


def replace_in_entry(entry, index, blob):
    """Return a standalone event entry (u32 n, n item offsets, items) with item `index` replaced by `blob`;
    the offsets of later items move by the size difference. Used for map entries and onmem/ozicall.bin's EV*.bin."""
    start, end = mapfile.items(entry, 0, len(entry))[index]
    assert start, "item is empty"
    delta = len(blob) - (end - start)
    assert delta % ALIGN_ITEM == 0
    e = bytearray(entry[:start]) + blob + entry[end:]
    for i in range(mapfile.u32(e, 0)):  # item offsets (relative to the entry)
        o = mapfile.u32(e, 4 + 4 * i)
        if o >= end and o != 0: put32(e, 4 + 4 * i, o + delta)
    return bytes(e)


def replace_item(d, entry_id, index, blob, nth=0):
    """Return new file bytes with item `index` of event entry `entry_id` replaced by `blob`. Some map files hold
    several entries with the same id (separate copies, 470 in 63 files): nth = which one (0 = the first)."""
    secs = mapfile.sections(d)
    so, ss = secs[EVENT]
    ents = mapfile.entries(d, so, ss)
    k = [i for i, e in enumerate(ents) if e[0] == entry_id][nth]
    eid, esize, eoff = ents[k]
    # 1. event section bytes with the entry rebuilt, the entry table updated
    sec = bytearray(d[so:so + ss])
    entry = replace_in_entry(bytes(sec[eoff:eoff + esize]), index, blob)
    delta = len(entry) - esize
    sec[eoff:eoff + esize] = entry
    for i, (oid, osize, ooff) in enumerate(ents):  # entry table (id, size, offset relative to the section)
        if i == k: put32(sec, 4 + 12 * i + 4, osize + delta)
        elif ooff > eoff: put32(sec, 4 + 12 * i + 8, ooff + delta)
    # 2. re-place the sections
    return replace_section(d, EVENT, bytes(sec))


def replace_section(d, index, body):
    """Return section-table file bytes (map files, title/nameentry, submenu/*) with section `index` replaced by
    `body`: every section is re-placed in offset order at 0x80 alignment and the header table rewritten."""
    secs = mapfile.sections(d)
    order = sorted((o, i) for i, (o, s) in enumerate(secs) if s)
    assert order[0][0] >= ALIGN_SEC and secs[index][1], "no such section"
    out = bytearray(d[:ALIGN_SEC])
    for o, i in order:
        b = body if i == index else d[o:o + secs[i][1]]
        out += bytes(-len(out) % ALIGN_SEC)
        put32(out, 4 + 8 * i, len(out))
        put32(out, 8 + 8 * i, len(b))
        out += b
    out += bytes(-len(out) % ALIGN_SEC)
    return bytes(out)


def demo():
    assert encode_text("Hi|A<p106>") == bytes.fromhex("00450060 8001003e 80020106 8000") + bytes(2)  # H=69 i=96 A=62
    assert encode_text("A<q8>A") == bytes.fromhex("003e800b 0008003e 8000") + bytes(6)  # 0x800b + argument word


if __name__ == "__main__":
    demo()
    src, dst, *edits = sys.argv[1:]
    if edits[:1] == ["--tsv"]:  # lines: entry_id_hex <TAB> item_index <TAB> text  (# = comment)
        edits = [f for line in Path(edits[1]).read_text(encoding="utf-8").splitlines()
                 if line.strip() and not line.startswith("#") for f in line.split("\t")[:3]]
    raw = Path(src).read_bytes()
    gz = raw[4:7] == b"\x1f\x8b\x08"
    d = mapfile.load(src)
    n0 = len(d)
    for eid, idx, text in zip(edits[::3], edits[1::3], edits[2::3]):
        blob = encode_text(text)
        ws = line_widths(blob)
        flag = "  <-- TOO WIDE" if max(ws) > MAX_W else ""
        print(f"entry {eid} item {idx}: {len(blob)} bytes, line widths {ws} px{flag}")
        d = replace_item(d, int(eid, 16), int(idx), blob)
    # sanity: re-parse
    secs = mapfile.sections(d)
    assert secs[-1][0] + secs[-1][1] <= len(d)
    Path(dst).write_bytes(poke.pack(bytearray(d), gz, poke.gzip_header(raw)) if gz else d)
    print(f"wrote {dst}: {n0:#x} -> {len(d):#x} bytes")
