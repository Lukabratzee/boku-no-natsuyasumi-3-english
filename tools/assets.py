"""Image / texture / container inventory of USRDIR, one streamed pass (docs/translation/COVERAGE.md "Images").

usage: python assets.py scan      -> docs/translation/coverage/images.tsv (one row per file that holds images)
                                     and docs/translation/coverage/image_histogram.tsv (formats, containers,
                                     duplicates); work/assets_names.tsv (texture names seen, work file)

Each file is read once (movie/ is covered by movies.py; audio .sgb/.sgd/.at3 is counted, not opened). .gzx = a
4-byte size + gzip (mapfile.load). Per file: SHA-256 of the raw and the decoded bytes (file-level duplicates by
dictionary, never pairwise), the decoded container magic, counts of embedded TIM2 / DDS / PNG signatures, each
TIM2 picture hashed by its exact byte range (texture-level duplicates) with its size, and texture-like names
(*.tm2 / *.dds / *.tex / *.gtf / *.png strings) for the baked-text keyword screen. Stops if the decoded total
passes BUDGET bytes or the run passes MAX_SECONDS (recorded in the histogram).
Baked text: KNOWN = image sets already shown to carry text (findings/other_text.md); other 2D UI images
(submenu/, title/, system/, onmem/sysimg.bin) are candidates; 3D/stage textures only when a texture name matches
KEYWORDS (a lead to review, not proof).
"""
import csv, hashlib, re, struct, sys, time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mapfile, paths  # noqa: E402

COV = paths.ROOT / "docs" / "translation" / "coverage"
AUDIO = (".sgb", ".sgd", ".at3")
BUDGET, MAX_SECONDS = 6 << 30, 1800
SIGS = {"TIM2": b"TIM2", "DDS": b"DDS |", "PNG": b"\x89PNG\r\n\x1a\n"}
NAME_RE = re.compile(rb"[A-Za-z0-9_./-]{2,64}\.(?:tm2|TM2|dds|DDS|tex|gtf|GTF|png|PNG)\b")
KEYWORDS = re.compile(r"kanban|sign|moji|title|logo|name|board|poster|label|menu|font|txt|text|word|ekimei|eki_|"
                      r"hyoushi|book|nikki|zukan|card|ticket|stamp|calendar|clock|haiku|news|letter", re.I)
KNOWN = [  # (path regex, what) from findings/other_text.md
    (r"^submenu/diary/nikki\d+\.tm2", "picture-diary pages (drawn as images)"),
    (r"^submenu/insect_root/(zukan_\d+|book\d+)\.tm2", "insect encyclopedia pages"),
    (r"^title/title/", "title menu"),
    (r"^submenu/root/base\.tm2", "submenu desk (object labels are images)"),
]


def translated_files():
    """Reviewed image builds declared by translation/images/*.tsv."""
    out = set()
    for manifest in sorted((paths.ROOT / "translation" / "images").glob("*.tsv")):
        with manifest.open(encoding="utf-8", newline="") as stream:
            rows = csv.reader(stream, delimiter="\t")
            next(rows)
            for row in rows:
                if row and row[-1] == "reviewed": out.add(row[0])
    return out


def tim2_pictures(d):
    """(offset, size, w, h) of each TIM2 file's first picture, standard TIM2 layout (little-endian): format byte
    0 = a 0x10 header, 1 = header padded to 0x80; the picture header follows (total u32 at +0, width/height u16 at
    +0x14/+0x16); size = header + total. Checked: a diary page parses as 848x600 and ends exactly at the file end;
    a map texture as 2048x2048 with total = 4 MB image + 0x1400 CLUT + 0x100 header."""
    out, i = [], d.find(b"TIM2")
    while i >= 0:
        ps = {0: 0x10, 1: 0x80}.get(d[i + 5] if i + 6 <= len(d) else -1)
        if ps and i + ps + 0x18 <= len(d):
            total, = struct.unpack_from("<I", d, i + ps)
            w, h = struct.unpack_from("<HH", d, i + ps + 0x14)
            if 0x30 <= total <= len(d) - i - ps and 0 < w <= 4096 and 0 < h <= 4096:
                out.append((i, ps + total, w, h))
        i = d.find(b"TIM2", i + 4)
    return out


def dds_dims(d, i):
    if i + 20 > len(d): return None
    h, w = struct.unpack_from("<II", d, i + 12)
    return (w, h) if 0 < w <= 8192 and 0 < h <= 8192 else None


def scan():
    t0, decoded, stopped = time.time(), 0, ""
    root = paths.USRDIR
    files = sorted(p for p in root.rglob("*") if p.is_file() and not p.name.endswith(".orig"))
    hist = Counter()
    raw_groups, dec_groups, tex_groups = defaultdict(list), defaultdict(list), defaultdict(list)
    rows, names = [], []
    translated = translated_files()
    for p in files:
        rel = p.relative_to(root).as_posix()
        top = rel.split("/")[0] if "/" in rel else "."
        ext = p.name.split(".", 1)[1].lower() if "." in p.name else "(none)"
        hist[("file_ext", f"{top}: .{ext}")] += 1
        if top == "movie" or p.suffix.lower() in AUDIO or rel == "EBOOT.BIN":
            hist[("skipped", "movie (movies.py)" if top == "movie" else "audio" if p.suffix.lower() in AUDIO else "EBOOT")] += 1
            continue
        if decoded > BUDGET or time.time() - t0 > MAX_SECONDS:
            stopped = stopped or f"stopped at {rel}: budget"; hist[("skipped", "budget")] += 1; continue
        raw = p.read_bytes()
        d = mapfile.load(p) if p.name.endswith(".gzx") else raw
        decoded += len(d)
        hr, hd = hashlib.sha256(raw).hexdigest(), hashlib.sha256(d).hexdigest()
        raw_groups[hr].append(rel); dec_groups[hd].append(rel)
        magic = d[:4].decode("ascii").strip() if len(d) >= 4 and all(32 <= c < 127 for c in d[:4]) else "binary"
        container = ("gzx>" if p.name.endswith(".gzx") else "") + magic
        hist[("container", f".{ext} -> {container}")] += 1
        counts = {k: d.count(s) for k, s in SIGS.items()}
        if not any(counts.values()): continue
        tims = tim2_pictures(d)
        for (o, n, w, h) in tims:
            tex_groups[hashlib.sha256(d[o:o + n]).hexdigest()].append(f"{rel}@{o:#x}")
            hist[("tim2_size", f"{w}x{h}")] += 1
        dds = [dds_dims(d, m.start()) for m in re.finditer(re.escape(SIGS["DDS"]), d)]
        for wh in dds:
            if wh: hist[("dds_size", f"{wh[0]}x{wh[1]}")] += 1
        for k, n in counts.items(): hist[("image_format", k)] += n
        tn = sorted({m.group().decode() for m in NAME_RE.finditer(d)})
        names += [(rel, n) for n in tn]
        known = next((w for r, w in KNOWN if re.match(r, rel.replace(".gzx", ""))), "")
        hits = sorted({n for n in tn if KEYWORDS.search(n.rsplit("/", 1)[-1])})
        if rel in translated: status, reason, ev = "english", "image_translation_reviewed", "translation/images manifest"
        elif known: status, reason, ev = "localize", "baked_text_known", known
        elif top in ("submenu", "title", "system") or rel == "onmem/sysimg.bin": status, reason, ev = "candidate", "ui_image_unreviewed", "2D UI image, not reviewed"
        elif hits: status, reason, ev = "candidate", "stage_texture_keyword", "name match: " + ", ".join(hits[:6])
        else: status, reason, ev = "unreviewed", "texture_unreviewed", "3D/stage texture, no keyword"
        rows.append([rel, "image_container", status, reason, top, f".{ext}", container,
                     str(counts["TIM2"]), str(counts["DDS"]), str(counts["PNG"]),
                     " ".join(sorted({f"{w}x{h}" for _, _, w, h in tims} | {f"{a}x{b}" for a, b in filter(None, dds)}))[:120],
                     hd[:16], ev])
    # duplicates (dictionary groups, linear)
    dup_dec = {r: g[0] for g in dec_groups.values() if len(g) > 1 for r in g[1:]}
    for r in rows: r.insert(12, dup_dec.get(r[0], ""))
    hist[("duplicates", "files with identical raw bytes (beyond the first)")] = sum(len(g) - 1 for g in raw_groups.values())
    hist[("duplicates", "files with identical decoded bytes (beyond the first)")] = sum(len(g) - 1 for g in dec_groups.values())
    hist[("duplicates", "TIM2 pictures (total)")] = sum(len(g) for g in tex_groups.values())
    hist[("duplicates", "TIM2 pictures distinct")] = len(tex_groups)
    hist[("duplicates", "TIM2 pictures that repeat an earlier one")] = sum(len(g) - 1 for g in tex_groups.values())
    for r in rows: hist[("image_files_by_status", f"{r[2]} / {r[3]}")] += 1
    hist[("run", f"decoded MB {decoded >> 20}; {'complete' if not stopped else stopped}")] += 1
    cols = ["#id", "kind", "status", "reason_code", "top", "ext", "container", "tim2", "dds", "png", "sizes", "decoded_sha256",
            "duplicate_of", "evidence"]
    (COV / "images.tsv").write_text("".join("\t".join(r) + "\n" for r in [cols] + rows), encoding="utf-8", newline="\n")
    hrows = [["#group", "key", "count"]] + [[g, k, str(n)] for (g, k), n in sorted(hist.items()) if n]
    (COV / "image_histogram.tsv").write_text("".join("\t".join(r) + "\n" for r in hrows), encoding="utf-8", newline="\n")
    (paths.WORK / "assets_names.tsv").write_text("".join(f"{a}\t{b}\n" for a, b in names), encoding="utf-8")
    print(f"{len(files)} files, {len(rows)} hold images; decoded {decoded >> 20} MB in {time.time() - t0:.0f} s; {stopped or 'complete'}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["scan"]: scan()
    else: print(__doc__)
