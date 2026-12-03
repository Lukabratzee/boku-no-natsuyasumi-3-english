"""Apply the English patch for Boku no Natsuyasumi 3 (PS3, BCJS30010) to your own copy of the game, or undo it.

usage: python apply_release_patch.py <game folder> --elf <decrypted EBOOT.elf> [--xdelta <xdelta3>] [--check]
       python apply_release_patch.py <game folder> --restore

<game folder> = the extracted disc folder (holding PS3_GAME/USRDIR), or that USRDIR itself.
--elf         = the game's EBOOT.BIN decrypted with RPCS3 (rpcs3.exe --headless --decrypt <USRDIR>/EBOOT.BIN).
--xdelta      = the xdelta3 program; default: an xdelta3 next to this script, then xdelta3 on PATH.
--check       = verify that every file the patch needs is the expected original; change nothing.
--restore     = put back every original this script kept (<file>.orig) and remove the patched files.

Needs Python 3.8+ (standard library only) and xdelta3 (https://github.com/jmacd/xdelta-gpl/releases).
This file ships in the release package next to manifest.tsv and deltas/. It is a copy of
tools/apply_release_patch.py; tools/build_release_patch.py builds the package (docs/BUILDING.md section 6).

How it works: every changed game file is patched as its *decompressed* contents (a .gzx file is a 4-byte
little-endian size + a gzip stream), so the package holds only the translation's changes. For each manifest row:
check the original's SHA-1, decompress it, apply the xdelta, check the result's SHA-1, recompress it the way the
build does (raw deflate level 9, the original's gzip header), and write it, keeping the original as <file>.orig.
The EBOOT is patched from the decrypted ELF and installed as USRDIR/EBOOT.BIN (RPCS3 boots the plain ELF).
Last, index/bn3.idx (the game's file table; the game sizes its load buffers from it) gets every new file size.
Nothing is changed until every file has been patched and checked.
"""
import hashlib, os, shutil, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
IDX = "index/bn3.idx"


def sha1(b): return hashlib.sha1(b).hexdigest()


def orig(p): return p.with_name(p.name + ".orig")


def usrdir(folder):
    p = Path(folder)
    for c in (p / "PS3_GAME" / "USRDIR", p / "USRDIR", p):
        if (c / "EBOOT.BIN").is_file() and (c / "index" / "bn3.idx").is_file(): return c
    raise SystemExit(f"no PS3_GAME/USRDIR with EBOOT.BIN and index/bn3.idx under {p}")


def manifest():
    """(header {key: value}, rows [dict]) from manifest.tsv next to this script."""
    head, rows, cols = {}, [], None
    for line in (HERE / "manifest.tsv").read_text(encoding="utf-8").splitlines():
        if line.startswith("##"):
            k, _, v = line[2:].strip().partition("=")
            head[k.strip()] = v.strip()
        elif line.startswith("#"):
            cols = line[1:].split("\t")
        elif line.strip():
            rows.append(dict(zip(cols, line.split("\t"))))
    return head, rows


def find_xdelta(arg):
    if arg: return arg
    for c in sorted(HERE.glob("xdelta3*")):
        if c.suffix.lower() in (".exe", "") and c.is_file(): return str(c)
    w = shutil.which("xdelta3")
    if w: return w
    raise SystemExit("xdelta3 not found: put it next to this script, on PATH, or pass --xdelta <path>")


# --- .gzx (same rules as tools/poke.py) --------------------------------------------------------------------------
def gzip_header(raw):
    """The original gzip header (10 bytes + NUL-terminated file name when FNAME is set), kept as-is."""
    g = raw[4:]
    assert g[:3] == b"\x1f\x8b\x08" and not g[3] & ~0x08, f"unexpected gzip flags {g[3]:#x}"
    return g[:g.index(b"\0", 10) + 1] if g[3] & 0x08 else g[:10]


def unpack(raw):
    d = zlib.decompress(raw[4:], 31)
    assert struct.unpack_from("<I", raw, 0)[0] == len(d), "size header does not match the gzip contents"
    return d


def pack(d, header):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    body = c.compress(d) + c.flush()
    tail = zlib.crc32(d).to_bytes(4, "little") + (len(d) & 0xffffffff).to_bytes(4, "little")
    return len(d).to_bytes(4, "little") + header + body + tail


# --- index/bn3.idx (same rules as tools/bn3idx.py) ---------------------------------------------------------------
def idx_records(idx):
    """[(record offset, kind, name, sector, size)]: 16-byte big-endian records after the 16-byte header."""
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


def idx_with_sizes(idx, changes):
    """changes = {(file name, old size): new size}; names repeat across folders, so the old size is in the key."""
    out = bytearray(idx)
    files = [r for r in idx_records(idx) if r[1] >> 16 == 0]
    for (name, old), new in changes.items():
        hits = [r for r in files if r[2] == name and r[4] == old] or [r for r in files if r[2] == name]
        assert len(hits) == 1, f"bn3.idx: {len(hits)} records for {name} of size {old:#x}"
        struct.pack_into(">I", out, hits[0][0] + 12, new)
    return bytes(out)


# --- apply ------------------------------------------------------------------------------------------------------
def base_of(f):
    """The original file: <file>.orig when an earlier run kept it, else the file itself."""
    return orig(f) if orig(f).exists() else f


def check(game, rows, elf):
    """Verify every original; return the list of problems (empty = ready)."""
    bad = []
    for r in rows:
        f = game / r["path"]
        if not base_of(f).is_file(): bad.append(f"missing  {r['path']}"); continue
        if sha1(base_of(f).read_bytes()) != r["base_sha1"]: bad.append(f"not the original  {r['path']}")
    if elf is None: bad.append("missing  --elf <decrypted EBOOT.elf>")
    elif not Path(elf).is_file(): bad.append(f"missing  {elf}")
    else:
        e = next(r for r in rows if r["kind"] == "eboot")
        if sha1(Path(elf).read_bytes()) != e["base_payload_sha1"]:
            bad.append(f"{elf} is not the decrypted EBOOT of BCJS30010 01.03 (SHA-1 {e['base_payload_sha1']})")
    return bad


def apply(game, rows, elf, xdelta):
    tmp = Path(tempfile.mkdtemp(prefix="bn3patch-"))
    staged, same_as_ref = [], 0
    try:
        for i, r in enumerate(rows, 1):
            if r["kind"] == "idx": continue
            f = game / r["path"]
            raw = base_of(f).read_bytes()
            payload = Path(elf).read_bytes() if r["kind"] == "eboot" else unpack(raw) if r["kind"] == "gzx" else raw
            assert sha1(payload) == r["base_payload_sha1"], f"{r['path']}: original contents differ"
            (tmp / "base").write_bytes(payload)
            p = subprocess.run([xdelta, "-d", "-f", "-D", "-R", "-s", str(tmp / "base"), str(HERE / r["delta"]),
                                str(tmp / "out")], capture_output=True, text=True)
            if p.returncode: raise SystemExit(f"xdelta3 failed on {r['path']}: {p.stderr.strip()}")
            out = (tmp / "out").read_bytes()
            assert sha1(out) == r["target_payload_sha1"], f"{r['path']}: patched contents differ from the manifest"
            data = pack(out, gzip_header(raw)) if r["kind"] == "gzx" else out
            same_as_ref += sha1(data) == r["target_sha1"]
            new = f.with_name(f.name + ".new")
            new.write_bytes(data)
            staged.append((f, new, len(raw), len(data)))
            if i % 50 == 0 or i == len(rows): print(f"  patched {i}/{len(rows)}", flush=True)
    except BaseException:
        for _, new, _, _ in staged: new.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # bn3.idx from the original, with every changed file size
    ix = next(r for r in rows if r["kind"] == "idx")
    idx_file = game / IDX
    base_idx = base_of(idx_file).read_bytes()
    known = {x[2] for x in idx_records(base_idx) if x[1] >> 16 == 0}
    changes = {(f.name, a): b for f, _, a, b in staged if f.name in known and a != b}
    new_idx = idx_with_sizes(base_idx, changes)

    for f, new, _, _ in staged:  # everything is checked: swap the files in
        if not orig(f).exists(): f.rename(orig(f))
        else: f.unlink()
        new.rename(f)
    if not orig(idx_file).exists(): idx_file.rename(orig(idx_file))
    idx_file.write_bytes(new_idx)
    print(f"patched {len(staged)} files; index/bn3.idx: {len(changes)} sizes updated")
    print(f"{same_as_ref} of {len(staged)} files and the index "
          f"{'are' if same_as_ref == len(staged) and sha1(new_idx) == ix['target_sha1'] else 'are not all'} "
          "byte-identical to the reference build (a different zlib can compress differently; the contents were "
          "checked either way)")


def restore(game, rows):
    n = 0
    for r in rows:
        f = game / r["path"]
        if orig(f).exists():
            f.unlink(missing_ok=True)
            orig(f).rename(f)
            n += 1
        f.with_name(f.name + ".new").unlink(missing_ok=True)
    print(f"restored {n} original file(s)")


def main():
    a = sys.argv[1:]
    if not a or a[0].startswith("-"): raise SystemExit(__doc__)
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    game = usrdir(a[0])
    head, rows = manifest()
    print(f"{head.get('title', 'patch')} ({head.get('version', '?')}) -> {game}")
    if "--restore" in a: return restore(game, rows)
    bad = check(game, rows, opt("--elf"))
    if bad:
        print("\n".join(bad[:20]) + (f"\n... and {len(bad) - 20} more" if len(bad) > 20 else ""))
        raise SystemExit(f"{len(bad)} problem(s): nothing was changed")
    print(f"all {len(rows)} originals verified")
    if "--check" in a: return
    apply(game, rows, opt("--elf"), find_xdelta(opt("--xdelta")))
    print("done. Undo with: python apply_release_patch.py <game folder> --restore")


if __name__ == "__main__":
    main()
