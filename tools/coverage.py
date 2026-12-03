"""Coverage manifests for the English release (docs/translation/COVERAGE.md).

usage: python coverage.py text       structured text: one row per distinct text (stable keys: uid / EBOOT key)
                                      -> docs/translation/coverage/structured_text.tsv and blockers.tsv
       python coverage.py compile    every manifest under docs/translation/coverage/ (kinds disjoint) ->
                                      docs/translation/COVERAGE.tsv
       python coverage.py facts      source facts provable locally -> docs/translation/coverage/source_facts.tsv
       python coverage.py check      recompute text + compile + facts in memory and compare with the committed files

Structured text joins, read-only: the stage-1 and stage-2 partitions (script.py, same rules as `batches`), the
committed English files (translation/en/stage1_*.tsv, stage2_*.tsv) and the curated blocked-row reasons
(coverage/blocked_reasons.tsv, from the review files). Nothing in the stage artifacts is written.
"""
import os, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import paths, script  # noqa: E402

DOC = paths.ROOT / "docs" / "translation"
COV = DOC / "coverage"
EN = paths.ROOT / "translation" / "en"
TEXT_COLS = ["#id", "kind", "first_location", "locations", "stage", "status", "reason_code", "asset_table", "family",
             "unlock", "evidence"]

# excluded-row reason (script.py stage2 reason prefix) -> (reason_code, family, unlock, evidence)
EXCLUDED = [
    ("EBOOT insect nickname/name part", "screen_unproven_insect", "insect UI (EBOOT UTF-8 parts)",
     "live-check the insect list/card screens (save with insects) + insect naming policy",
     "other_text.md: EBOOT UTF-8 before 0x1001d4a0; screen not reached from a new game"),
    ("onmemdata MusiName", "screen_unproven_insect", "insect UI (onmem lists)",
     "live-check the insect list/card screens (save with insects) + insect naming policy",
     "other_text.md: onmemdata lists exported, live use not seen"),
    ("onmemdata NickNameA", "screen_unproven_insect", "insect UI (onmem lists)",
     "live-check the insect nickname screen (save with insects)", "other_text.md: live use not seen"),
    ("onmemdata NickNameB", "screen_unproven_insect", "insect UI (onmem lists)",
     "live-check the insect nickname screen (save with insects)", "other_text.md: live use not seen"),
    ("onmemdata MusiData", "screen_unproven_insect", "insect UI (onmem lists)",
     "live-check the insect card screen (save with insects)", "other_text.md: live use not seen"),
    ("onmemdata SystemDataMsg", "screen_unproven_system", "system-data status messages",
     "observe the system-data check/load/save message once (boot or save)", "other_text.md: live use not seen"),
    ("choice list / haiku phrase", "layout_unproven_choice", "event choice list (dialogue window options)",
     "prove option-line layout: one line per option, width check in script.py + one live choice screen",
     "BATCH_CONTRACT.md: option lines must not wrap; not live-checked"),
    ("highlighted title list", "screen_unproven_title_list", "event <8008> title list",
     "live-check a title-list screen (haiku/diary titles) and its width", "BATCH_CONTRACT.md: screen not live-checked"),
    ("item bottle caps / glass ornaments", "screen_unproven_item67", "item caps/ornaments (probably 0x1ed024)",
     "live-check the cap/ornament screens (save with caps), then opt into proportional like item:5",
     "renderer.md Menus: probably share 0x1ed024; not live-checked"),
    ("glossary todo name", "name_todo", "names (any renderer)", "a reading decision from outside the game data",
     "glossary.tsv status todo; PILOT.md searches"),
    ("name-entry grid tab", "grid_redesign", "name-entry character grid",
     "English name grid (PILOT.md design): Latin page, tab, value table, live name entry", "PILOT.md blockers"),
    ("default player name", "grid_redesign", "name-entry default name", "English name grid first", "STAGE2.md"),
    ("submenu fish", "screen_unproven_submenu", "fishing submenu", "live-check fish submenu", "other_text.md"),
    ("submenu clothes", "screen_unproven_submenu", "clothes submenu", "live-check clothes submenu", "other_text.md"),
    ("submenu subsys", "screen_unproven_submenu", "tweezers/favorites submenu", "live-check subsys", "other_text.md"),
    ("submenu evsys", "screen_unproven_submenu", "stop-fishing prompt", "live-check evsys", "other_text.md"),
    ("submenu diary_", "screen_unproven_submenu", "diary bedtime prompt", "live-check diary prompt", "other_text.md"),
    ("submenu cage_", "screen_unproven_submenu", "insect cage prompts", "live-check cage prompts", "other_text.md"),
]
BLOCKED = {  # reason_code -> (family, unlock)
    "name_unverified": ("dialogue window", "a reading decision (glossary unverified: 大神, 保田, 雪野内, 楡杏寺, 猪茂別)"),
    "name_todo": ("dialogue window", "a reading decision for 良"),
    "insect_naming_policy": ("dialogue window", "apply the insect naming policy (sources, long vowels, abbreviations)"),
    "fixed_cell_budget": ("fixed-cell menu", "proportional opt-in for that menu's draw call (sites not found yet)"),
}


def asset_table(loc):
    p = loc.split(":")
    if loc.startswith("M_"): return f"map/{p[0]}.bin.gzx event {p[1]}"
    if p[0] == "ozicall": return "onmem/ozicall.bin (+ onmemdata copy)"
    if p[0] == "item": return f"submenu/item/item.bin.gzx section {p[1]}"
    if p[0] == "fish": return f"submenu/fish/fish.bin.gzx section {p[1]}"
    if p[0] in ("diary_d", "diary_n"): return f"submenu/diary/{p[0]}.bin.gzx section {p[1]}"
    if p[0] == "subsys": return f"onmem/onmemdata.bin subsys.bin/{p[1]}.bms"
    if p[0] == "evsys": return "onmem/onmemdata.bin evsys.bin"
    if p[0] == "haiku": return f"onmem/onmemdata.bin haiku_data.bin/{p[1]}"
    if p[0] == "nameentry": return f"title/nameentry/nameentry.bin.gzx section {p[1]}"
    if p[0] == "onmem": return f"onmem/onmemdata.bin {p[1]}.bms"
    if p[0] == "settings": return "EBOOT glyph table settings (0x100b2d40)"
    if p[0] == "clothes": return "EBOOT glyph table clothes (0x100b2c00)"
    if p[0] == "cage_catch": return "EBOOT glyph string list cage_catch (0x100b2b00)"
    if p[0] == "cage_msg": return "EBOOT glyph string cage_msg (0x100b2c40)"
    if p[0] == "yesno": return "EBOOT glyph string yesno (0x100a4530)"
    if loc.startswith("0x"): return "EBOOT UTF-8 string"
    return "unknown"


def family_of(loc, cls):
    if cls.startswith("event"): return "dialogue window (proportional, patched)"
    if "item:5" in cls: return "item description (proportional 0x1ed024)"
    if "EBOOT system" in cls: return "system font (EBOOT UTF-8)"
    return "fixed-cell menu"


def en_keys(pattern):
    keys = {}
    for f in sorted(EN.glob(pattern)):
        for l in f.read_text(encoding="utf-8").splitlines()[1:]:
            if l.strip(): keys[l.split("\t")[0]] = f.stem
    return keys


def text_rows():
    locs, todo = {}, script.todo_names()
    try:
        blocked = {l.split("\t")[0]: l.split("\t") for l in (COV / "blocked_reasons.tsv").read_text(encoding="utf-8").splitlines()[1:] if l.strip()}
    except PermissionError:
        blocked = {}
    e1, e2, e3, e4, e5, e6, e7, e8 = (
        en_keys("stage1_*.tsv"), en_keys("stage2_*.tsv"), en_keys("choices_*.tsv"), en_keys("item67_*.tsv"),
        en_keys("insects_*.tsv"), en_keys("submenus_*.tsv"), en_keys("names_*.tsv"), en_keys("haiku_*.tsv"))
    rows = []
    for r in script.batch_rows(locs) + script.eboot_batch_rows():
        key, where = r[0], locs.get(r[0], [r[8]])
        ok1, why1 = script.bulk_class(r[3], where, todo)
        ok2, why2 = (False, "stage 1") if ok1 else script.stage2_class(r[3], where, todo)
        stage = "1" if ok1 else "2" if ok2 else "-"
        first = r[8]
        if stage == "-" and why2.startswith(("name-entry grid tab", "default player name")):
            rows.append([key, "structured_text", first, str(len(where)), "grid", "english", "", asset_table(first),
                         "name-entry character grid", "", "tools/name_grid.py; RPCS3 grid2_names/grid2_confirm"])
            continue
        if stage == "-" and key in e3:
            rows.append([key, "structured_text", first, str(len(where)), "choices", "english", "", asset_table(first),
                         "choice panel (horizontal proportional, patched)", "",
                         f"translation/en/{e3[key]}.tsv; RPCS3 live_gate_walk2/live_d14_belt5"])
            continue
        if stage == "-" and key in e4:
            rows.append([key, "structured_text", first, str(len(where)), "item67", "english", "", asset_table(first),
                         "item caps/ornaments (proportional 0x1ed024)", "",
                         f"translation/en/{e4[key]}.tsv; RPCS3 live_bag_caps3/live_bag_glass"])
            continue
        if stage == "-" and key in e5:
            fam = ("system-data status messages" if first.startswith("onmem:SystemDataMsg")
                   else "insect UI (EBOOT UTF-8 parts)" if first.startswith("0x")
                   else "insect UI (onmem lists, proportional)")
            rows.append([key, "structured_text", first, str(len(where)), "insects", "english", "", asset_table(first),
                         fam, "", f"translation/en/{e5[key]}.tsv; RPCS3 SAVE15 live_jumbo/live_specimen"])
            continue
        if stage == "-" and key in e6:
            rows.append([key, "structured_text", first, str(len(where)), "submenus", "english", "", asset_table(first),
                         "clothes/fish submenus (proportional)", "",
                         f"translation/en/{e6[key]}.tsv; RPCS3 SAVE15 live_clothes/live_fish"])
            continue
        if stage == "-" and key in e7:
            rows.append([key, "structured_text", first, str(len(where)), "names", "english", "", asset_table(first),
                         "dialogue window (proportional, patched)", "",
                         f"translation/en/{e7[key]}.tsv; voice-verified readings in glossary.tsv"])
            continue
        if stage == "-" and key in e8:
            rows.append([key, "structured_text", first, str(len(where)), "haiku", "english", "", asset_table(first),
                         "haiku phrases, titles & driver reveals (horizontal proportional, patched)", "",
                         f"translation/en/{e8[key]}.tsv; build_eboot.py haiku patches"])
            continue
        if stage != "-":
            cls = why1 if ok1 else why2
            enset = {**e1, **e7, **e8} if ok1 else {**e2, **e6, **e7, **e8}
            if key in enset:
                rows.append([key, "structured_text", first, str(len(where)), stage, "english", "", asset_table(first),
                             family_of(first, cls), "", f"translation/en/{enset[key]}.tsv"])
            else:
                b = blocked[key]
                fam, unlock = BLOCKED[b[3]]
                rows.append([key, "structured_text", first, str(len(where)), stage, "blocked", b[3], asset_table(first),
                             fam if b[3] != "fixed_cell_budget" else family_of(first, cls), unlock,
                             f"{b[2]} review: {b[4]}"])
        else:
            m = next(e for e in EXCLUDED if why2.startswith(e[0]))
            rows.append([key, "structured_text", first, str(len(where)), "-", "excluded", m[1], asset_table(first), m[2],
                         m[3], f"{why2}; {m[4]}"])
    assert len(rows) == len({r[0] for r in rows}), "duplicate ids"
    assert {r[0] for r in rows if r[5] == "blocked"} <= set(blocked), "blocked row missing from blocked_reasons.tsv"
    return rows


def blocker_rows(rows):
    """Histogram of every non-English row by (status, reason_code, unlock), with rows and locations, most first."""
    c, nloc = Counter(), Counter()
    for r in rows:
        if r[5] == "english": continue
        k = (r[6], r[9])
        c[k] += 1; nloc[k] += int(r[3])
    out = [["#reason_code", "rows", "locations", "unlock"]]
    for (code, unlock), n in sorted(c.items(), key=lambda x: (-x[1], x[0])):
        out.append([code, str(n), str(nloc[(code, unlock)]), unlock])
    return out


def tsv(rows, cols=None): return "".join("\t".join(r) + "\n" for r in ([cols] if cols else []) + rows)


def compile_rows():
    """COVERAGE.tsv, a compact index of every row of every item manifest (structured_text.tsv, movies.tsv,
    images.tsv ...): kind, id, status, reason_code, manifest. Kinds must be disjoint across manifests and every
    manifest has the columns id, kind, status, reason_code (the details stay in the manifest)."""
    out, kinds = [], {}
    for f in sorted(COV.glob("*.tsv")):
        if f.name in ("blocked_reasons.tsv", "blockers.tsv", "source_facts.tsv") or f.name.endswith("_histogram.tsv") \
                or f.name.startswith("route_trace_"):
            continue
        lines = f.read_text(encoding="utf-8").splitlines()
        cols = lines[0].lstrip("#").split("	")
        assert cols[:2] == ["id", "kind"] and {"status", "reason_code"} <= set(cols), f"{f.name}: schema"
        i, j = cols.index("status"), cols.index("reason_code")
        for l in lines[1:]:
            p = l.split("	")
            assert kinds.setdefault(p[1], f.name) == f.name, f"kind {p[1]} in two manifests"
            out.append([p[1], p[0], p[i], p[j], f.name])
    assert len(out) == len({(r[0], r[1]) for r in out}), "duplicate ids within a kind"
    return sorted(out, key=lambda r: (r[0], r[1]))


RPCS3 = Path(os.environ.get("BN3_RPCS3", Path.home() / "RPCS3"))


def sfo(path):
    """PARAM.SFO key -> value."""
    import struct
    d = Path(path).read_bytes()
    assert d[:4] == b"\0PSF"
    kt, dt, n = struct.unpack_from("<III", d, 8)
    out = {}
    for i in range(n):
        ko, fmt, ln, mx, do = struct.unpack_from("<HHIII", d, 20 + 16 * i)
        k = d[kt + ko:d.index(b"\0", kt + ko)].decode()
        v = d[dt + do:dt + do + ln]
        out[k] = struct.unpack("<I", v)[0] if fmt == 0x404 else v.rstrip(b"\0").decode("utf-8", "replace")
    return out


def fact_rows():
    """Source facts provable from the local copies (no network, nothing downloaded); the rest marked unresolved.
    Evidence names files relative to the game copy / RPCS3 folder, never private paths."""
    import hashlib, struct
    game = paths.USRDIR.parent.parent  # the working copy (PS3_DISC.SFB, PS3_GAME)
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    s = sfo(game / "PS3_GAME" / "PARAM.SFO")
    sfb = (game / "PS3_DISC.SFB").read_bytes()
    eb = script.original(paths.USRDIR / "EBOOT.BIN")
    d = eb.read_bytes()
    _, ver, keyrev, htype, _, hlen, dlen = struct.unpack_from(">IIHHIQQ", d, 0)
    authid, vendor, stype, appver = struct.unpack_from(">QIIQ", d, struct.unpack_from(">QQ", d, 0x20)[1])
    elf = paths.WORK / "EBOOT.elf"
    upd = (RPCS3 / "dev_hdd0" / "game" / s["TITLE_ID"]).exists()
    return [
        ["title_id", s["TITLE_ID"], "proved", "PS3_GAME/PARAM.SFO TITLE_ID; PS3_DISC.SFB title id " + sfb[0x220:0x22a].decode()],
        ["region", "Japan (BCJS: Blu-ray disc, Japan, first party)", "proved", "title id prefix; PARAM.SFO TITLE is Japanese"],
        ["base_media", "disc (category DG)", "proved", "PARAM.SFO CATEGORY=DG; PS3_DISC.SFB present"],
        ["base_version", s["VERSION"], "proved", "PARAM.SFO VERSION; PS3_SYSTEM_VER " + s["PS3_SYSTEM_VER"]],
        ["param_sfo_sha256", sha(game / "PS3_GAME" / "PARAM.SFO"), "proved", "working copy PS3_GAME/PARAM.SFO"],
        ["eboot_bin_sha256", sha(eb), "proved", f"encrypted SELF ({eb.name}), {len(d)} bytes, SCE version {ver}, "
                                                 f"key revision {keyrev}, header type {htype}"],
        ["eboot_self_app_version", f"{appver:016x}", "proved", f"SELF app_info: authid {authid:016x}, vendor {vendor:08x}, self type {stype}"],
        ["eboot_elf_sha256", sha(elf), "proved", f"decrypted ELF work/EBOOT.elf, {elf.stat().st_size} bytes = the SELF data length {dlen}"],
        ["rpcs3_ppu_hash", "PPU-9be88bc3716c8778d89aa239c2fe08f7434cbc4d", "recorded",
         "RPCS3 log for this EBOOT, as recorded in renderer.md (not recomputed here)"],
        ["update_installed", "yes" if upd else "no", "proved", f"RPCS3 dev_hdd0/game/{s['TITLE_ID']} {'present' if upd else 'absent'}"],
        ["update_published", "unknown", "unresolved", "whether an official update exists cannot be checked locally (nothing downloaded)"],
        ["working_copy_equals_disc", "unknown", "unresolved", "the original disc folder on the share is not readable from this "
                                                              "session; earlier sessions compared 5,065 file sizes (STATUS.md), not hashes"],
    ]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("text", "check"):
        rows = text_rows()
        body, hist = tsv(rows, TEXT_COLS), tsv(blocker_rows(rows))
        if cmd == "text":
            (COV / "structured_text.tsv").write_text(body, encoding="utf-8", newline="\n")
            (COV / "blockers.tsv").write_text(hist, encoding="utf-8", newline="\n")
        else:
            assert (COV / "structured_text.tsv").read_text(encoding="utf-8") == body, "structured_text.tsv is stale"
            assert (COV / "blockers.tsv").read_text(encoding="utf-8") == hist, "blockers.tsv is stale"
        st = Counter((r[4], r[5]) for r in rows)
        print(f"structured text: {len(rows)} texts; " + ", ".join(f"stage {s} {k}: {n}" for (s, k), n in sorted(st.items())))
    if cmd in ("compile", "check"):
        body = tsv(compile_rows(), ["#kind", "id", "status", "reason_code", "manifest"])
        if cmd == "compile": (DOC / "COVERAGE.tsv").write_text(body, encoding="utf-8", newline="\n")
        else: assert (DOC / "COVERAGE.tsv").read_text(encoding="utf-8") == body, "COVERAGE.tsv is stale"
        print(f"COVERAGE.tsv: {body.count(chr(10)) - 1} rows")
    if cmd in ("facts", "check"):
        body = tsv(fact_rows(), ["#fact", "value", "status", "evidence"])
        if cmd == "facts": (COV / "source_facts.tsv").write_text(body, encoding="utf-8", newline="\n")
        else: assert (COV / "source_facts.tsv").read_text(encoding="utf-8") == body, "source_facts.tsv is stale"
        print(body, end="")
    if cmd == "check":
        mv = [l.split("\t") for l in (COV / "movies.tsv").read_text(encoding="utf-8").splitlines()[1:]]
        files = sorted(p.name for p in (paths.USRDIR / "movie").glob("*.pam"))
        assert [r[0] for r in mv] == files, "movies.tsv does not list exactly the game's .pam files"
        print(f"movies.tsv: {len(mv)} movies = the game's .pam files")
        print("coverage check: committed manifests match a fresh build")


if __name__ == "__main__":
    main()
