"""Build the whole English translation from translation/ into build/ (nothing is installed unless --install).

usage: py -3.12 tools/build_all.py [--page-wait 1.25] [--outline off] [--install] [--keep-build]

Steps (each must succeed; docs/BUILDING.md explains them):
  1. combine translation/en/*.tsv -> work/all_en.tsv (one header, every row)
  2. script.py check all_en            (0 errors required)
  3. script.py import all_en           -> build/USRDIR/map, build/USRDIR/onmem, menu files
  4. name_grid.py                      -> English name-entry grid (title/nameentry)
  5. build_eboot.py --strings all_en   -> build/EBOOT.elf (decrypted ELF; --page-wait / --outline passed through)
  6. diary_images.py, ui_images.py, zukan_images.py -> TIM2 picture replacements
  7. install.py --check                (verifies every output against its original; copies nothing)
  8. with --install: install.py        (copies into the RPCS3 game copy; undo with install.py --restore)
build/ is emptied first unless --keep-build. Needs the game copy at tools/paths.py USRDIR and the decrypted ELF at
work/EBOOT.elf (docs/BUILDING.md, "Inputs").
"""
import shutil, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import paths  # noqa: E402

TOOLS = Path(__file__).parent


def run(*args):
    cmd = [sys.executable, *map(str, args)]
    print("\n>>", " ".join(Path(c).name if i == 1 else str(c) for i, c in enumerate(cmd)), flush=True)
    r = subprocess.run(cmd, cwd=paths.ROOT)
    if r.returncode: raise SystemExit(f"step failed ({r.returncode}): {' '.join(map(str, args))}")


def combine(out):
    rows, header = [], None
    for f in sorted((paths.ROOT / "translation" / "en").glob("*.tsv")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip(): continue
            if line.startswith("#"):
                header = header or line
                continue
            rows.append(line)
    keys = [r.split("\t", 1)[0] for r in rows]
    dup = {k for k in keys if keys.count(k) > 1} if len(set(keys)) != len(keys) else set()
    assert not dup, f"duplicate keys across translation/en: {sorted(dup)[:10]}"
    out.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    print(f"combined {len(rows)} rows from translation/en -> {out}")


def main():
    argv = sys.argv[1:]
    opts = dict(zip(argv[::2], argv[1::2]))
    if not (paths.WORK / "EBOOT.elf").exists(): raise SystemExit(f"missing {paths.WORK / 'EBOOT.elf'} (decrypted EBOOT)")
    if not (paths.USRDIR / "EBOOT.BIN").exists(): raise SystemExit(f"missing game copy at {paths.USRDIR}")
    if "--keep-build" not in argv and paths.BUILD.exists():
        shutil.rmtree(paths.BUILD)
    all_en = paths.WORK / "all_en.tsv"
    combine(all_en)
    run(TOOLS / "script.py", "check", all_en)
    run(TOOLS / "script.py", "import", all_en)
    run(TOOLS / "name_grid.py")
    eboot = ["--strings", all_en]
    for k in ("--page-wait", "--outline"):
        if k in opts: eboot += [k, opts[k]]
    run(TOOLS / "build_eboot.py", *eboot)
    for t in ("diary_images.py", "ui_images.py", "zukan_images.py"):
        run(TOOLS / t)
    run(TOOLS / "install.py", "--check")
    if "--install" in argv:
        run(TOOLS / "install.py")
    n = sum(1 for f in paths.BUILD.rglob("*") if f.is_file())
    print(f"\nbuild complete: {n} files under {paths.BUILD}" + (" (installed)" if "--install" in argv else ""))


if __name__ == "__main__":
    main()
