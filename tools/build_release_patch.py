"""Package build/ as the release patch: xdelta3 deltas of decompressed payloads + manifest + apply script.

usage: py -3.12 tools/build_release_patch.py [--xdelta <xdelta3>] [--out <folder>] [--version <label>]

Needs a finished tools/build_all.py run (build/), the original game copy (tools/paths.py USRDIR; originals are
read from <file>.orig if a test install is active) and the decrypted ELF work/EBOOT.elf. Design:
docs/BUILDING.md section 6.

For every file in build/ (build/EBOOT.elf -> USRDIR/EBOOT.BIN, build/USRDIR/<path> -> USRDIR/<path>):
  - base payload = the original's decompressed contents (.gzx: 4-byte LE size + gzip), the raw file (.bin/.tm2),
    or for the EBOOT the decrypted ELF (never the encrypted EBOOT.BIN: a delta from it would hold the program);
  - target payload = the build output's, likewise;
  - checks that recompressing the target payload with the original's gzip header gives the build output
    byte-for-byte (so tools/apply_release_patch.py reproduces the build exactly with the same zlib);
  - delta = xdelta3 -e -9 -A -D -S none -s <base payload> <target payload> (no application header, so no local file
    names; no secondary compression, so any xdelta3 3.x decodes it and the leak check below can read its data).
manifest.tsv: path, kind (eboot | gzx | raw | idx), base_sha1 (the original file), base_payload_sha1,
target_payload_sha1, target_sha1 (the reference build's file), delta. The idx row is index/bn3.idx: the applier
regenerates it, and target_sha1 is what install.py writes for this build.

Leak check (leakcheck.tsv, not shipped): every 32-byte slice of each delta at a 32-byte stride that is not
low-entropy (>= 12 distinct byte values) is looked up in that file's base payload. Any game data copied into a
delta as a run of 63+ bytes contains such a slice, so "copied" counts it. Expected: about 0 for every file.

Output: <out>/bn3-english-patch/ (apply_release_patch.py, manifest.tsv, deltas/, README.txt) and
<out>/bn3-english-patch-<version>.zip. Default <out> = work/release. Nothing here contains game data except
what the leak check reports.
"""
import hashlib, os, shutil, struct, subprocess, sys, tempfile, zipfile, zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import numpy as np  # noqa: E402
import bn3idx, paths, poke  # noqa: E402

EBOOT_BIN_SHA256 = "a84df867d2c541c33659f5c9e1c27606f944a92d0d4f1288c3c3451a0d7cd6a8"
EBOOT_ELF_SHA256 = "6cf4eed6442ed089df321a516886ac6ac6a19398ccaa82198762866eeaaa189f"
IDX_SHA1 = "eb72373a72a0a500de43c242d60f902f1ee0dca2"  # the disc's index/bn3.idx
COLS = ["path", "kind", "base_sha1", "base_payload_sha1", "target_payload_sha1", "target_sha1", "delta"]
NAME = "bn3-english-patch"

README = """\
Boku no Natsuyasumi 3 (PS3, BCJS30010) - English translation patch, {version}

You need:
  - your own copy of the game: the Japanese disc release BCJS30010, version 01.03, no update, extracted to a
    folder (PS3_DISC.SFB, PS3_GAME/...);
  - its EBOOT.BIN decrypted with RPCS3 0.0.39 or newer:
        rpcs3.exe --headless --decrypt <game folder>/PS3_GAME/USRDIR/EBOOT.BIN
    (writes EBOOT.elf; SHA-256 6cf4eed6442ed089df321a516886ac6ac6a19398ccaa82198762866eeaaa189f);
  - Python 3.8 or newer;
  - xdelta3 (https://github.com/jmacd/xdelta-gpl/releases): put the executable in this folder, or on PATH.

Apply (back up the game folder first if you like; the script also keeps every original as <file>.orig):
    python apply_release_patch.py "<game folder>" --elf "<EBOOT.elf>" --check   (verify only)
    python apply_release_patch.py "<game folder>" --elf "<EBOOT.elf>"
Undo:
    python apply_release_patch.py "<game folder>" --restore

The patched USRDIR/EBOOT.BIN is the plain decrypted program, which RPCS3 boots as-is. Real PS3 hardware would
need it signed as a fake-signed SELF; that is untested.

This package contains no game data: only differences (xdelta3/VCDIFF) between the original files' decompressed
contents and the translated ones, plus SHA-1 hashes. {files} files are patched.
"""


def sha1(b): return hashlib.sha1(b).hexdigest()


def sha256(b): return hashlib.sha256(b).hexdigest()


def orig(p): return p.with_name(p.name + ".orig")


def base_of(f): return orig(f) if orig(f).exists() else f


def kind(name): return "gzx" if name.endswith(".gzx") else "raw"


def pairs():
    """[(game path relative to USRDIR, build output)]."""
    out = [("EBOOT.BIN", paths.BUILD / "EBOOT.elf")]
    root = paths.BUILD / "USRDIR"
    out += [(f.relative_to(root).as_posix(), f) for f in sorted(root.rglob("*")) if f.is_file()]
    return out


def window(n):
    """xdelta3 -B: the whole source in one window (at least the 64 MiB default)."""
    b = 1 << 26
    while b < n: b <<= 1
    return b


def leak(delta, base):
    """(slices checked, slices found in base): 32-byte slices of the delta, 32-byte stride, >= 12 distinct bytes."""
    slices = {delta[i:i + 32] for i in range(0, len(delta) - 31, 32) if len(set(delta[i:i + 32])) >= 12}
    if not slices or len(base) < 32: return len(slices), 0
    b = np.frombuffer(base, np.uint8)
    n = len(b) - 31
    key = np.zeros(n, np.uint64)  # the 8 bytes at every offset, as a prefilter before the 32-byte compare
    for j in range(8): key |= b[j:j + n].astype(np.uint64) << np.uint64(8 * j)
    pre = np.array(sorted({int.from_bytes(s[:8], "little") for s in slices}), np.uint64)
    cand = np.nonzero(np.isin(key, pre))[0].tolist()
    return len(slices), len({base[i:i + 32] for i in cand if base[i:i + 32] in slices})


def main():
    a = sys.argv[1:]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    xdelta = opt("--xdelta") or shutil.which("xdelta3") or next(
        (str(p) for p in Path.home().joinpath("tools", "xdelta3").glob("xdelta3*.exe")), None)
    if not xdelta: raise SystemExit("xdelta3 not found: pass --xdelta <path>")
    out = Path(opt("--out", paths.WORK / "release"))
    git = lambda *c: subprocess.run(["git", *c], cwd=paths.ROOT, capture_output=True, text=True).stdout.strip()
    version = opt("--version") or git("describe", "--always", "--dirty")
    if not (paths.BUILD / "EBOOT.elf").exists(): raise SystemExit("no build/: run tools/build_all.py first")

    elf = (paths.WORK / "EBOOT.elf").read_bytes()
    assert sha256(elf) == EBOOT_ELF_SHA256, "work/EBOOT.elf is not the decrypted EBOOT of BCJS30010 01.03"
    ebin = base_of(paths.USRDIR / "EBOOT.BIN").read_bytes()
    assert sha256(ebin) == EBOOT_BIN_SHA256, "the game copy's EBOOT.BIN is not BCJS30010 01.03"
    idx_base = base_of(paths.USRDIR / "index" / "bn3.idx").read_bytes()
    assert sha1(idx_base) == IDX_SHA1, "the game copy's index/bn3.idx is not the disc's"
    # every base must be the disc's file: a base overwritten earlier without a backup (issue #1: six diary pages
    # kept as .orig after an English test write) makes a patch nobody with the real disc can apply
    wrong = [rel for rel, _ in pairs()[1:]
             if not bn3idx.disc_size_ok(idx_base, Path(rel).name, base_of(paths.USRDIR / rel).stat().st_size)]
    if wrong: raise SystemExit(f"{len(wrong)} base file(s) are not the disc's (size differs from the original "
                               f"index/bn3.idx); put the disc's files back first: {wrong[:10]}")

    pkg = out / NAME
    if pkg.exists(): shutil.rmtree(pkg)
    (pkg / "deltas").mkdir(parents=True)
    tmp = Path(tempfile.mkdtemp(prefix="bn3rel-"))
    rows, report, size_changes, not_repro = [], [], {}, []
    known = {r[2] for r in bn3idx.records(idx_base) if r[1] >> 16 == 0}
    todo = pairs()
    try:
        for n, (rel, src) in enumerate(todo, 1):
            game = paths.USRDIR / rel
            raw_base, raw_tgt = base_of(game).read_bytes(), src.read_bytes()
            if rel == "EBOOT.BIN":
                k, pb, pt = "eboot", elf, raw_tgt
            else:
                k = kind(rel)
                pb, pt = (bytes(poke.unpack(raw_base, True)), bytes(poke.unpack(raw_tgt, True))) if k == "gzx" \
                    else (raw_base, raw_tgt)
                if k == "gzx":
                    assert struct.unpack_from("<I", raw_tgt, 0)[0] == len(pt), f"{rel}: size header"
                    if poke.pack(pt, True, poke.gzip_header(raw_base)) != raw_tgt: not_repro.append(rel)
            if pb == pt: continue  # unchanged contents: nothing to ship (and the applier leaves the file alone)
            if k != "eboot" and game.name in known and len(raw_tgt) != len(raw_base):
                size_changes[(game.name, len(raw_base))] = len(raw_tgt)
            delta_rel = f"deltas/{'EBOOT.elf' if k == 'eboot' else rel}.vcdiff"
            d = pkg / delta_rel
            d.parent.mkdir(parents=True, exist_ok=True)
            (tmp / "b").write_bytes(pb); (tmp / "t").write_bytes(pt)
            p = subprocess.run([xdelta, "-e", "-9", "-f", "-A", "-D", "-S", "none", "-B", str(window(len(pb))),
                                "-s", str(tmp / "b"), str(tmp / "t"), str(d)], capture_output=True, text=True)
            if p.returncode: raise SystemExit(f"xdelta3 failed on {rel}: {p.stderr.strip()}")
            db = d.read_bytes()
            checked, found = leak(db, pb)
            rows.append([rel, k, sha1(raw_base), sha1(pb), sha1(pt), sha1(raw_tgt), delta_rel])
            report.append([rel, len(pt), len(db), checked, found])
            if n % 50 == 0 or n == len(todo): print(f"  {n}/{len(todo)} files", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    idx_tgt = bn3idx.with_sizes(idx_base, size_changes)
    rows.append(["index/bn3.idx", "idx", sha1(idx_base), sha1(idx_base), sha1(idx_tgt), sha1(idx_tgt), ""])
    head = [f"## title = Boku no Natsuyasumi 3 English patch", f"## version = {version}",
            f"## game = BCJS30010 01.03 (EBOOT.BIN SHA-256 {EBOOT_BIN_SHA256})",
            f"## elf = decrypted EBOOT SHA-256 {EBOOT_ELF_SHA256}", "#" + "\t".join(COLS)]
    (pkg / "manifest.tsv").write_text("\n".join(head + ["\t".join(r) for r in rows]) + "\n", encoding="utf-8",
                                      newline="\n")
    shutil.copyfile(Path(__file__).with_name("apply_release_patch.py"), pkg / "apply_release_patch.py")
    (pkg / "README.txt").write_text(README.format(version=version, files=len(rows) - 1), encoding="utf-8",
                                    newline="\r\n")
    (out / "leakcheck.tsv").write_text("#path\tpayload\tdelta\tslices\tcopied\n" + "".join(
        "\t".join(map(str, r)) + "\n" for r in report), encoding="utf-8", newline="\n")

    z = out / f"{NAME}-{version}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in sorted(pkg.rglob("*")):
            if f.is_file(): zf.write(f, f"{NAME}/{f.relative_to(pkg).as_posix()}")

    total_d = sum(r[2] for r in report)
    total_t = sum(r[1] for r in report)
    copied = [r for r in report if r[4]]
    print(f"\n{len(rows) - 1} deltas + index row -> {pkg}")
    print(f"deltas {total_d:,} bytes for {total_t:,} bytes of patched contents; zip {z.stat().st_size:,} bytes: {z}")
    print(f"recompression reproduces the build byte-for-byte: {len(rows) - 1 - len(not_repro) - 1} of "
          f"{len(rows) - 2} .gzx/raw files" + (f"; not: {not_repro[:5]}" if not_repro else ""))
    print(f"leak check: {sum(r[4] for r in report)} copied 32-byte slices in {len(copied)} file(s)"
          + "".join(f"\n  {r[0]}: {r[4]} of {r[3]}" for r in sorted(copied, key=lambda r: -r[4])[:10]))


if __name__ == "__main__":
    main()
