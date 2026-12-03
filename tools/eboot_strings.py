"""Japanese UTF-8 strings in the EBOOT (system-dialog messages, insect name parts, ...): export, and in-place
replacement for build_eboot.py.

usage: python eboot_strings.py export [--elf work/EBOOT.elf] [--out <work>/script/eboot_strings.tsv]
          -> addr, capacity (bytes before the NUL), pointers to the start, safe (yes/no), Japanese (\\n escaped)
       translations: <addr hex> <TAB> English   (\\n = new line); applied by `build_eboot.py --strings <tsv>`.

A string is listed if it lies in the data area 0x1001c3e8-0x100b2608, starts after a NUL, is valid UTF-8 and
contains kana/kanji. It is **safe** to replace in place when (checked on the original ELF):
  - at least one aligned 32-bit word in the file equals its start address (so it is reached through a pointer),
  - no aligned word points inside it (start+1 .. its NUL): no other string shares its tail,
  - no address built in code (lis + addi/ori/load/store within 16 instructions) points inside it.
In place: the English is written at the same address (UTF-8, at most the original byte length), the rest of
the old bytes up to the old NUL set to NUL; no pointer changes. Relocated (longer English, or a string that shares
bytes with another): written at 0x669100.. (the free zero gap after build_eboot's cave, segment 1 extended over it)
and every aligned pointer to its start changed; allowed only when all those pointers lie in data segments and no
code-built address equals its start; the old bytes stay, so strings pointing into them still work. apply() checks
that nothing else changed. Shown by the PS3 system dialogs (system font): Latin works there. Proven in RPCS3 with the autosave
notice at 0x1002ed10 (docs/findings/other_text.md).
"""
import collections, re, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mapfile, paths, poke, ppc  # noqa: E402

AREA = (0x1001c3e8, 0x100b2608)
JP = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff\uff01-\uff5e]")


def code_addresses(e):
    """Counter of absolute addresses built by lis rX + addi/ori/d-form(rX) within 16 instructions."""
    out, W = collections.Counter(), e.words
    for k, w in enumerate(W):
        if w >> 26 != 15 or (w >> 16) & 31: continue  # lis = addis rD, 0, imm
        rd, hi = (w >> 21) & 31, (w & 0xffff) << 16
        for x in W[k + 1:k + 17]:
            if (x >> 16) & 31 != rd: continue
            op, lo = x >> 26, x & 0xffff
            if op == 24: out[hi | lo] += 1  # ori
            elif op in (14, 32, 34, 36, 38, 40, 44, 48, 50):  # addi, lwz, lbz, stw, stb, lhz, sth, lfs, lfd
                out[(hi + lo - (0x10000 if lo & 0x8000 else 0)) & 0xffffffff] += 1
    return out


def strings(e):
    """[(addr, capacity, pointers, safe, text)] for the Japanese UTF-8 strings of the data area."""
    d = e.data
    words = collections.Counter(struct.unpack_from(">%dI" % (len(d) // 4), d, 0))
    code = code_addresses(e)
    o0, o1 = e.v2o(AREA[0]), e.v2o(AREA[1])
    out, i = [], o0
    while i < o1:
        j = d.find(b"\0", i, o1)
        if j < 0: break
        b = d[i:j]
        if b and (i == o0 or d[i - 1] == 0):
            try: t = b.decode("utf-8")
            except UnicodeDecodeError: t = None
            if t and JP.search(t) and all(c == "\n" or c.isprintable() for c in t):
                va, n = e.o2v(i), len(b)
                inside = any(words.get(a) or code.get(a) for a in range(va + 1, va + n + 1))
                out.append((va, n, words.get(va, 0), words.get(va, 0) > 0 and not inside, t))
        i = j + 1
    return out


# Glyph-word menu tables in the EBOOT data (record lists as in mapfile.records), each reached through exactly one
# data pointer with no code-built address into it; only tables whose screen can be checked are listed:
#   name: (start, slot bytes up to the next table, record count)
# settings = the settings menu (title-menu 設定 and the submenu desk's 設定 both read it; submenu/config is NOT read).
# Same region, not listed: 0x100b2c00 clothes and 0x100b2c40 insect-cage messages (screens not reachable yet),
# 0x100b2aee/0x100b2b00 release prompt (one pointer lies in segment 1; shared tail), 0x100b2dc0 character grid.
GLYPH_TABLES = {"settings": (0x100b2d40, 0x80, 10), "clothes": (0x100b2c00, 0x40, 5)}
# Standalone 0x8000-terminated glyph strings in the EBOOT data (yesno = はい|いいえ at 0x100a4530, pointer at 0x6772c4;
# cage_msg = 11-part insect-cage/specimen prompt list at 0x100b2c40, pointer at 0x680d70): name: (start, slot bytes).
GLYPH_STRINGS = {"yesno": (0x100a4530, 0x10), "cage_msg": (0x100b2c40, 0x100)}
# Multi-string 0x8000-terminated lists in the EBOOT data (cage_catch = 5 field bug-catching prompts at 0x100b2b00,
# pointer at 0x680fb4): name: (start, slot bytes, string count).
GLYPH_STRING_LISTS = {"cage_catch": (0x100b2b00, 0x100, 5)}


def glyph_string_lists(e):
    """{name: (start, slot, pointer file offset, strings)} for 0x8000-terminated string lists in EBOOT data."""
    code = code_addresses(e)
    out = {}
    for name, (va, slot, n) in GLYPH_STRING_LISTS.items():
        ptrs = pointer_offsets(e, va)
        assert len(ptrs) == 1 and e.o2v(ptrs[0]) >= 0x670000, f"{name}: not exactly one data pointer"
        assert not any(code.get(a) for a in range(va, va + slot)), f"{name}: a code-built address points into it"
        o = e.v2o(va)
        ws = struct.unpack(">%dH" % (slot // 2), e.data[o:o + slot])
        end = max(i for i, w in enumerate(ws) if w == 0x8000) + 1
        assert not any(ws[end:]), f"{name}: slot not zero after the data"
        strs = mapfile.strings(e.data[o:o + 2 * end])
        assert len(strs) == n, f"{name}: {len(strs)} strings, expected {n}"
        out[name] = (va, slot, ptrs[0], strs)
    return out


def glyph_strings(e):
    """{name: (start, slot, pointer file offset, words)} for standalone 0x8000-terminated EBOOT glyph strings."""
    code = code_addresses(e)
    out = {}
    for name, (va, slot) in GLYPH_STRINGS.items():
        ptrs = pointer_offsets(e, va)
        assert len(ptrs) == 1 and e.o2v(ptrs[0]) >= 0x670000, f"{name}: not exactly one data pointer"
        assert not any(code.get(a) for a in range(va, va + slot)), f"{name}: a code-built address points into it"
        o = e.v2o(va)
        ws = struct.unpack(">%dH" % (slot // 2), e.data[o:o + slot])
        end = ws.index(0x8000)
        assert not any(ws[end + 1:]), f"{name}: slot not zero after 0x8000"
        out[name] = (va, slot, ptrs[0], list(ws[:end + 1]))
    return out


def glyph_tables(e):
    """{name: (start, slot, pointer file offset, records)}; asserts the structure each table is edited under."""
    code = code_addresses(e)
    out = {}
    for name, (va, slot, n) in GLYPH_TABLES.items():
        ptrs = pointer_offsets(e, va)
        assert len(ptrs) == 1 and e.o2v(ptrs[0]) >= 0x670000, f"{name}: not exactly one data pointer"
        assert not any(code.get(a) for a in range(va, va + slot)), f"{name}: a code-built address points into it"
        o = e.v2o(va)
        ws = struct.unpack(">%dH" % (slot // 2), e.data[o:o + slot])
        end = max(i for i, w in enumerate(ws) if w == 0x8001) + 1
        assert not any(ws[end:]), f"{name}: slot not zero after the data"
        recs = mapfile.records(e.data[o:o + 2 * end])
        assert len(recs) == n, f"{name}: {len(recs)} records, expected {n}"
        out[name] = (va, slot, ptrs[0], recs)
    return out


SCRIPT_KEY = re.compile(r"[0-9a-f]{10}|[A-Za-z_]\w*:\S+")  # script.py keys: uid, or FILE:entry:item / list:index


def eboot_key(k):
    """The EBOOT key of a translation-file key: string address (int) for 0x... (or bare hex of other than 10
    digits: 10 hex digits is a script uid), "table:index" for a GLYPH_TABLES / GLYPH_STRING_LISTS entry, "name" for
    GLYPH_STRINGS, else None."""
    if k in GLYPH_STRINGS: return k
    tab = re.fullmatch(r"([a-z_]+):(\d+)", k)
    if tab and (tab[1] in GLYPH_TABLES or tab[1] in GLYPH_STRING_LISTS): return k
    if re.fullmatch(r"0x[0-9a-fA-F]+", k) or (re.fullmatch(r"[0-9a-fA-F]+", k) and len(k) != 10): return int(k, 16)
    return None


def load_translations(tsv):
    """{key: English}; key = string address (int) or "table:index" (GLYPH_TABLES record). Script keys (a combined
    translation file: script.py imports those) are skipped; any other key is an error."""
    tr = {}
    for n, line in enumerate(Path(tsv).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"): continue
        f = line.split("\t")
        k = eboot_key(f[0])
        if k is None:
            assert SCRIPT_KEY.fullmatch(f[0]), f"{tsv}:{n}: bad key {f[0]!r}"
            continue
        if len(f) >= 2 and f[1].strip(): tr[k] = f[1].replace("\\n", "\n")
    return tr


STR_BASE, STR_END = 0x669a80, 0x670000  # relocated strings: free zero gap after build_eboot's caves and tables (segment 1)
SEG1_VADDR = 0x10000                     # file offset = vaddr - 0x10000 in segment 1


def pointer_offsets(e, va):
    """File offsets of the aligned 32-bit words equal to va."""
    b = struct.pack(">I", va)
    return [m.start() for m in re.finditer(re.escape(b), e.data) if m.start() % 4 == 0]


def apply(d, elf_path, tr):
    """Write translations {addr: English} into the ELF bytes d (bytearray, same layout as elf_path).
    English that fits (and the string is safe in place) is written in place; longer English, or a string that
    shares bytes with another, is relocated to STR_BASE.. and every pointer to its start is changed; the old bytes
    stay as they were, so a string that points into them keeps working. Returns (in place, relocated)."""
    e = ppc.Elf(str(elf_path))
    known = {va: (n, safe) for va, n, ptrs, safe, t in strings(e)}
    code = code_addresses(e)
    before = bytes(d)
    allowed, cur, n_in, n_rel = [], STR_BASE, 0, 0
    tables = {k: v for k, v in tr.items() if isinstance(k, str) and ":" in k and k.split(":")[0] in GLYPH_TABLES}
    glists = {k: v for k, v in tr.items() if isinstance(k, str) and ":" in k and k.split(":")[0] in GLYPH_STRING_LISTS}
    gstrs = {k: v for k, v in tr.items() if isinstance(k, str) and k in GLYPH_STRINGS}
    def enc_lines(text):
        ws = []
        for j, line in enumerate(text.split("|")):
            if j: ws.append(0x8001)
            ws += [1834 if w == 0 else w for w in poke.encode(line)]
        return ws
    if gstrs:
        import mapedit
        gs = glyph_strings(e)
        for name in sorted(gstrs):
            va, slot, ptr, orig_ws = gs[name]
            if name == "yesno":
                blob = mapedit.encode_text(gstrs[name])
            else:
                ws = enc_lines(gstrs[name]) + [0x8000]
                assert ws.count(0x8001) == orig_ws.count(0x8001), f"{name}: part count differs from original"
                blob = struct.pack(">%dH" % len(ws), *ws)
            o = e.v2o(va)
            assert before[o:o + slot] == e.data[o:o + slot], f"{name}: bytes differ from the original EBOOT"
            if len(blob) <= slot:
                d[o:o + slot] = blob + bytes(slot - len(blob)); allowed.append((o, o + slot)); n_in += 1
                continue
            cur = (cur + 15) & ~15
            assert cur + len(blob) <= STR_END, "no room left for relocated strings"
            so = cur - SEG1_VADDR
            assert d[so:so + len(blob)] == bytes(len(blob)), "relocation area not empty"
            d[so:so + len(blob)] = blob; allowed.append((so, so + len(blob)))
            struct.pack_into(">I", d, ptr, cur); allowed.append((ptr, ptr + 4))
            cur += len(blob); n_rel += 1
    if glists:
        gl = glyph_string_lists(e)
        for name in sorted({k.split(":")[0] for k in glists}):
            va, slot, ptr, strs = gl[name]
            strs = [list(s) for s in strs]
            for key, en in glists.items():
                if key.split(":")[0] != name: continue
                i = int(key.split(":")[1])
                assert i < len(strs), f"{key}: {name} has {len(strs)} strings"
                ws = enc_lines(en)
                assert ws.count(0x8001) == strs[i].count(0x8001), f"{key}: part count differs from original"
                strs[i] = ws
            blob = mapfile.join_strings(strs)
            o = e.v2o(va)
            assert before[o:o + slot] == e.data[o:o + slot], f"{name}: bytes differ from the original EBOOT"
            if len(blob) <= slot:
                d[o:o + slot] = blob + bytes(slot - len(blob)); allowed.append((o, o + slot)); n_in += 1
                continue
            cur = (cur + 15) & ~15
            assert cur + len(blob) <= STR_END, "no room left for relocated strings"
            so = cur - SEG1_VADDR
            assert d[so:so + len(blob)] == bytes(len(blob)), "relocation area not empty"
            d[so:so + len(blob)] = blob; allowed.append((so, so + len(blob)))
            struct.pack_into(">I", d, ptr, cur); allowed.append((ptr, ptr + 4))
            cur += len(blob); n_rel += 1
    if tables:  # glyph-word menu tables: rebuild the record list; in place if it fits the slot, else relocate
        gt = glyph_tables(e)
        for name in sorted({k.split(":")[0] for k in tables}):
            va, slot, ptr, recs = gt[name]
            recs = [list(r) for r in recs]
            for key, en in tables.items():
                if key.split(":")[0] != name: continue
                i = int(key.split(":")[1])
                assert i < len(recs), f"{key}: {name} has {len(recs)} records"
                assert "|" not in en and "\n" not in en, f"{key}: a record is one line"
                ws_rec = poke.encode(en)
                recs[i] = [1834 if w == 0 else w for w in ws_rec] if name in ("clothes", "settings") else ws_rec
            blob = mapfile.join_records(recs)
            o = e.v2o(va)
            assert before[o:o + slot] == e.data[o:o + slot], f"{name}: bytes differ from the original EBOOT"
            if len(blob) <= slot:
                d[o:o + slot] = blob + bytes(slot - len(blob)); allowed.append((o, o + slot)); n_in += 1
                continue
            cur = (cur + 15) & ~15
            assert cur + len(blob) <= STR_END, "no room left for relocated strings"
            so = cur - SEG1_VADDR
            assert d[so:so + len(blob)] == bytes(len(blob)), "relocation area not empty"
            d[so:so + len(blob)] = blob; allowed.append((so, so + len(blob)))
            struct.pack_into(">I", d, ptr, cur); allowed.append((ptr, ptr + 4))
            cur += len(blob); n_rel += 1
    for va, en in sorted((k, v) for k, v in tr.items() if isinstance(k, int)):
        assert va in known, f"{va:#x} is not the start of a listed Japanese string"
        n, safe = known[va]
        b = en.encode("utf-8")
        assert b and b"\0" not in b, f"{va:#x}: empty English or NUL in it"
        o = e.v2o(va)
        assert before[o:o + n + 1] == e.data[o:o + n + 1], f"{va:#x}: bytes differ from the original EBOOT"
        if safe and len(b) <= n:  # in place
            d[o:o + n + 1] = b + bytes(n + 1 - len(b))
            allowed.append((o, o + n + 1)); n_in += 1
            continue
        ptrs = pointer_offsets(e, va)
        assert ptrs, f"{va:#x}: no pointer to it, cannot relocate"
        assert all(e.o2v(p) >= 0x670000 for p in ptrs), f"{va:#x}: a pointer word lies in code"
        assert not code.get(va), f"{va:#x}: its address is built in code, cannot repoint"
        cur = (cur + 15) & ~15
        assert cur + len(b) + 1 <= STR_END, "no room left for relocated strings"
        so = cur - SEG1_VADDR
        assert d[so:so + len(b) + 1] == bytes(len(b) + 1), "relocation area not empty"
        d[so:so + len(b) + 1] = b + b"\0"
        allowed.append((so, so + len(b) + 1))
        for p in ptrs:
            struct.pack_into(">I", d, p, cur); allowed.append((p, p + 4))
        cur += len(b) + 1; n_rel += 1
    if n_rel:  # program header 0 (segment 1) must cover the relocated strings
        phoff = struct.unpack_from(">Q", d, 0x20)[0]
        filesz = struct.unpack_from(">Q", d, phoff + 32)[0]
        need = cur - SEG1_VADDR
        assert SEG1_VADDR + filesz <= STR_BASE, "segment 1 already reaches the string area"
        struct.pack_into(">QQ", d, phoff + 32, need, need)
        allowed.append((phoff + 32, phoff + 48))
    allowed.sort()
    changed = [i for i in range(len(d)) if d[i] != before[i]]  # only the bytes above may differ
    k = 0
    for i in changed:
        while k < len(allowed) and allowed[k][1] <= i: k += 1
        assert k < len(allowed) and allowed[k][0] <= i, f"unexpected change at file offset {i:#x}"
    return n_in, n_rel


def demo():
    assert JP.search("本タイトル") and not JP.search("bn3InitLoad2")
    assert eboot_key("0x1001c3e8") == eboot_key("1001c3e8") == 0x1001c3e8 and eboot_key("settings:3") == "settings:3"
    assert eboot_key("yesno") == "yesno"
    assert eboot_key("baac524b8f") is None and eboot_key("onmem:Button:1") is None and eboot_key("item:4:2") is None
    assert all(SCRIPT_KEY.fullmatch(k) for k in ("baac524b8f", "M_A03200:446a7:6", "onmem:Button:1", "item:4:2"))


def selfcheck(elf_path):
    """Structural check of the EBOOT tables and a no-op round trip: rebuilding every GLYPH_TABLES table from its
    parsed records reproduces its bytes, and applying no translations changes nothing."""
    e = ppc.Elf(str(elf_path))
    for name, (va, slot, ptr, recs) in glyph_tables(e).items():
        o = e.v2o(va)
        blob = mapfile.join_records(recs)
        assert e.data[o:o + slot] == blob + bytes(slot - len(blob)), f"{name}: round trip differs"
    for name, (va, slot, ptr, ws) in glyph_strings(e).items():
        o = e.v2o(va)
        blob = struct.pack(">%dH" % len(ws), *ws)
        assert e.data[o:o + slot] == blob + bytes(slot - len(blob)), f"{name}: round trip differs"
    for name, (va, slot, ptr, strs) in glyph_string_lists(e).items():
        o = e.v2o(va)
        blob = mapfile.join_strings(strs)
        assert e.data[o:o + slot] == blob + bytes(slot - len(blob)), f"{name}: round trip differs"
    d = bytearray(e.data)
    assert apply(d, elf_path, {}) == (0, 0) and bytes(d) == e.data
    d2 = bytearray(e.data)
    assert apply(d2, elf_path, {"yesno": "Yes|No"}) == (1, 0)
    return len(GLYPH_TABLES) + len(GLYPH_STRINGS) + len(GLYPH_STRING_LISTS)


if __name__ == "__main__":
    demo()
    args = sys.argv[1:]
    opt = lambda k, dflt: args[args.index(k) + 1] if k in args else dflt
    if args[:1] == ["selfcheck"]:
        print(f"{selfcheck(opt('--elf', str(paths.WORK / 'EBOOT.elf')))} glyph table(s): structure and round trip OK")
        sys.exit(0)
    if args[:1] != ["export"]: sys.exit(__doc__)
    e = ppc.Elf(opt("--elf", str(paths.WORK / "EBOOT.elf")))
    names = mapfile.glyph_names(paths.ROOT / "translation" / "glyphs.tsv")
    out_m = Path(opt("--out", str(paths.WORK / "script" / "eboot_strings.tsv"))).with_name("eboot_menus.tsv")
    mrows = [(f"{name}:{i}", len(r), "".join(names.get(w, "?") for w in r))
             for name, (va, slot, ptr, recs) in glyph_tables(e).items() for i, r in enumerate(recs)]
    out_m.parent.mkdir(parents=True, exist_ok=True)
    out_m.write_text("key\tmax_cells\tja\n" + "".join(f"{k}\t{m}\t{j}\n" for k, m, j in mrows), encoding="utf-8")
    print(f"{len(mrows)} EBOOT menu record(s) -> {out_m}")
    rows = strings(e)
    out = Path(opt("--out", str(paths.WORK / "script" / "eboot_strings.tsv")))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("addr\tcapacity\tpointers\tsafe\tja\n" + "".join(
        f"{va:#x}\t{n}\t{p}\t{'yes' if s else 'no'}\t{t.replace(chr(10), '\\n')}\n" for va, n, p, s, t in rows),
        encoding="utf-8")
    print(f"{len(rows)} strings ({sum(1 for r in rows if r[3])} safe to replace in place, "
          f"{sum(1 for r in rows if r[2])} with a pointer) -> {out}")
