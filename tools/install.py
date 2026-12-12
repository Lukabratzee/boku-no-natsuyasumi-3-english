"""Install verified build outputs into the RPCS3 game copy, keeping the originals; or put the originals back.

usage: python install.py            verify everything in build/, then copy it into the game copy
       python install.py --check    verify and list what would change; copy nothing
       python install.py --restore [map/M_D03000.bin.gzx ...]
                                    put every <file>.orig back, or only the listed ones (paths under USRDIR)

build/EBOOT.elf -> USRDIR/EBOOT.BIN; build/USRDIR/<path> -> USRDIR/<path> (only files that exist in the game).
- The first time a game file is replaced it is renamed to <file>.orig; a .orig is never overwritten, so it always
  holds the disc's file. (script.py reads .orig files too, so installed builds are never re-translated.)
- Before copying, each output is checked: EBOOT: ELF64 big-endian PPC64 with every build_eboot.py code patch in
  place; .gzx: the gzip stream decompresses to the size in its 4-byte header; standalone .tm2.gzx pictures also
  keep their dimensions, header and palette byte-for-byte; map files: they parse and keep the
  original's entries (ids) and item counts; onmem/ozicall.bin: same archive entries and item counts;
  onmem/onmemdata.bin: every entry byte-identical to the original except its ozicall.bin, which must equal the
  ozicall.bin being installed (or the original); title/nameentry/nameentry.bin.gzx: sections other than the
  menu-record sections 1, 2, 6 byte-identical, those keep their record counts; an English name-grid build may also
  change sections 4, 5 and 7, but only to the exact deterministic output of tools/name_grid.py. After copying, the copy's SHA-1
  must equal the output's.
- Each file kept (or about to be kept) as <file>.orig must have the size the original index/bn3.idx records for
  it, so a file overwritten earlier without a backup is never mistaken for the disc's (GitHub issue #1).
- After installing or restoring, index/bn3.idx (the game's file table, which it sizes load buffers from) is
  regenerated from its original with every replaced file's size; its original is kept as bn3.idx.orig, and it is
  put back when no replaced file differs in size (tools/bn3idx.py).
The game copy is tools/paths.py USRDIR (the extract/ junction's target).
"""
import hashlib, shutil, struct, sys, zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import archive, bn3idx, build_eboot, mapfile, name_grid, paths, script, tim2  # noqa: E402


def sha1(p): return hashlib.sha1(Path(p).read_bytes()).hexdigest()


def orig(p): return p.with_name(p.name + ".orig")


def targets():
    """(build output, game file) pairs."""
    out = []
    if (paths.BUILD / "EBOOT.elf").exists():
        out.append((paths.BUILD / "EBOOT.elf", paths.USRDIR / "EBOOT.BIN"))
    src_root = paths.BUILD / "USRDIR"
    if src_root.exists():
        out += [(f, paths.USRDIR / f.relative_to(src_root)) for f in sorted(src_root.rglob("*")) if f.is_file()]
    return out


# section-table files whose listed sections are menu text (script.MENUS): "rec" = 0x8001-terminated record list
# (mapfile.records), "str" = 0x8000-terminated string list (mapfile.strings)
RECORD_SECTIONS = {Path(rel).name: secs for rel, secs in script.MENUS.values()}
SPLIT = {"rec": mapfile.records, "str": mapfile.strings}


def same_records(name, a, b):
    """An archive entry is acceptable: unchanged, or a .bms record list with the same record count."""
    if a == b: return True
    if not name.endswith(".bms") or b is None: return False
    split = mapfile.strings if a[-2:] == b"\x80\x00" else mapfile.records  # string list or record list
    return len(split(a)) == len(split(b))


def verify(src, dst):
    """Raise AssertionError if the build output is not fit to install over dst."""
    assert dst.exists(), f"{dst} is not a file of the game copy"
    data = src.read_bytes()
    if dst.name == "EBOOT.BIN":
        assert data[:4] == b"\x7fELF" and data[4] == 2 and data[5] == 2, "not an ELF64 big-endian file"
        assert struct.unpack_from(">H", data, 18)[0] == 21, "not PPC64"
        for va, orig_word, _ in build_eboot.CODE_PATCHES:
            word = struct.unpack_from(">I", data, va - build_eboot.SEG1_VADDR)[0]
            assert word != orig_word, f"code patch at {va:#x} missing"
        return
    if src.name.endswith(".tm2"):
        o = (orig(dst) if orig(dst).exists() else dst).read_bytes()
        tim2.verify(o, data)
        return
    if src.parent.name == "onmem" and src.name == "sysimg.bin":
        o = (orig(dst) if orig(dst).exists() else dst).read_bytes()
        assert archive.rebuild(data, {}) == data, "not a well-formed named archive"
        old, new = archive.parse(o), archive.parse(data)
        assert [n for n, _ in old] == [n for n, _ in new], "sysimg.bin entry names/slots differ from the original"
        for (n, a), (_, b) in zip(old, new):
            if a != b:
                assert n.endswith(".tm2") and a is not None and b is not None, f"sysimg.bin unexpected change in {n}"
                tim2.verify(a, b)
        return
    if src.parent.name == "onmem" and src.name in ("ozicall.bin", "onmemdata.bin"):
        o = (orig(dst) if orig(dst).exists() else dst).read_bytes()
        assert archive.rebuild(data, {}) == data, "not a well-formed named archive"
        old, new = archive.parse(o), archive.parse(data)
        assert [n for n, _ in old] == [n for n, _ in new], "entry names/slots differ from the original"
        if src.name == "ozicall.bin":
            for (n, a), (_, b) in zip(old, new):
                if a is not None:
                    assert len(mapfile.items(a, 0, len(a))) == len(mapfile.items(b, 0, len(b))), f"{n}: item count"
        else:  # onmemdata.bin: its ozicall.bin must equal the ozicall.bin installed; .bms record lists (also inside
            # subsys.bin), evsys.bin, and onmemtex.tm2 may change with structural verification; others byte-identical
            sib = src.with_name("ozicall.bin")
            want = sib.read_bytes() if sib.exists() else dict(old)["ozicall.bin"]
            for (n, a), (_, b) in zip(old, new):
                if n == "ozicall.bin": assert b == want, "onmemdata.bin: ozicall.bin is not the one installed"
                elif n == "evsys.bin" and a != b:
                    assert len(mapfile.items(a, 0, len(a))) == len(mapfile.items(b, 0, len(b))), "evsys.bin: item count"
                elif n == "onmemtex.tm2" and a != b:
                    tim2.verify(a, b)
                elif n == "subsys.bin" and a != b:
                    sa, sb = archive.parse(a), archive.parse(b)
                    assert [x for x, _ in sa] == [x for x, _ in sb], "subsys.bin entry names changed"
                    for (m, x), (_, y) in zip(sa, sb): assert same_records(m, x, y), f"subsys.bin {m} changed"
                elif n == "haiku_data.bin" and a != b:
                    assert archive.rebuild(b, {}) == b, "haiku_data.bin not canonical"
                    ha, hb = archive.parse(a), archive.parse(b)
                    assert [x for x, _ in ha] == [x for x, _ in hb], "haiku_data.bin entry names changed"
                    for (m, x), (_, y) in zip(ha, hb):
                        if m == "title_msg.bin" and x != y:
                            assert archive.rebuild(y, {}) == y, "title_msg.bin not canonical"
                            ta, tb = archive.parse(x), archive.parse(y)
                            assert [tn for tn, _ in ta] == [tn for tn, _ in tb], "title_msg.bin entry names changed"
                            for (tn, tx), (_, ty) in zip(ta, tb):
                                assert ty and len(ty) % 2 == 0 and ty[-2:] == b"\x80\x00", f"title_msg.bin {tn} bad end"
                        else:
                            assert same_records(m, x, y), f"haiku_data.bin {m} changed"
                else: assert same_records(n, a, b), f"onmemdata.bin entry {n} is not as expected"
        return
    if src.name.endswith(".gzx"):
        d = zlib.decompress(data[4:], 31)
        assert struct.unpack_from("<I", data, 0)[0] == len(d), "size header does not match the gzip contents"
        if src.name.endswith(".tm2.gzx"):
            o = mapfile.load(orig(dst) if orig(dst).exists() else dst)
            tim2.verify(o, d)
        if src.name.endswith(".bin.gzx") and src.parent.name != "map":
            o = mapfile.load(orig(dst) if orig(dst).exists() else dst)
            expected_grid = name_grid.apply(o) if src.name == name_grid.REL.name else None
            rec_secs = RECORD_SECTIONS.get(src.name, {})
            a, b = mapfile.sections(o), mapfile.sections(d)
            assert len(a) == len(b), "section count differs from the original"
            for i, ((oa, sa), (ob, sb)) in enumerate(zip(a, b)):
                sa_bytes, sb_bytes = o[oa:oa + sa], d[ob:ob + sb]
                if i in rec_secs:
                    split = SPLIT[rec_secs[i]]
                    assert len(split(sa_bytes)) == len(split(sb_bytes)), f"section {i}: entry count"
                elif expected_grid is not None and i in name_grid.GRID_SECTIONS:
                    oe, se = mapfile.sections(expected_grid)[i]
                    assert expected_grid[oe:oe + se] == sb_bytes, f"section {i}: not the English name grid"
                elif sa_bytes != sb_bytes and sa_bytes[:4] == b"TIM2":
                    tim2.verify(sa_bytes, sb_bytes)
                else:
                    assert sa_bytes == sb_bytes, f"section {i} differs from the original"
        if src.parent.name == "map":
            o = mapfile.load(orig(dst) if orig(dst).exists() else dst)
            shape = lambda b: [(eid, mapfile.u32(b, mapfile.sections(b)[1][0] + off))
                               for eid, size, off in mapfile.entries(b, *mapfile.sections(b)[1])] \
                if mapfile.sections(b)[1][1] else []
            assert shape(d) == shape(o), "entries / item counts differ from the original"
            for eid, size, off in (mapfile.entries(d, *mapfile.sections(d)[1]) if mapfile.sections(d)[1][1] else []):
                base = mapfile.sections(d)[1][0] + off
                for a, b in mapfile.items(d, base, size):
                    assert b >= a and base + b <= len(d), f"entry {eid:#x}: item out of range"


IDX = paths.USRDIR / "index" / "bn3.idx"


def index_for_installed():
    """bn3.idx as it should be now: the original with every replaced file's (<file>.orig exists) size updated."""
    base = (orig(IDX) if orig(IDX).exists() else IDX).read_bytes()
    known = {r[2] for r in bn3idx.records(base) if r[1] >> 16 == 0}
    changes = {}
    for o in paths.USRDIR.rglob("*.orig"):
        f = o.with_name(o.name[:-5])
        if f == IDX or not f.exists() or f.name not in known: continue  # EBOOT.BIN is not in the table
        if f.stat().st_size != o.stat().st_size: changes[(f.name, o.stat().st_size)] = f.stat().st_size
    return bn3idx.with_sizes(base, changes), len(changes)


def sync_index(check_only=False):
    """Keep bn3.idx's file sizes equal to the installed files' (the game sizes load buffers from it)."""
    new, n = index_for_installed()
    cur = IDX.read_bytes()
    if new == cur: print(f"unchanged  index/bn3.idx ({n} size(s) updated)"); return
    if check_only: print(f"would update  index/bn3.idx ({n} size(s))"); return
    if not orig(IDX).exists(): IDX.rename(orig(IDX))
    if new == orig(IDX).read_bytes():  # nothing replaced any more: put the original back
        IDX.unlink(missing_ok=True); orig(IDX).rename(IDX); print("restored  index/bn3.idx"); return
    IDX.write_bytes(new)
    assert IDX.read_bytes() == new
    print(f"update  index/bn3.idx ({n} size(s))")


def install(check_only):
    pairs = targets()
    if not pairs: print("nothing in build/"); return
    disc_idx = (orig(IDX) if orig(IDX).exists() else IDX).read_bytes()
    for src, dst in pairs:  # verify everything before copying anything
        verify(src, dst)
        base = orig(dst) if orig(dst).exists() else dst  # what is (or will be) kept as the disc's file
        assert dst.name == "EBOOT.BIN" or bn3idx.disc_size_ok(disc_idx, dst.name, base.stat().st_size), \
            f"{base} is not the disc's file (its size differs from the original index/bn3.idx): restore it from the disc"
    for src, dst in pairs:
        rel = dst.relative_to(paths.USRDIR)
        if dst.exists() and sha1(dst) == sha1(src):
            print(f"unchanged  {rel}"); continue
        keep = "" if orig(dst).exists() else " (original -> .orig)"
        print(f"{'would install' if check_only else 'install'}  {rel}{keep}")
        if check_only: continue
        if not orig(dst).exists(): dst.rename(orig(dst))
        shutil.copyfile(src, dst)
        assert sha1(dst) == sha1(src), f"copy of {rel} differs"
    print("checked" if check_only else "installed", len(pairs), "file(s)")
    if check_only:  # bn3.idx as it would be after installing these outputs, compared with the current one
        base = (orig(IDX) if orig(IDX).exists() else IDX).read_bytes()
        known = {r[2] for r in bn3idx.records(base) if r[1] >> 16 == 0}
        changes = {}
        for src, dst in pairs:
            o = orig(dst) if orig(dst).exists() else dst
            if dst.name in known and src.stat().st_size != o.stat().st_size:
                changes[(dst.name, o.stat().st_size)] = src.stat().st_size
        same = bn3idx.with_sizes(base, changes) == IDX.read_bytes()
        print(f"index/bn3.idx: {'unchanged' if same else 'would update'} ({len(changes)} size(s) differ from the original)")
    else:
        sync_index()


def restore(only=()):
    """Put .orig files back; `only` = game paths relative to USRDIR (e.g. map/M_D03000.bin.gzx), default all."""
    n = 0
    for o in sorted(paths.USRDIR.rglob("*.orig")):
        f = o.with_name(o.name[:-5])
        if only and f.relative_to(paths.USRDIR).as_posix() not in only: continue
        if f.exists(): f.unlink()
        o.rename(f)
        print(f"restored  {f.relative_to(paths.USRDIR)}"); n += 1
    print(f"restored {n} file(s)")
    if IDX.exists(): sync_index()  # a partial restore leaves other replaced files: keep their sizes


if __name__ == "__main__":
    assert orig(Path("a/M.bin.gzx")) == Path("a/M.bin.gzx.orig")
    if "--restore" in sys.argv: restore({a.replace("\\", "/") for a in sys.argv[sys.argv.index("--restore") + 1:]})
    else: install("--check" in sys.argv)
