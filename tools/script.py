"""Export the event text (map files + dinner calls) for translation, and import translations into rebuilt files.

usage:
  python script.py export [--out work/script]
      -> map_items.tsv  (one row per text item: uid, file, entry, item, voice clip, Japanese)
         map_unique.tsv (one row per distinct Japanese text: uid, files, first location, Japanese)
      Rows come from map/M_*.bin.gzx (file = M_xxx, entry = hex id), onmem/ozicall.bin (file = ozicall,
      entry = EVxxxxxx, its archive entry name without .bin) and the menu records of MENUS (file = nameentry,
      entry = section, item = record index: the title-flow prompts, choices and button legend).
  python script.py batches [--size 200] [--out work/batches]
      translation batches for a translator or drafting workflow: one row per distinct text with constraints and context
      (docs/translation/BATCH_CONTRACT.md); a filled batch file (script_* and/or eboot_* rows, also combined in one
      file) is itself a translation file for check, import and build_eboot.py --strings
  python script.py check <translation.tsv>
      validate before building, script and EBOOT keys alike (protected {name}/{num}/page breaks/control codes,
      importable characters, line width, lines per dialogue page, menu widths; EBOOT strings and settings records
      applied to an in-memory EBOOT copy: in-place fit or relocation); report -> <translation.tsv>.report.tsv with
      an error/warning class per row; exit 1 on errors. import skips EBOOT keys (build_eboot.py --strings takes
      them) and build_eboot skips script keys, so one combined file goes through all three unchanged.
  python script.py import <translation.tsv> [--out build/USRDIR/map] [--onmem-out build/USRDIR/onmem]
                          [--only M_D03000,ozicall,...]
      translation.tsv: key <TAB> English   (# = comment; empty English = keep Japanese)
        key = uid: the shared translation, used for that Japanese text everywhere (the default);
        key = FILE:entry:item (e.g. M_D03000:a:18 or ozicall:EV015220:4, as in map_unique.tsv's "first" column):
              one location only, overriding the uid's text there. A location that matches no text item is reported.
      -> rebuilt .bin.gzx for every map file with at least one translated item; if any dinner-call item is
         translated, onmem/ozicall.bin and onmem/onmemdata.bin (whose ozicall.bin entry is replaced by the same
         bytes). Both are verified before writing: same entries and item counts, each translated item exactly as
         written, every other item and every other onmemdata.bin entry byte-identical to the original.
         Translated menu records -> <onmem-out>/../title/nameentry/nameentry.bin.gzx (one plain line each, no
         wrapping; verified: other sections byte-identical, record counts unchanged).

uid = first 10 hex digits of SHA-1 over the item's glyph words (the text up to and including 0x8000/0x8001), so the
same Japanese text has the same uid in every file (day/night variants) and across runs.
Japanese markup (export): glyphs as characters, | = line break (8001), <pXX> = page break 8002 XX, <qXX> = page
end 800b XX (0xafb68 consumes its argument word like 8002's; the next page starts after it),
<XXXX> = other control words; the player-name placeholder 8003 ... 8007 8007 is shown as {name}, the number
placeholder 800a ... 8007 8007 as {num}.
English markup (import): ASCII letters, digits and . , : ; ? ! / ' -  ({n} = glyph n, e.g. {1591} = ...),
<pXX>/<qXX> page breaks (keep the Japanese page breaks and their arguments, in order), {name} = the item's own
name placeholder, | = forced line break. Lines are wrapped automatically to the dialogue width (mapedit.MAX_W).
Reads the original files from extract/PS3_GAME/USRDIR/map (a <file>.orig next to a file is used instead, so
installed test builds are never re-translated).
"""
import hashlib, re, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import archive, mapfile, mapedit, paths, poke  # noqa: E402

MAP_DIR = paths.USRDIR / "map"
ONMEM = paths.USRDIR / "onmem"
OZ, OZ_NESTED = "ozicall.bin", "onmemdata.bin"  # dinner calls; byte-identical copy as onmemdata.bin's ozicall.bin
# Top-level onmemdata.bin text lists: 0x8001-terminated record lists (mapfile.records: strict parse, byte-identical
# round trip), records addressed by index. Button = button legends (live: record 1 もどる is the belongings
# screen's ⓞ legend, RPCS3 marker), SystemDataMsg = system-data check/load/save messages, NickNameA/B = insect
# nickname first/second parts (composed into one name; the EBOOT also has UTF-8 nickname parts), MusiName = insect
# names, MusiData = insect-card labels and fragments (（ 通り名／ ） 月 日採取 勝 敗). Only Button is seen on screen;
# whether other copies exist is not established. Not listed: tate_yoko.bms (the punctuation remap table, not text)
# and subsys.bin's .bms (an unused older copy: the item menu reads submenu/item).
ONMEM_LISTS = ("Button", "SystemDataMsg", "NickNameA", "NickNameB", "MusiName", "MusiData")
SUBSYS_LISTS = ("JumboMsg", "InsectList")  # live tweezers sort & favorite-beetle lists inside onmemdata's subsys.bin
EVSYS = "evsys.bin"                        # stop-fishing prompt inside onmemdata.bin
HAIKU = "haiku_data.bin"                   # 68 haiku combination titles + driver reveal speeches inside onmemdata.bin
# Menu text whose format and live copy are confirmed in RPCS3 (findings/other_text.md), per section:
#   "rec" = 0x8001-terminated record list (mapfile.records): one line each;
#   "str" = 0x8000-terminated string list (mapfile.strings): 0x8001 = line break inside.
# Entries are addressed by index. title/nameentry: 1 = title-flow prompts and choices, 2 = class/name prompts and
# tabs, 6 = button legend. submenu/item (the belongings menu reads this copy, not onmemdata's subsys.bin):
# 3 = screen title, 4 = item names, 5 = item descriptions, 6 = bottle-cap descriptions, 7 = glass ornaments.
# submenu/fish: 2..5 = fishing gear headers, rigs, fish names & descriptions. submenu/diary: 2 = bedtime diary prompt.
MENUS = {"nameentry": ("title/nameentry/nameentry.bin.gzx", {1: "rec", 2: "rec", 6: "rec"}),
         "item": ("submenu/item/item.bin.gzx", {3: "rec", 4: "rec", 5: "str", 6: "str", 7: "str"}),
         "fish": ("submenu/fish/fish.bin.gzx", {2: "rec", 3: "str", 4: "rec", 5: "str"}),
         "diary_d": ("submenu/diary/diary_d.bin.gzx", {2: "str"}),
         "diary_n": ("submenu/diary/diary_n.bin.gzx", {2: "str"})}
LISTS = {"rec": (mapfile.records, mapfile.join_records), "str": (mapfile.strings, mapfile.join_strings)}
GLYPHS = paths.ROOT / "translation" / "glyphs.tsv"
NAME_RE = re.compile(r"<8003>(.*?)<8007><8007>")
NUM_RE = re.compile(r"<800a>(.*?)<8007><8007>")  # a number placeholder (e.g. days since the last bath), shown as {num}


def original(path):
    o = path.with_name(path.name + ".orig")
    return o if o.exists() else path


def entry_text_items(entry):
    """Yield (item_index, voice_name or '', words) for every text item of one event entry (u32 n, offsets, items)."""
    its = mapfile.items(entry, 0, len(entry))
    for k, (a, b) in enumerate(its):
        if not a: continue
        blob = entry[a:b]
        if mapfile.classify(blob) != "text": continue
        ws = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
        while ws and ws[-1] == 0: ws.pop()
        voice = ""
        if k and its[k - 1][0]:
            pa, pb = its[k - 1]
            prev = entry[pa:pb]
            if prev[:4] == b"SGXD":
                i = prev.find(b"NAME")
                voice = prev[i + 32:].split(b"\0")[0].decode("ascii", "replace") if i >= 0 else "?"
        yield k, voice, ws


def text_items_n(d):
    """Yield (entry_id, nth, item_index, voice_name or '', words) for every text item of a decompressed map file;
    nth = occurrence of that entry id (some files repeat an id: separate copies, all to be translated)."""
    secs = mapfile.sections(d)
    so, ss = secs[mapedit.EVENT]
    if not ss: return
    seen = {}
    for eid, esize, eoff in mapfile.entries(d, so, ss):
        nth = seen[eid] = seen.get(eid, -1) + 1
        for k, voice, ws in entry_text_items(d[so + eoff:so + eoff + esize]):
            yield eid, nth, k, voice, ws


def text_items(d):
    """Yield (entry_id, item_index, voice_name or '', words) for every text item of a decompressed map file."""
    for eid, nth, k, voice, ws in text_items_n(d):
        yield eid, k, voice, ws


def oz_text_items(d):
    """Yield (EV name without .bin, item_index, voice, words) for every text item of onmem/ozicall.bin."""
    for name, data in archive.parse(d):
        if data is None: continue
        for k, voice, ws in entry_text_items(data):
            yield name[:-4], k, voice, ws


def menu_items(d, sections):
    """Yield (section, index, words + [0x8000], max line length in cells) for the non-empty entries of the menu
    sections ({section: "rec"|"str"}) of a section-table file; the 0x8000 makes a uid equal to that of the same
    text as an event text item (e.g. はい)."""
    for s, kind in sections.items():
        o, size = mapfile.sections(d)[s]
        for k, ws in enumerate(LISTS[kind][0](d[o:o + size])):
            if ws: yield s, k, ws + [0x8000], cells(ws)


def cells(words):
    """Longest line, in fixed cells (glyphs), of words with 0x8001 line breaks."""
    lines, n = [], 0
    for w in words:
        if w == 0x8001: lines.append(n); n = 0
        elif w < 0x8000: n += 1
    return max(lines + [n])


def uid(words):
    return hashlib.sha1(struct.pack(">%dH" % len(words), *words)).hexdigest()[:10]


def markup(words, names):
    out, k = [], 0
    while k < len(words):
        w = words[k]
        if w == 0x8000: break
        if w == 0x8001: out.append("|")
        elif w == 0x8002: out.append(f"<p{words[k + 1]:x}>"); k += 1
        elif w == 0x800b: out.append(f"<q{words[k + 1]:x}>"); k += 1
        elif w > 0x8000: out.append(f"<{w:x}>")
        else: out.append(names.get(w, f"{{{w}}}"))
        k += 1
    s = "".join(out)
    return NUM_RE.sub("{num}", NAME_RE.sub("{name}", s))


def all_items():
    """Yield (file stem, entry, item, location key, words, kind, note) for every exportable text, in export order.
    kind = "event" (map/dinner-call text: wrapped, {name}, page breaks) or the menu section kind "rec"/"str";
    note = voice clip (event text) or "max_cells=N" (menus); file name for the uniq table."""
    for f in sorted(MAP_DIR.glob("M_*.bin.gzx")):
        stem = f.name.split(".")[0]
        for eid, k, voice, ws in text_items(mapfile.load(original(f))):
            yield stem, f"{eid:x}", k, f"{stem}:{eid:x}:{k}", ws, "event", voice, f.name
    for ev, k, voice, ws in oz_text_items(original(ONMEM / OZ).read_bytes()):
        yield "ozicall", ev, k, f"ozicall:{ev}:{k}", ws, "event", voice, OZ
    for stem, (rel, secs) in MENUS.items():
        for s, k, ws, mc in menu_items(mapfile.load(original(paths.USRDIR / rel)), secs):
            yield stem, str(s), k, f"{stem}:{s}:{k}", ws, secs[s], f"max_cells={mc}", Path(rel).name
    ents = dict(archive.parse(original(ONMEM / OZ_NESTED).read_bytes()))
    for name in ONMEM_LISTS:
        for k, ws in enumerate(mapfile.records(ents[name + ".bms"])):
            if ws: yield "onmem", name, k, f"onmem:{name}:{k}", ws + [0x8000], "rec", f"max_cells={cells(ws)}", OZ_NESTED
    sub_ents = dict(archive.parse(ents["subsys.bin"]))
    for name in SUBSYS_LISTS:
        for k, ws in enumerate(mapfile.strings(sub_ents[name + ".bms"])):
            if ws: yield "subsys", name, k, f"subsys:{name}:{k}", ws + [0x8000], "str", f"max_cells={cells(ws)}", "subsys.bin"
    for k, voice, ws in entry_text_items(ents[EVSYS]):
        yield "evsys", "0", k, f"evsys:0:{k}", ws, "event", voice, EVSYS
    hd_ents = dict(archive.parse(ents[HAIKU]))
    for k, ws in enumerate(mapfile.strings(hd_ents["fixed_title.bms"])):
        if ws: yield "haiku", "fixed_title", k, f"haiku:fixed_title:{k}", ws + [0x8000], "event", "", HAIKU
    for tname, tblob in archive.parse(hd_ents["title_msg.bin"]):
        if tblob:
            ws = list(struct.unpack(">%dH" % (len(tblob) // 2), tblob))
            yield "haiku", tname[:-4], 0, f"haiku:{tname[:-4]}:0", ws, "event", "", HAIKU


def export(out_dir):
    names = mapfile.glyph_names(GLYPHS)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, uniq = [], {}
    for stem, entry, k, loc, ws, kind, note, fname in all_items():  # menus: the voice column is the line budget
        u, ja = uid(ws), markup(ws, names)
        rows.append(f"{u}\t{stem}\t{entry}\t{k}\t{note}\t{ja}")
        if u not in uniq: uniq[u] = [set(), loc, ja]
        uniq[u][0].add(fname)
    (out_dir / "map_items.tsv").write_text("uid\tfile\tentry\titem\tvoice\tja\n" + "\n".join(rows) + "\n", encoding="utf-8")
    (out_dir / "map_unique.tsv").write_text(
        "uid\tfiles\tfirst\tja\n" + "\n".join(f"{u}\t{len(v[0])}\t{v[1]}\t{v[2]}" for u, v in uniq.items()) + "\n",
        encoding="utf-8")
    chars = sum(len(re.sub(r"<[^>]*>|\||\{name\}", "", v[2])) for v in uniq.values())
    print(f"{len(rows)} text items, {len(uniq)} distinct texts (~{chars} Japanese characters) -> {out_dir}")


def name_placeholder(words, start=0x8003):
    """The item's own placeholder words, `start` ... 8007 8007 (0x8003 = player name, 0x800a = number), or for the
    name the standard one (default name ボク)."""
    for i, w in enumerate(words):
        if w == start:
            j = i + 1
            while j + 1 < len(words) and not (words[j] == 0x8007 and words[j + 1] == 0x8007): j += 1
            return words[i:j + 2]
    assert start == 0x8003, "this text has no number placeholder for {num}"
    return [0x8003, 0x00fe, 0x00d1, 0x8007, 0x8007]


def wrap(english, words):
    """English markup -> encoded text item bytes, wrapped to mapedit.MAX_W per line."""
    if words and words[-1] == 0x8001 and english.endswith("|"): english = english[:-1]
    name = "".join(f"<{w:04x}>" for w in name_placeholder(words))
    if "{num}" in english: english = english.replace("{num}", "".join(f"<{w:04x}>" for w in name_placeholder(words, 0x800a)))
    pages = re.split(r"(<[pq][0-9a-fA-F]+>)", english.replace("{name}", name))
    out = []
    for part in pages:
        if re.fullmatch(r"<[pq][0-9a-fA-F]+>", part): out.append(part); continue
        lines = []
        for forced in part.split("|"):
            line = ""
            for word in forced.split(" "):
                cand = word if not line else line + " " + word
                if line and mapedit.line_widths(mapedit.encode_text(cand))[0] > mapedit.MAX_W:
                    lines.append(line); line = word
                else:
                    line = cand
            lines.append(line)
        out.append("|".join(lines))
    blob = mapedit.encode_text("".join(out))
    if words and words[-1] == 0x8001:  # items that run on into the next item end with a line break, not 0x8000
        ws = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
        ws[ws.index(0x8000)] = 0x8001
        blob = struct.pack(">%dH" % len(ws), *ws)
    return blob


# Ordinary event choices use 0x8001 as an option separator, not a dialogue line break: keep them out of dialogue
# wrapping, since an added line would add a selectable option. Live-proven in RPCS3 (25 Nov 2026, RUNTIME.md) with
# the patched horizontal proportional choice panel (build_eboot.py CHOICE_CAVE + CHOICE_LAYOUT_PATCHES): 704 px box,
# text_x = box_x + 104, 28 px right margin -> 572 px inner width at choice scale 32.0 = 543.4 px in dialogue-scale
# (30.4) units used by mapedit.line_widths(). Keep CHOICE_MAX_W = 540 px (@30.4, <= 568 px @32.0) for 2/3 options.
CHOICE_MAX_W = {2: 540, 3: 540, 24: 440, 25: 440}


def choice_options(text):
    """The options of a plain 2/3-option choice or 24/25-option trailing-| topic menu, else None."""
    if controls(text) or event_shape(text) != "other": return None
    parts = text.split("|")
    if len(parts) >= 24 and parts[-1] == "" and len(parts) - 1 in CHOICE_MAX_W and all(parts[:-1]):
        return parts[:-1]
    return parts if len(parts) in (2, 3) and all(parts) else None


def choice_count_words(words):
    """Option count for the encoded form of choice_options(), or 0 when this is another event-text family."""
    parts, n = [], 0
    for w in words:
        if w == 0x8000: break
        if w == 0x8001: parts.append(n); n = 0
        elif w < 0x8000: n += 1
        else: return 0
    parts.append(n)
    if len(parts) >= 24 and parts[-1] == 0 and len(parts) - 1 in CHOICE_MAX_W and all(parts[:-1]):
        return len(parts) - 1
    return len(parts) if len(parts) in (2, 3) and all(parts) else 0


def encode_choice(english, words):
    """Encode an ordinary or scrollable topic choice exactly as written: same option count, no wrapping."""
    count = choice_count_words(words)
    options = choice_options(english)
    if not count or options is None or len(options) != count:
        raise ValueError(f"choice needs exactly {count or '2 or 3'} non-empty options")
    trailing = count >= 24 and len(words) >= 2 and words[-2] == 0x8001
    blob = mapedit.encode_text("|".join(options))
    widths = mapedit.line_widths(blob)
    if len(widths) != count:
        raise ValueError(f"choice encoded as {len(widths)} options, expected {count}")
    if max(widths) > CHOICE_MAX_W[count]:
        raise ValueError(f"choice option is {max(widths)} px wide (max {CHOICE_MAX_W[count]} for {count} options)")
    if trailing:
        ws = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
        end = ws.index(0x8000)
        ws = ws[:end] + [0x8001, 0x8000]
        if len(ws) % 2: ws.append(0)
        blob = struct.pack(">%dH" % len(ws), *ws)
    return blob


LOC_RE = re.compile(r"^(M_\w+:[0-9a-f]+|ozicall:EV\w+|evsys:0|haiku:\w+|onmem:[A-Za-z]+|subsys:[A-Za-z]+|(" + "|".join(MENUS) + r"):\d+):\d+$")


def load_translations(tsv, skipped=None):
    """{key: English}; key = uid (shared default) or FILE:entry:item (one location, overrides the uid). EBOOT keys
    (0x... address, settings:n: a combined translation file) are not script text: they are counted in
    skipped["eboot"] (build_eboot.py --strings applies them); any other key is an error."""
    import eboot_strings
    tr = {}
    for n, line in enumerate(Path(tsv).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#") or line.startswith("uid\t"): continue
        f = line.split("\t")
        if not (re.fullmatch(r"[0-9a-f]{10}", f[0]) or LOC_RE.match(f[0])):
            assert eboot_strings.eboot_key(f[0]) is not None, f"{tsv}:{n}: bad key {f[0]!r}"
            if skipped is not None and len(f) >= 2 and f[1].strip(): skipped["eboot"] = skipped.get("eboot", 0) + 1
            continue
        if len(f) >= 2 and f[1].strip(): tr[f[0]] = f[1]
    return tr


def pick(tr, loc, words):
    """The English for one item: its location override, else its uid's shared text, else None."""
    if loc in tr: return tr[loc]
    return tr.get(uid(words))


def verify_onmem(oz, om, new_oz, new_om, written, lists, sub_lists=None, ev_written=None, hk_titles=None, hk_msgs=None):
    """Round-trip check of rebuilt ozicall.bin / onmemdata.bin against the originals. written = {EV name: {item
    index: item bytes}} (new_oz is None when no dinner call changed); lists = {list name: {record index: words}}.
    Every other item, record and onmemdata.bin entry must be byte-identical. Raises AssertionError."""
    sub_lists, ev_written = sub_lists or {}, ev_written or {}
    hk_titles, hk_msgs = hk_titles or {}, hk_msgs or {}
    if new_oz is not None:
        old, new = archive.parse(oz), archive.parse(new_oz)
        assert [n for n, _ in old] == [n for n, _ in new], "ozicall.bin: entry names/slots changed"
        for (name, a), (_, b) in zip(old, new):
            if a is None: assert b is None; continue
            ia, ib = mapfile.items(a, 0, len(a)), mapfile.items(b, 0, len(b))
            assert len(ia) == len(ib), f"{name}: item count changed"
            for k, ((s0, e0), (s1, e1)) in enumerate(zip(ia, ib)):
                want = written.get(name, {}).get(k, a[s0:e0])  # translated: exactly what was written; else original
                assert b[s1:e1] == want, f"{name} item {k} differs"
        assert archive.rebuild(new_oz, {}) == new_oz, "ozicall.bin not canonical"
    olds, news = archive.parse(om), archive.parse(new_om)
    assert [n for n, _ in olds] == [n for n, _ in news], "onmemdata.bin: entry names/slots changed"
    for (name, a), (_, b) in zip(olds, news):
        if name == OZ: assert b == (new_oz if new_oz is not None else a), "onmemdata.bin: ozicall.bin not as expected"
        elif name == EVSYS and ev_written:
            ia, ib = mapfile.items(a, 0, len(a)), mapfile.items(b, 0, len(b))
            assert len(ia) == len(ib), "evsys.bin: item count changed"
            for k, ((s0, e0), (s1, e1)) in enumerate(zip(ia, ib)):
                assert b[s1:e1] == ev_written.get(k, a[s0:e0]), f"evsys.bin item {k} differs"
        elif name == HAIKU and (hk_titles or hk_msgs):
            ha, hb = archive.parse(a), archive.parse(b)
            assert [n for n, _ in ha] == [n for n, _ in hb], "haiku_data.bin: entry names changed"
            for (hn, x), (_, y) in zip(ha, hb):
                if hn == "fixed_title.bms" and hk_titles:
                    ra, rb = mapfile.strings(x), mapfile.strings(y)
                    assert len(ra) == len(rb), "fixed_title.bms: string count changed"
                    for k, (sx, sy) in enumerate(zip(ra, rb)):
                        assert sy == hk_titles.get(k, sx), f"fixed_title.bms string {k} differs"
                elif hn == "title_msg.bin" and hk_msgs:
                    ta, tb = archive.parse(x), archive.parse(y)
                    assert [n for n, _ in ta] == [n for n, _ in tb], "title_msg.bin: entry names changed"
                    for (tn, tx), (_, ty) in zip(ta, tb):
                        assert ty == hk_msgs.get(tn, tx), f"title_msg.bin {tn} differs"
                    assert archive.rebuild(y, {}) == y, "title_msg.bin not canonical"
                else: assert y == x, f"haiku_data.bin: {hn} changed"
            assert archive.rebuild(b, {}) == b, "haiku_data.bin not canonical"
        elif name == "subsys.bin" and sub_lists:
            sa, sb = archive.parse(a), archive.parse(b)
            assert [n for n, _ in sa] == [n for n, _ in sb], "subsys.bin: entry names changed"
            for (sn, x), (_, y) in zip(sa, sb):
                if sn[:-4] in sub_lists:
                    ra, rb = mapfile.strings(x), mapfile.strings(y)
                    assert len(ra) == len(rb), f"subsys {sn}: string count changed"
                    for k, (sx, sy) in enumerate(zip(ra, rb)):
                        assert sy == sub_lists[sn[:-4]].get(k, sx), f"subsys {sn} string {k} differs"
                else: assert y == x, f"subsys.bin: {sn} changed"
            assert archive.rebuild(b, {}) == b, "subsys.bin not canonical"
        elif name[:-4] in lists:
            ra, rb = mapfile.records(a), mapfile.records(b)
            assert len(ra) == len(rb), f"{name}: record count changed"
            for k, (x, y) in enumerate(zip(ra, rb)):
                assert y == lists[name[:-4]].get(k, x), f"{name} record {k} differs"
        else: assert b == a, f"onmemdata.bin: {name} changed"
    assert archive.rebuild(new_om, {}) == new_om, "onmemdata.bin not canonical"


def import_onmem(tr, out_dir, used, do_oz=True, do_lists=True):
    """Translate onmem/ozicall.bin (written twice: the file and its byte-identical copy inside onmemdata.bin) and
    the ONMEM_LISTS / SUBSYS_LISTS / evsys.bin entries of onmemdata.bin; verify; write the changed files."""
    oz, om = original(ONMEM / OZ).read_bytes(), original(ONMEM / OZ_NESTED).read_bytes()
    ents = dict(archive.parse(om))
    assert ents[OZ] == oz, "the two ozicall.bin copies differ"
    names = mapfile.glyph_names(GLYPHS)
    new_entries, written = {}, {}
    for name, entry in (archive.parse(oz) if do_oz else []):
        if entry is None: continue
        for k, voice, ws in entry_text_items(entry):
            loc = f"ozicall:{name[:-4]}:{k}"
            en = pick(tr, loc, ws)
            if en is None: continue
            used.add(loc if loc in tr else uid(ws))
            blob = wrap(en, ws)
            if max(mapedit.line_widths(blob)) > mapedit.MAX_W:
                print(f"warning: {loc} has a word wider than a line")
            entry = mapedit.replace_in_entry(entry, k, blob)  # indices are kept, so later items stay addressable
            written.setdefault(name, {})[k] = blob
        if name in written: new_entries[name] = entry
    lists, sub_lists, ev_written, hk_titles, hk_msgs, repl = {}, {}, {}, {}, {}, {}
    for name in (ONMEM_LISTS if do_lists else ()):
        recs = mapfile.records(ents[name + ".bms"])
        for k, ws in enumerate(recs):
            loc = f"onmem:{name}:{k}"
            en = pick(tr, loc, ws + [0x8000]) if ws else None
            if en is None: continue
            used.add(loc if loc in tr else uid(ws + [0x8000]))
            cap = prop_menu_cap(loc)
            recs[k] = lists.setdefault(name, {})[k] = encode_menu(en, "rec", loc, cap is not None)
            if cap is not None and prop_cells(recs[k]) > cap:
                print(f"warning: {loc}: a line is {prop_cells(recs[k]):.1f} units, the live capacity is {cap}")
            elif cap is None and cells(recs[k]) > cells(ws):
                print(f"warning: {loc}: a line is {cells(recs[k])} cells, the original's longest is {cells(ws)}")
        if name in lists: repl[name + ".bms"] = mapfile.join_records(recs)
    if do_lists:
        sub_raw = ents["subsys.bin"]
        sub_ents = dict(archive.parse(sub_raw))
        sub_repl = {}
        for name in SUBSYS_LISTS:
            strs = mapfile.strings(sub_ents[name + ".bms"])
            for k, ws in enumerate(strs):
                loc = f"subsys:{name}:{k}"
                en = pick(tr, loc, ws + [0x8000]) if ws else None
                if en is None: continue
                used.add(loc if loc in tr else uid(ws + [0x8000]))
                cap = prop_menu_cap(loc)
                strs[k] = sub_lists.setdefault(name, {})[k] = encode_menu(en, "str", loc, cap is not None)
                if cap is not None and prop_cells(strs[k]) > cap:
                    print(f"warning: {loc}: a line is {prop_cells(strs[k]):.1f} units, the live capacity is {cap}")
            if name in sub_lists: sub_repl[name + ".bms"] = mapfile.join_strings(strs)
        if sub_repl: repl["subsys.bin"] = archive.rebuild(sub_raw, sub_repl)
        ev_entry = ents[EVSYS]
        for k, voice, ws in entry_text_items(ev_entry):
            loc = f"evsys:0:{k}"
            en = pick(tr, loc, ws)
            if en is None: continue
            used.add(loc if loc in tr else uid(ws))
            blob = encode_choice(en, ws) if choice_options(markup(ws, names)) else wrap(en, ws)
            s0, e0 = mapfile.items(ev_entry, 0, len(ev_entry))[k]
            old_len = e0 - s0
            if len(blob) <= old_len:
                blob = blob + b"\x00" * (old_len - len(blob))
            elif (len(blob) - old_len) % 128:
                blob = blob + b"\x00" * (128 - (len(blob) - old_len) % 128)
            ev_entry = mapedit.replace_in_entry(ev_entry, k, blob)
            ev_written[k] = blob
        if ev_written: repl[EVSYS] = ev_entry
        hd_raw = ents[HAIKU]
        hd_ents = dict(archive.parse(hd_raw))
        hd_repl = {}
        ft_strs = mapfile.strings(hd_ents["fixed_title.bms"])
        for k, ws in enumerate(ft_strs):
            loc = f"haiku:fixed_title:{k}"
            en = pick(tr, loc, ws + [0x8000]) if ws else None
            if en is None: continue
            used.add(loc if loc in tr else uid(ws + [0x8000]))
            blob = wrap(en, ws + [0x8000])
            ws2 = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
            ft_strs[k] = hk_titles[k] = ws2[:ws2.index(0x8000)]
        if hk_titles: hd_repl["fixed_title.bms"] = mapfile.join_strings(ft_strs)
        tm_raw = hd_ents["title_msg.bin"]
        for tname, tblob in archive.parse(tm_raw):
            if not tblob: continue
            ws = list(struct.unpack(">%dH" % (len(tblob) // 2), tblob))
            loc = f"haiku:{tname[:-4]}:0"
            en = pick(tr, loc, ws)
            if en is None: continue
            used.add(loc if loc in tr else uid(ws))
            blob = wrap(en, ws)
            if max(mapedit.line_widths(blob)) > mapedit.MAX_W:
                print(f"warning: {loc} has a word wider than a line")
            ws2 = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
            hk_msgs[tname] = struct.pack(">%dH" % (ws2.index(0x8000) + 1), *ws2[:ws2.index(0x8000) + 1])
        if hk_msgs: hd_repl["title_msg.bin"] = archive.rebuild(tm_raw, hk_msgs)
        if hd_repl: repl[HAIKU] = archive.rebuild(hd_raw, hd_repl)
    if not written and not lists and not sub_lists and not ev_written and not hk_titles and not hk_msgs: return 0, 0
    new_oz = archive.rebuild(oz, new_entries) if written else None
    if new_oz is not None: repl[OZ] = new_oz
    new_om = archive.rebuild(om, repl)
    verify_onmem(oz, om, new_oz, new_om, written, lists, sub_lists, ev_written, hk_titles, hk_msgs)
    out_dir.mkdir(parents=True, exist_ok=True)
    if new_oz is not None: (out_dir / OZ).write_bytes(new_oz)
    (out_dir / OZ_NESTED).write_bytes(new_om)
    n_other = (sum(len(v) for v in lists.values()) + sum(len(v) for v in sub_lists.values())
               + len(ev_written) + len(hk_titles) + len(hk_msgs))
    return sum(len(v) for v in written.values()), n_other


def verify_menu(d, new, secs, written):
    """Round-trip check of a rebuilt menu file: the same sections; outside `secs` byte-identical; in `secs` the
    same entry count, each entry exactly as written ({(section, index): words}) or as in the original."""
    a, b = mapfile.sections(d), mapfile.sections(new)
    assert len(a) == len(b), "section count changed"
    for i, ((oa, sa), (ob, sb)) in enumerate(zip(a, b)):
        if i not in secs:
            assert d[oa:oa + sa] == new[ob:ob + sb], f"section {i} changed"; continue
        split = LISTS[secs[i]][0]
        ra, rb = split(d[oa:oa + sa]), split(new[ob:ob + sb])
        assert len(ra) == len(rb), f"section {i}: entry count changed"
        for k, (x, y) in enumerate(zip(ra, rb)):
            assert y == written.get((i, k), x), f"section {i} entry {k} differs"


MENU_SPACE = 1834  # = build_eboot.MENU_SPACE: an empty glyph, the English space in proportional (orientation 4) menus


def encode_menu(en, kind, loc, proportional=False):
    """Menu English -> glyph words: ASCII as in poke.py and {n} glyphs; | = line break in "str" entries only.
    proportional (a PROPORTIONAL_MENUS list): spaces become MENU_SPACE, which only the menu table draws narrow,
    so the full-width space of Japanese text keeps its cell."""
    assert not re.search(r"<[pq]|\{name\}|\{num\}", en), f"{loc}: no page breaks, {{name}} or {{num}} in menu text"
    assert kind == "str" or "|" not in en, f"{loc}: a record is one line (no |)"
    words = []
    for j, line in enumerate(en.split("|")):
        if j: words.append(0x8001)
        words += poke.encode(line)
    return [MENU_SPACE if w == 0 else w for w in words] if proportional else words


def import_menus(tr, out_root, used, only=None):
    """Translate the MENUS entries; verify; write each changed file under out_root (= build/USRDIR)."""
    n = 0
    for stem, (rel, secs) in MENUS.items():
        if only and stem not in only: continue
        src = original(paths.USRDIR / rel)
        raw, d = src.read_bytes(), mapfile.load(src)
        new, written = d, {}
        for s, kind in secs.items():
            split, join = LISTS[kind]
            o, size = mapfile.sections(new)[s]
            ents = split(new[o:o + size])
            for k, ws in enumerate(ents):
                loc = f"{stem}:{s}:{k}"
                en = pick(tr, loc, ws + [0x8000]) if ws else None
                if en is None: continue
                used.add(loc if loc in tr else uid(ws + [0x8000]))
                cap = prop_menu_cap(loc)
                ents[k] = written[(s, k)] = encode_menu(en, kind, loc, cap is not None)
                if cap is not None and prop_cells(ents[k]) > cap:
                    print(f"warning: {loc}: a line is {prop_cells(ents[k]):.1f} units, the live capacity is {cap}")
                elif cap is None and cells(ents[k]) > cells(ws):
                    print(f"warning: {loc}: a line is {cells(ents[k])} cells, the original's longest is {cells(ws)}")
                if kind == "str" and ents[k].count(0x8001) > ws.count(0x8001):
                    print(f"warning: {loc}: {ents[k].count(0x8001) + 1} lines, the original has {ws.count(0x8001) + 1}")
            if any(key[0] == s for key in written):
                new = mapedit.replace_section(new, s, join(ents))
        if not written: continue
        verify_menu(d, new, secs, written)
        out = out_root / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(poke.pack(bytearray(new), True, poke.gzip_header(raw)))
        print(f"{stem}: {len(written)} menu entr(y/ies) -> {rel} (verified)")
        n += len(written)
    return n


def verify_map(old, new, written):
    """Round-trip check of a rebuilt map file: same entries (ids, order) and item counts; every text item exactly
    as written ({(entry id, nth, item): bytes}) or, if not written, byte-identical to the original."""
    a, b = list(text_items_n(old)), list(text_items_n(new))
    assert [x[:3] for x in a] == [x[:3] for x in b], "text items changed position"
    for (eid, nth, k, v, ws), (_, _, _, _, ws2) in zip(a, b):
        blob = written.get((eid, nth, k))
        if blob is None: assert ws2 == ws, f"{eid:x}#{nth}:{k} changed"
        else:
            want = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
            while want and want[-1] == 0: want.pop()
            assert ws2 == want, f"{eid:x}#{nth}:{k} not as written"


def import_(tsv, out_dir, only=None, onmem_out=None):
    skipped = {}
    tr = load_translations(tsv, skipped)
    names = mapfile.glyph_names(GLYPHS)
    if skipped: print(f"{skipped['eboot']} EBOOT translation(s) not imported here: build_eboot.py --strings {tsv}")
    out_dir.mkdir(parents=True, exist_ok=True)
    nfiles = nitems = 0
    used = set()
    for f in sorted(MAP_DIR.glob("M_*.bin.gzx")):
        stem = f.name.split(".")[0]
        if only and stem not in only: continue
        src = original(f)
        raw = src.read_bytes()
        d = mapfile.load(src)
        todo = []
        for eid, nth, k, voice, ws in text_items_n(d):
            loc = f"{stem}:{eid:x}:{k}"  # a location key covers every copy of a repeated entry id
            en = pick(tr, loc, ws)
            if en is not None:
                todo.append((eid, nth, k, ws, en)); used.add(loc if loc in tr else uid(ws))
        if not todo: continue
        written = {}
        for eid, nth, k, ws, en in todo:  # each replacement keeps item indices and entry order: any order works
            blob = written[(eid, nth, k)] = encode_choice(en, ws) if choice_options(markup(ws, names)) else wrap(en, ws)
            if max(mapedit.line_widths(blob)) > mapedit.MAX_W:
                print(f"warning: {stem}:{eid:x}:{k} has a word wider than a line")
            d = mapedit.replace_item(d, eid, k, blob, nth)
        verify_map(mapfile.load(src), d, written)
        (out_dir / f.name).write_bytes(poke.pack(bytearray(d), True, poke.gzip_header(raw)))
        nfiles += 1; nitems += len(todo)
    if not only or "ozicall" in only or "onmem" in only:
        n, m = import_onmem(tr, onmem_out or paths.BUILD / "USRDIR" / "onmem", used,
                            not only or "ozicall" in only, not only or "onmem" in only)
        if n:
            nitems += n; nfiles += 1
            print(f"ozicall: {n} items -> onmem/{OZ} and the copy in onmem/{OZ_NESTED} (verified)")
        if m:
            nitems += m
            print(f"onmem lists: {m} record(s) -> onmem/{OZ_NESTED} (verified)")
        if n or m: nfiles += 1
    n = import_menus(tr, (onmem_out or paths.BUILD / "USRDIR" / "onmem").parent, used, only)
    if n: nitems += n; nfiles += 1
    for key in sorted(tr):
        if LOC_RE.match(key) and key not in used and (not only or key.split(":")[0] in only):
            print(f"warning: location {key} matched no text item")
    nloc = sum(1 for k in tr if LOC_RE.match(k))
    print(f"{len(tr) - nloc} shared + {nloc} location translations; {nitems} items in {nfiles} files -> {out_dir}")


MAX_PAGE_LINES = 3  # dialogue lines per page: 3 fit easily below y=520 (2 proven in RPCS3; the original had 3 columns)
CTRL_RE = re.compile(r"\{name\}|\{num\}|<[pq][0-9a-fA-F]+>|<[0-9a-fA-F]{4}>")


def controls(markup_text):
    """The protected tokens of a markup text, normalised: {name}, page breaks with their argument, raw codes."""
    out = []
    for tok in CTRL_RE.findall(markup_text):
        if tok[:2] in ("<p", "<q"): out.append(f"{tok[:2]}{int(tok[2:-1], 16):x}>")
        elif tok.startswith("<"): out.append(f"<{int(tok[1:-1], 16):04x}>")
        else: out.append(tok)
    return out


def page_lines(blob):
    """Number of lines on each page of an encoded event text."""
    ws = list(struct.unpack(">%dH" % (len(blob) // 2), blob))
    while ws and ws[-1] == 0: ws.pop()
    if ws and ws[-1] == 0x8001: ws[-1] = 0x8000
    pages, n, k = [], 1, 0
    while k < len(ws) and ws[k] != 0x8000:
        if ws[k] == 0x8001: n += 1
        elif ws[k] in (0x8002, 0x800b): pages.append(n); n = 1; k += 1
        k += 1
    return pages + [n]


_ADV = {}


def prop_cells(words):
    """Longest line in cells when the menu draws Latin proportionally (orientation 4, build_eboot MENU_PROPORTIONAL):
    each glyph of build_eboot's menu table (MENU_GLYPHS, MENU_SPACE) advances by its measured width (ink + gap, in
    32 px units), every other glyph by one cell. Conservative: a menu cell is at least as wide as the glyph scale."""
    if not _ADV:
        import build_eboot
        assert build_eboot.MENU_SPACE == MENU_SPACE
        t = build_eboot.metrics4(build_eboot.metrics(paths.USRDIR / "system" / "bn3font.fnt"))
        for g in build_eboot.MENU_GLYPHS:
            _ADV[g] = t[g if g < 128 else g - build_eboot.HI_FIRST + 128][1]
        _ADV[MENU_SPACE] = t[142][1]
    lines, n = [], 0.0
    for w in words:
        if w == 0x8001: lines.append(n); n = 0.0
        elif w < 0x8000: n += _ADV.get(w, 1.0)
    return max(lines + [n])


def menu_width(bad, words, mc, box, proportional=False):
    """Width warnings of a menu line: over the entry's own original length (`width-entry`: usually still fits, the
    box is as wide as its longest original entry) or over the longest original line of the whole list
    (`width-list`: likely runs past the box). Fixed cells count one per glyph; a proportional menu counts
    prop_cells (rounded up)."""
    if proportional:  # box = the list's live-proven capacity (PROPORTIONAL_MENUS); the original's cell count is moot
        n = prop_cells(words)
        if n > box: bad("warning", "width-list", f"a line is {n:.1f} units, the live-proven capacity is {box}")
        return
    n = cells(words)
    if n > box: bad("warning", "width-list", f"a line is {n} cells, the longest original in the list is {box} (max_cells={mc})")
    elif n > mc: bad("warning", "width-entry", f"a line is {n} cells, max_cells={mc} (list's longest original: {box})")


def check_eboot(tsv, bad, stage1=None, stage2=None):
    """EBOOT keys of a translation file (eboot_strings.load_translations): each record importable, one line, its
    width; UTF-8 strings not adding lines; then all of them applied together to an in-memory copy of
    work/EBOOT.elf by eboot_strings.apply (in-place fit or relocation + repointing, only those bytes changed),
    exactly as build_eboot.py --strings does. Returns the number of EBOOT translations."""
    import eboot_strings, ppc
    etr = eboot_strings.load_translations(tsv)
    if not etr: return 0
    e = ppc.Elf(str(paths.WORK / "EBOOT.elf"))
    ja = {va: t for va, n, p, s, t in eboot_strings.strings(e)}
    tables = eboot_strings.glyph_tables(e)
    gstrs = eboot_strings.glyph_strings(e)
    glists = eboot_strings.glyph_string_lists(e)
    failed = set()  # keys with an error already: not reported again by the apply step
    for k, en in etr.items():
        key = k if isinstance(k, str) else f"{k:#x}"
        def b(level, cls, msg, k=k, key=key):
            if level == "error": failed.add(k)
            bad(level, cls, key, key, msg)
        if isinstance(k, str) and k in gstrs:
            if k == "yesno":
                try: encode_choice(en, gstrs[k][3])
                except ValueError as ex: b("error", "choice", str(ex))
            else:
                try:
                    words = encode_menu(en, "str", key, k in PROPORTIONAL_MENUS)
                    if words.count(0x8001) != gstrs[k][3].count(0x8001):
                        b("error", "lines", f"{words.count(0x8001) + 1} parts, expected {gstrs[k][3].count(0x8001) + 1}")
                    elif k in PROPORTIONAL_MENUS:
                        menu_width(b, words, cells(gstrs[k][3]), PROPORTIONAL_MENUS[k], True)
                except (AssertionError, ValueError) as ex: b("error", "importable", f"not importable: {ex}")
        elif isinstance(k, str) and k.split(":")[0] in glists:
            tbl, i = k.split(":")[0], int(k.split(":")[1])
            strs = glists[tbl][3]
            if i >= len(strs): b("error", "key", f"the list has {len(strs)} strings"); continue
            try:
                words = encode_menu(en, "str", key, tbl in PROPORTIONAL_MENUS)
                if words.count(0x8001) != strs[i].count(0x8001):
                    b("error", "lines", f"{words.count(0x8001) + 1} parts, expected {strs[i].count(0x8001) + 1}")
                elif tbl in PROPORTIONAL_MENUS:
                    menu_width(b, words, cells(strs[i]), PROPORTIONAL_MENUS[tbl], True)
            except (AssertionError, ValueError) as ex: b("error", "importable", f"not importable: {ex}")
        elif isinstance(k, str):
            recs = tables[k.split(":")[0]][3]
            i = int(k.split(":")[1])
            if i >= len(recs): b("error", "key", f"the table has {len(recs)} records"); continue
            try:
                words = encode_menu(en, "rec", key, k.split(":")[0] in PROPORTIONAL_MENUS)
            except (AssertionError, ValueError) as ex:
                b("error", "importable", f"not importable: {ex}"); continue
            tbl = k.split(":")[0]  # a proportional glyph table is measured against its PROPORTIONAL_MENUS capacity
            menu_width(b, words, len(recs[i]), PROPORTIONAL_MENUS.get(tbl, max(len(r) for r in recs)), tbl in PROPORTIONAL_MENUS)
            if stage2 is not None:
                cap = stage2_budget(k, len(recs[i]), max(len(r) for r in recs))
                if cells(words) > cap: b("error", "width-stage2", f"a line is {cells(words)} cells, the stage-2 budget is {cap}")
        elif k not in ja: b("error", "key", "not the start of a listed Japanese string")
        else:
            fmt = lambda s: re.findall(r"%[-+ 0#]*\d*(?:\.\d+)?[a-zA-Z]", s)  # printf fields: same ones, same order
            if fmt(en) != fmt(ja[k]): b("error", "tokens", f"format fields {fmt(en)} != Japanese {fmt(ja[k])}")
            if en.count("\n") > ja[k].count("\n"): b("warning", "lines", f"{en.count(chr(10)) + 1} lines, the Japanese has {ja[k].count(chr(10)) + 1}")
        if stage1 is not None and key not in stage1: b("error", "not-stage1", "not in the stage-1 bulk set")
        if stage2 is not None and key not in stage2: b("error", "not-stage2", "not in the stage-2 set")
    def try_apply(sub):
        try: return eboot_strings.apply(bytearray(e.data), paths.WORK / "EBOOT.elf", sub), None
        except (AssertionError, ValueError) as ex: return None, str(ex)  # ValueError: no glyph
    res, err = try_apply(etr)
    if err:  # locate: each other translation alone; if each fits alone, together they do not (e.g. no room left)
        alone = [(k, e1) for k, e1 in ((k, try_apply({k: en})[1]) for k, en in etr.items() if k not in failed) if e1]
        for k, e1 in alone: bad("error", "eboot-apply", k if isinstance(k, str) else f"{k:#x}", "", e1)
        if not alone and not failed: bad("error", "eboot-apply", "(all)", "", err)
    else: print(f"EBOOT: {len(etr)} translation(s) apply cleanly: {res[0]} in place, {res[1]} relocated")
    return len(etr)


def check(tsv, stage1_only=False, stage2_only=False):
    """Validate a translation file without building anything: script keys (map/dinner-call/menu/onmem text) and
    EBOOT keys (0x... strings, settings:n records) of the same file, each against its own rules.
    Errors (class): key matching nothing (`key`), not importable (`importable`), protected tokens ({name}, {num},
    page breaks with arguments, raw control codes) not exactly as in the Japanese (`tokens`), a word wider than a
    line (`line-width`), more than MAX_PAGE_LINES lines on a dialogue page (`page-lines`), EBOOT strings that
    cannot be written or relocated (`eboot-apply`). Warnings: menu widths (`width-entry`, `width-list`, see
    menu_width), more lines than the original (`lines`). stage1_only: also an error (`not-stage1`) for every key
    outside the first-stage bulk set (stage1_keys; a location key: its own location class and glossary names).
    stage2_only: the same for the stage-2 set (`not-stage2`, stage2_keys), and a fixed-cell line wider than its
    stage-2 budget (stage2_budget) is an error (`width-stage2`), not a warning.
    Report -> <tsv>.report.tsv; returns the error count."""
    names = mapfile.glyph_names(GLYPHS)
    issues = []
    assert not (stage1_only and stage2_only), "--stage1 and --stage2 are exclusive"
    s1, todo = (stage1_keys(), todo_names()) if stage1_only else (None, None)
    s2 = stage2_keys() if stage2_only else None
    if stage2_only: todo, boxes = todo_names(), menu_boxes()
    def bad(level, cls, key, loc, msg): issues.append((level, cls, key, loc, msg))
    try:
        tr = load_translations(tsv)
    except AssertionError as e:
        print(f"ERROR {e}"); return 1
    by_uid, by_loc, box = {}, {}, {}
    for stem, entry, k, loc, ws, kind, note, fname in all_items():
        item = (loc, ws, kind, note, (stem, entry))
        by_uid.setdefault(uid(ws), []).append(item); by_loc[loc] = item
        if kind != "event": box[(stem, entry)] = max(box.get((stem, entry), 0), int(note.split("=")[1]))
    for key, en in tr.items():
        targets = [by_loc[key]] if key in by_loc else by_uid.get(key, [])
        if not targets:
            bad("error", "key", key, "", "key matches no text item"); continue
        if s1 is not None:
            loc0, ws0 = targets[0][0], targets[0][1]
            ok, why = bulk_class(markup(ws0, names), [loc0], todo) if key == loc0 else (key in s1, "")
            if not ok: bad("error", "not-stage1", key, loc0 if key == loc0 else "", f"not in the stage-1 bulk set {why}".strip())
        if s2 is not None:
            loc0, ws0 = targets[0][0], targets[0][1]
            ok, why = stage2_class(markup(ws0, names), [loc0], todo) if key == loc0 else (key in s2, "")
            if not ok: bad("error", "not-stage2", key, loc0 if key == loc0 else "", f"not in the stage-2 set {why}".strip())
        for loc, ws, kind, note, lst in targets:
            if key != loc and loc in tr: continue  # this location has its own override
            ja = markup(ws, names)
            b = lambda level, cls, msg: bad(level, cls, key, loc, msg)
            try:
                if kind == "event":
                    if controls(en) != controls(ja):
                        b("error", "tokens", f"protected tokens {controls(en)} != Japanese {controls(ja)}"); continue
                    if choice_options(ja):
                        try: encode_choice(en, ws)
                        except ValueError as e: b("error", "choice", str(e))
                    else:
                        blob = wrap(en, ws)
                        if max(mapedit.line_widths(blob)) > mapedit.MAX_W: b("error", "line-width", "a word is wider than a line")
                        pl = page_lines(blob)
                        if max(pl) > MAX_PAGE_LINES: b("error", "page-lines", f"lines per page {pl} (max {MAX_PAGE_LINES})")
                else:
                    cap = prop_menu_cap(loc)
                    words = encode_menu(en, kind, loc, cap is not None)
                    menu_width(b, words, int(note.split("=")[1]), cap if cap is not None else box[lst], cap is not None)
                    if s2 is not None and cap is None:
                        s2cap = stage2_budget(loc, int(note.split("=")[1]), boxes[stage2_menu(loc)])
                        if s2cap is not None and cells(words) > s2cap:
                            b("error", "width-stage2", f"a line is {cells(words)} cells, the stage-2 budget is {s2cap}")
                    if kind == "str" and words.count(0x8001) > ws.count(0x8001):
                        b("warning", "lines", f"{words.count(0x8001) + 1} lines, the original has {ws.count(0x8001) + 1}")
            except (AssertionError, ValueError) as e:
                b("error", "importable", f"not importable: {e}")
    try:
        ne_tr = check_eboot(tsv, bad, s1, s2)
    except (AssertionError, ValueError, OSError) as e:
        bad("error", "eboot-apply", "(file)", "", str(e)); ne_tr = 0
    rep = Path(str(tsv) + ".report.tsv")
    rep.write_text("level\tclass\tkey\tlocation\tproblem\n" + "".join("\t".join(i) + "\n" for i in issues), encoding="utf-8")
    ne = sum(1 for i in issues if i[0] == "error"); nw = len(issues) - ne
    for i in issues[:20]: print("\t".join(i))
    by = {}
    for i in issues: by[f"{i[0]}:{i[1]}"] = by.get(f"{i[0]}:{i[1]}", 0) + 1
    print(f"{len(tr)} script + {ne_tr} EBOOT translation(s): {ne} error(s), {nw} warning(s) "
          f"{dict(sorted(by.items()))} -> {rep}")
    return ne


LIST_CONTEXT = {"Button": "button legend (next to a pad symbol)", "SystemDataMsg": "system-data status message",
                "NickNameA": "insect nickname, first part (joined with a second part)",
                "NickNameB": "insect nickname, second part (joined after a first part)",
                "MusiName": "insect species name", "MusiData": "insect-card label or fragment"}
BATCH_COLS = ["#key", "en", "kind", "ja", "max_cells", "pages", "tokens", "locations", "first", "context"]


def batch_rows(locs=None):
    """One row per distinct text (uid), in export order, with its constraints and context (docs/translation).
    locs (dict, optional) is filled with uid -> [every location key of that text]."""
    names = mapfile.glyph_names(GLYPHS)
    items = list(all_items())
    seq = {}  # (file, entry) -> [index into items] in order, for neighbouring lines
    for i, it in enumerate(items): seq.setdefault((it[0], it[1]), []).append(i)
    rows, seen, count = [], {}, {}
    for it in items: count[uid(it[4])] = count.get(uid(it[4]), 0) + 1
    if locs is not None:
        for it in items: locs.setdefault(uid(it[4]), []).append(it[3])
    for i, (stem, entry, k, loc, ws, kind, note, fname) in enumerate(items):
        u = uid(ws)
        if u in seen: continue
        seen[u] = True
        ja = markup(ws, names)
        s = seq[(stem, entry)]; j = s.index(i)
        near = lambda x: markup(items[x][4], names)[:60] if x is not None else ""
        if kind == "event":
            ctx = f"voice {note}; " if note else ""
            ctx += f"prev: {near(s[j - 1] if j else None)} | next: {near(s[j + 1] if j + 1 < len(s) else None)}"
            mc, pages = "", str(len(re.findall(r"<[pq][0-9a-f]+>", ja)) + 1)
        else:
            ctx = LIST_CONTEXT.get(entry, f"{stem} menu, section {entry}") if stem == "onmem" else f"{stem} menu, section {entry}"
            mc, pages = note.split("=")[1], ""
        rows.append([u, "", kind, ja, mc, pages, " ".join(controls(ja)), str(count[u]), loc, ctx])
    return rows


def eboot_batch_rows():
    """Rows for the EBOOT strings (key = address) and glyph tables (key = table:index), for build_eboot --strings."""
    import eboot_strings, ppc
    e = ppc.Elf(str(paths.WORK / "EBOOT.elf"))
    names = mapfile.glyph_names(GLYPHS)
    rows = [[f"{va:#x}", "", "eboot_utf8", t_.replace("\n", "\\n"), "", "", "", "1", f"{va:#x}",
             f"UTF-8 system/insect string, {n} bytes in place (longer is relocated)"] for va, n, p_, s, t_ in eboot_strings.strings(e)]
    for name, (va, slot, ptr, recs) in eboot_strings.glyph_tables(e).items():
        for k, r in enumerate(recs):
            rows.append([f"{name}:{k}", "", "eboot_rec", "".join(names.get(w, "?") for w in r), str(len(r)), "", "", "1",
                         f"{name}:{k}", f"{name} menu (EBOOT table)"])
    for name, (va, slot, ptr, ws) in eboot_strings.glyph_strings(e).items():
        rows.append([name, "", "eboot_choice", markup(ws, names), "", "", "", "1", name,
                     f"{name} event choice (EBOOT glyph string at {va:#x})"])
    for name, (va, slot, ptr, strs) in eboot_strings.glyph_string_lists(e).items():
        for k, s in enumerate(strs):
            rows.append([f"{name}:{k}", "", "eboot_str", markup(s + [0x8000], names), str(cells(s)), "", "", "1",
                         f"{name}:{k}", f"{name} prompt (EBOOT string list at {va:#x})"])
    return rows


# ---- First-stage bulk partition (docs/translation/BATCH_CONTRACT.md "Stage 1") ----
GLOSSARY = paths.ROOT / "docs" / "translation" / "glossary.tsv"
# Menu lists whose screen is live-proven AND whose draw call is opted into proportional Latin (build_eboot
# MENU_PROPORTIONAL, renderer.md): only these menu lists are stage-1. Filled from the RPCS3 probe results.
# item:5 = belongings item descriptions (site 0x1ed024, orientation 4): 13.0 without a count badge, 11.3 with one.
# item:6 = Jet Cider bottle caps, item:7 = glass ornaments (both share 0x1ed024 + count badge: 11.3 prop_cells).
# onmem:MusiName, NickNameA/B, MusiData:4 = insect UI records switched to orientation 4 via LINE_PROPORTIONAL.
# NickNameA:0..61 = player-selectable prefixes (<= 6.0); NickNameA:62..130 = NPC bug prefixes paired only with 1..11 (<= 8.0).
PROPORTIONAL_MENUS = {
    "item:3": 4.0, "item:4": 14.0, "item:5": 13, "item:6": 11.3, "item:7": 11.3,
    "nameentry:1": 14.0, "nameentry:2": 10.0, "nameentry:6": 6.0, "onmem:Button": 6.0,
    "settings": 8.5, "clothes": 6.0, "fish:2": 8.0, "fish:3": 24.5, "fish:4": 9.0, "fish:5": 25.0,
    "subsys:JumboMsg": 17.5, "subsys:InsectList": 17.5, "diary_d:2": 18.0, "diary_n:2": 18.0,
    "cage_catch": 18.0, "cage_msg": 18.0,
    "onmem:MusiName": 13.0, "onmem:NickNameA": 6.0, "onmem:NickNameB": 5.8, "onmem:MusiData:4": 4.0,
    **{f"onmem:NickNameA:{i}": 8.0 for i in range(62, 131)},
}


def prop_menu_cap(loc):
    """Proportional capacity (prop_cells) for a menu location, or None when fixed-cell."""
    p = loc.split(":")
    return PROPORTIONAL_MENUS.get(loc, PROPORTIONAL_MENUS.get("settings" if p[0] == "settings" else f"{p[0]}:{p[1]}"))
EBOOT_SYSTEM_FIRST = 0x1001d4a0  # EBOOT UTF-8 strings from here on: system-dialog / save-data messages (the class of
                                 # the live-proven autosave notice); before it: insect nickname parts and insect names


def todo_names():
    """Glossary names whose reading is not established (status todo)."""
    rows = [l.split("\t") for l in GLOSSARY.read_text(encoding="utf-8").splitlines()[1:] if l.strip()]
    return [r[0] for r in rows if len(r) > 4 and r[4] == "todo"]


def event_shape(ja):
    """speech (X「…」 / 「…」), narration (『…』), title (<8008>…<8009> alone) or other (choice lists, haiku phrases)."""
    s = re.sub(r"^(<8008>[^<]*<8009>|\{name\}|[^「『|<]{1,8})「", "S「", ja)
    if s.startswith(("S「", "「")): return "speech"
    if s.startswith("『"): return "narration"
    if s.startswith("<8008>") and "|" not in ja: return "title"
    return "other"


def loc_class(loc, ja):
    """(eligible, class or reason) for one location of a text, before any name check."""
    parts = loc.split(":")
    if loc.startswith("M_") or parts[0] == "ozicall":
        sh = event_shape(ja)
        if sh in ("speech", "narration"): return True, f"event {sh}"
        if sh == "title": return False, "highlighted title list: its screen is not live-checked"
        return False, "choice list / haiku phrase: option lines must not wrap; layout not proven"
    if parts[0] == "haiku":
        return False, "highlighted title list: its screen is not live-checked"
    if parts[0] == "nameentry" and parts[1] == "2" and parts[2] in ("2", "3"):
        return False, "name-entry grid tab: the character grid needs an English redesign first"
    if parts[0] in ("fish", "clothes", "subsys", "evsys", "diary_d", "diary_n", "cage_catch", "cage_msg"):
        return False, f"submenu {parts[0]}: live-checked August 16 submenu"
    if parts[0] in ("nameentry", "item", "settings") or loc.startswith("onmem:Button"):
        menu = "settings" if parts[0] == "settings" else ":".join(parts[:2])
        if parts[0] == "item" and parts[1] in ("6", "7"):
            return False, "item bottle caps / glass ornaments: their screens are not live-checked"
        if menu in ("settings", "item:3", "item:4", "nameentry:1", "nameentry:2", "nameentry:6", "onmem:Button"):
            return False, f"menu {menu}: stage-2 menu"
        if menu not in PROPORTIONAL_MENUS:
            return False, f"menu {menu}: fixed full-width cells (no proportional opt-in proven for this screen)"
        return True, f"menu {menu} (live, proportional)"
    if parts[0] == "onmem":
        return False, f"onmemdata {parts[1]}: live use not checked" + (" (insect naming policy)" if parts[1] == "MusiName" else "")
    if loc.startswith("0x"):
        if int(loc, 16) >= EBOOT_SYSTEM_FIRST: return True, "EBOOT system message"
        return False, "EBOOT insect nickname/name part: its screen is not live-checked"
    return False, "unknown location class"


def bulk_class(ja, locations, todo):
    """(eligible, class or reason) for one text: every location eligible, and no unresolved glossary name (as the
    speaker, or anywhere when the name has 2+ characters)."""
    for n in todo:
        if ja.startswith(n + "「") or (len(n) > 1 and n in ja): return False, f"glossary todo name {n}: reading not established"
    verdicts = [loc_class(l, ja) for l in locations]
    bad = [v for v in verdicts if not v[0]]
    if bad: return False, bad[0][1]
    return True, verdicts[0][1]


def stage1_keys():
    """{key: class} of every stage-1 text (uid keys and EBOOT keys)."""
    locs, todo = {}, todo_names()
    out = {}
    for r in batch_rows(locs) + eboot_batch_rows():
        ok, why = bulk_class(r[3], locs.get(r[0], [r[8]]), todo)
        if ok: out[r[0]] = why
    return out


# Stage 2 (docs/translation/STAGE2.md): excluded menu text whose screen, live copy and Latin rendering are proven
# in RPCS3, drawn in fixed full-width cells (one cell per glyph, Latin included). Width rule per list (or record):
# "own" = at most the record's own original width, "list" = at most the list's longest original, N = a width shown
# live for that record. Evidence: findings/other_text.md (item menu, settings table, Button, title-flow markers).
STAGE2_MENUS = {
    "item:3": "own",        # belongings title tab: "Items" (5 cells) ran past its 3-cell tab
    "item:4": "list",       # item names, one column: the 14-cell original shows; "Radio card" (10 > its own 8) showed
    "settings": "list",     # settings list: ＮＥＷ虫マーク (7) shows; "Screen size" (11) showed
    "onmem:Button": "own",  # button legends: only the 3-cell marker ⓞBT1 is proven
    "nameentry:1": "own", "nameentry:2": "own", "nameentry:6": "own",  # title flow: markers shown, one box per screen
}
STAGE2_RECORD = {"settings:0": "own",              # settings title tab: "Settings" (8) overran its 2-cell tab
                 "settings:8": 6, "settings:9": 4,  # legend: "Change" / "Back" shown live
                 # title-flow markers shown live on their screens (work/script/marker_nameentry.tsv, other_text.md):
                 "nameentry:2:0": 10, "nameentry:2:1": 9,  # "MK2 Class?", "MK3 Name?"
                 "nameentry:1:6": 9,  # "MK5 OK?"; 1:5 stays "own": "Class and name" (14) ran past the board (stage 2 live)
                 "nameentry:6:0": 3,                        # "MK7"
                 "onmem:Button:1": 4, "nameentry:2:4": 4, "nameentry:6:2": 4,  # "Back": live-proven
                 "onmem:Button:4": 4,  # "Swap": fixed-cell legend; "Change" ran into the Back icon on Fishing Rigs (26 Nov)
                 "onmem:Button:5": 6, "nameentry:6:1": 6,                      # "Cancel": live-proven legend room
                 "onmem:Button:6": 6}                       # "Camera": live-proven on Bag / Specimen / Fish 3D views
STAGE2_EXCLUDE = {"nameentry:1:3": "default player name ボク: name data; needs the English name grid first"}


def stage2_menu(loc):
    p = loc.split(":")
    return "settings" if p[0] == "settings" else ":".join(p[:2])


def stage2_budget(loc, own, box):
    """Most fixed cells a stage-2 line may use at this location (own = its original width, box = its list's longest)."""
    r = STAGE2_RECORD.get(loc, STAGE2_MENUS.get(stage2_menu(loc)))
    if r is None: return None  # not a stage-2 list (its key is rejected as not-stage2)
    return own if r == "own" else box if r == "list" else max(own, r)


def stage2_loc(loc, ja):
    """(eligible under stage 1 or stage 2, class or reason) for one location."""
    ok, why = loc_class(loc, ja)
    if ok: return True, why
    if loc in STAGE2_EXCLUDE: return False, STAGE2_EXCLUDE[loc]
    menu = stage2_menu(loc)
    if menu in STAGE2_MENUS and why.startswith("menu "):
        rule = STAGE2_RECORD.get(loc, STAGE2_MENUS[menu])
        return True, f"menu {menu} (live, fixed cells, width: {rule if isinstance(rule, str) else 'shown ' + str(rule)})"
    return False, why


def stage2_class(ja, locations, todo):
    """(eligible, class or reason) for one text in stage 2: not a stage-1 text, no unresolved glossary name, every
    location eligible under stage 1 or stage 2; the class is that of its first stage-2 location."""
    if bulk_class(ja, locations, todo)[0]: return False, "stage 1"
    for n in todo:
        if ja.startswith(n + "「") or (len(n) > 1 and n in ja): return False, f"glossary todo name {n}: reading not established"
    verdicts = [(l, stage2_loc(l, ja)) for l in locations]
    bad = [v for l, v in verdicts if not v[0]]
    if bad: return False, bad[0][1]
    return True, next(v[1] for l, v in verdicts if not loc_class(l, ja)[0])


def menu_boxes():
    """{list: longest original line in fixed cells} for every menu list (script menus and EBOOT glyph tables)."""
    import eboot_strings, ppc
    box = {}
    for stem, entry, k, loc, ws, kind, note, fname in all_items():
        if kind != "event": box[f"{stem}:{entry}"] = max(box.get(f"{stem}:{entry}", 0), int(note.split("=")[1]))
    for name, (va, slot, ptr, recs) in eboot_strings.glyph_tables(ppc.Elf(str(paths.WORK / "EBOOT.elf"))).items():
        box[name] = max(len(r) for r in recs)
    return box


_CELLS = {}


def cells_of(loc):
    """Original width in fixed cells of the menu record at loc (EBOOT table records: their record length)."""
    if not _CELLS:
        import eboot_strings, ppc
        for stem, entry, k, l, ws, kind, note, fname in all_items():
            if kind != "event": _CELLS[l] = int(note.split("=")[1])
        for name, (va, slot, ptr, recs) in eboot_strings.glyph_tables(ppc.Elf(str(paths.WORK / "EBOOT.elf"))).items():
            for i, r in enumerate(recs): _CELLS[f"{name}:{i}"] = len(r)
    return _CELLS[loc]


def stage2_keys():
    """{key: class} of every stage-2 text (uid keys and EBOOT keys)."""
    locs, todo = {}, todo_names()
    out = {}
    for r in batch_rows(locs) + eboot_batch_rows():
        ok, why = stage2_class(r[3], locs.get(r[0], [r[8]]), todo)
        if ok: out[r[0]] = why
    return out


def stage2_partition(out_dir, srows, erows, locs, todo, size):
    """stage2_NNNN.tsv (the stage-2 rows, BATCH_COLS; context ends with the width budget), stage2_excluded.tsv (every
    text in neither stage, with its reason) and stage2_summary.tsv. Deterministic: same input -> same files."""
    box, stage2, excluded, summary = menu_boxes(), [], [], {}
    for r in srows + erows:
        where = locs.get(r[0], [r[8]])
        if bulk_class(r[3], where, todo)[0]: continue  # a stage-1 text
        ok, why = stage2_class(r[3], where, todo)
        summary[(ok, why)] = summary.get((ok, why), 0) + 1
        if not ok: excluded.append([r[0], r[2], r[8], str(len(where)), why, r[3]]); continue
        budget = min(stage2_budget(l, cells_of(l), box[stage2_menu(l)]) for l in where if not loc_class(l, r[3])[0])
        stage2.append(r[:9] + [f"{r[9]}; stage-2 width: at most {budget} cells"])
    for b in range(0, len(stage2), size):
        body = "\n".join("\t".join(r) for r in stage2[b:b + size])
        (out_dir / f"stage2_{b // size + 1:04d}.tsv").write_text("\t".join(BATCH_COLS) + "\n" + body + "\n", encoding="utf-8")
    (out_dir / "stage2_excluded.tsv").write_text("#key\tkind\tfirst\tlocations\treason\tja\n" + "".join(
        "\t".join(r) + "\n" for r in excluded), encoding="utf-8")
    (out_dir / "stage2_summary.tsv").write_text("stage2\trows\tclass or reason\n" + "".join(
        f"{'yes' if ok else 'no'}\t{n}\t{why}\n" for (ok, why), n in sorted(summary.items(), key=lambda x: (not x[0][0], -x[1], x[0][1]))),
        encoding="utf-8")
    print(f"stage 2: {len(stage2)} rows eligible in {(len(stage2) + size - 1) // size} file(s), {len(excluded)} still excluded "
          f"(stage2_summary.tsv, stage2_excluded.tsv)")


def batches(out_dir, size):
    """Write deterministic batch files (script_NNNN.tsv, eboot_NNNN.tsv) of at most `size` rows each, plus the
    first-stage bulk partition: stage1_NNNN.tsv (eligible rows only, same columns), stage1_excluded.tsv (key, kind,
    first location, locations, reason, Japanese) and stage1_summary.tsv (counts per class / reason)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in [p for g in ("script_*.tsv", "eboot_*.tsv", "stage1_*.tsv", "stage2_*.tsv") for p in out_dir.glob(g)]: old.unlink()
    total, locs, todo = {}, {}, todo_names()
    srows, erows = batch_rows(locs), eboot_batch_rows()
    stage1, excluded, summary = [], [], {}
    for r in srows + erows:
        ok, why = bulk_class(r[3], locs.get(r[0], [r[8]]), todo)
        summary[(ok, why)] = summary.get((ok, why), 0) + 1
        if ok: stage1.append(r)
        else: excluded.append([r[0], r[2], r[8], str(len(locs.get(r[0], [r[8]]))), why, r[3]])
    for prefix, rows in (("script", srows), ("eboot", erows), ("stage1", stage1)):
        for b in range(0, len(rows), size):
            body = "\n".join("\t".join(r) for r in rows[b:b + size])
            (out_dir / f"{prefix}_{b // size + 1:04d}.tsv").write_text("\t".join(BATCH_COLS) + "\n" + body + "\n", encoding="utf-8")
        total[prefix] = (len(rows), (len(rows) + size - 1) // size)
    (out_dir / "stage1_excluded.tsv").write_text("#key\tkind\tfirst\tlocations\treason\tja\n" + "".join(
        "\t".join(r) + "\n" for r in excluded), encoding="utf-8")
    (out_dir / "stage1_summary.tsv").write_text("stage1\trows\tclass or reason\n" + "".join(
        f"{'yes' if ok else 'no'}\t{n}\t{why}\n" for (ok, why), n in sorted(summary.items(), key=lambda x: (not x[0][0], -x[1]))),
        encoding="utf-8")
    stage2_partition(out_dir, srows, erows, locs, todo, size)
    for prefix, (n, nb) in total.items(): print(f"{prefix}: {n} rows in {nb} batch file(s)")
    print(f"stage 1: {len(stage1)} of {len(srows) + len(erows)} rows eligible, {len(excluded)} excluded "
          f"(stage1_summary.tsv, stage1_excluded.tsv)")
    print(f"-> {out_dir}  (fill the en column; then script.py check <file>, script.py import <file>, "
          f"build_eboot.py --strings <file>: each takes its own keys from any filled file)")


def selftest():
    """In-memory round trips on the real onmemdata.bin (nothing written): no-op rebuilds are byte-identical; a marker
    in every ONMEM_LISTS record passes verify_onmem with every other entry untouched; broken rebuilds are caught."""
    oz, om = original(ONMEM / OZ).read_bytes(), original(ONMEM / OZ_NESTED).read_bytes()
    ents = dict(archive.parse(om))
    for name in ONMEM_LISTS:  # no-op: parse + join reproduces each list, and rebuilding with them reproduces the file
        assert mapfile.join_records(mapfile.records(ents[name + ".bms"])) == ents[name + ".bms"], name
    assert archive.rebuild(om, {n + ".bms": ents[n + ".bms"] for n in ONMEM_LISTS}) == om
    assert import_onmem({}, Path("unused"), set()) == (0, 0)
    lists, repl = {}, {}
    for name in ONMEM_LISTS:  # modified: a marker in every record
        recs = mapfile.records(ents[name + ".bms"])
        for k in range(len(recs)):
            recs[k] = lists.setdefault(name, {})[k] = poke.encode(f"{name[:2]}{k}")
        repl[name + ".bms"] = mapfile.join_records(recs)
    new_om = archive.rebuild(om, repl)
    verify_onmem(oz, om, None, new_om, {}, lists)
    nn = dict(archive.parse(new_om))
    untouched = [n for n in ents if n not in repl]
    assert all(nn[n] == ents[n] for n in untouched), "an untouched entry changed"
    for name in ONMEM_LISTS:
        assert mapfile.records(nn[name + ".bms"]) == [lists[name][k] for k in range(len(lists[name]))], name
    bad = {"Button.bms dropped record": {**repl, "Button.bms": mapfile.join_records(mapfile.records(repl["Button.bms"])[1:])},
           "untouched entry changed": {**repl, "noise.dds": ents["noise.dds"][:-1] + b"\x01"},
           "record differs from what was written": {**repl, "MusiData.bms": mapfile.join_records([poke.encode("X")] * 7)}}
    for label, r in bad.items():
        try: verify_onmem(oz, om, None, archive.rebuild(om, r), {}, lists); raise SystemExit(f"selftest: not caught: {label}")
        except AssertionError: pass
    n = sum(len(v) for v in lists.values())
    # repeated entry ids (separate copies): every copy is replaced; verify_map catches a copy left behind
    d = mapfile.load(original(MAP_DIR / "M_D03202.bin.gzx"))
    items = [x for x in text_items_n(d) if x[0] == 0x24b3a and x[2] == 18]
    assert [x[1] for x in items] == [0, 1], "expected two copies of 24b3a:18"
    blob = wrap("{name}: I see.", items[0][4])
    new, written = d, {}
    for eid, nth, k, v, ws in items:
        new = mapedit.replace_item(new, eid, k, blob, nth); written[(eid, nth, k)] = blob
    verify_map(d, new, written)
    try:
        verify_map(d, mapedit.replace_item(d, 0x24b3a, 18, blob, 0), written); raise SystemExit("selftest: missed copy not caught")
    except AssertionError: pass
    print(f"selftest: {len(ONMEM_LISTS)} onmemdata lists ({n} records): no-op byte-identical, modified rebuild "
          f"verified ({len(untouched)} untouched entries identical), {len(bad)} broken rebuilds caught; "
          f"repeated map entry ids: both copies replaced, a missed copy caught")
    hd = ents[HAIKU]
    assert archive.rebuild(hd, {}) == hd
    hd_e = dict(archive.parse(hd))
    assert mapfile.join_strings(mapfile.strings(hd_e["fixed_title.bms"])) == hd_e["fixed_title.bms"]
    assert archive.rebuild(hd_e["title_msg.bin"], {}) == hd_e["title_msg.bin"]
    selftest_choices()
    selftest_800b()
    selftest_stage2()


def selftest_choices():
    """Ordinary choices keep exactly 2/3 non-empty options, never auto-wrap, and enforce their own width budget."""
    two = [1, 2, 0x8001, 3, 0x8000]
    three = [1, 0x8001, 2, 0x8001, 3, 0x8000]
    assert choice_count_words(two) == 2 and choice_count_words(three) == 3
    assert len(mapedit.line_widths(encode_choice("Yes|No", two))) == 2
    assert len(mapedit.line_widths(encode_choice("Red|Green|Blue", three))) == 3
    for text, words in (("Yes", two), ("Yes||No", two), ("One|Two|Three", two),
                        ("ThisChoiceIsFarTooWideForThePanel" * 4 + "|No", two)):
        try: encode_choice(text, words); raise AssertionError(f"accepted broken choice {text!r}")
        except ValueError: pass
    assert choice_options("A|B") == ["A", "B"] and choice_options("A|B|C") == ["A", "B", "C"]
    assert choice_options("A") is None and choice_options("{name}|") is None
    print("selftest: ordinary choices preserve 2/3 options, bypass wrapping, enforce width; malformed/haiku forms rejected")


def selftest_stage2():
    """Stage 2: the partition is deterministic and disjoint from stage 1; budgets follow the live evidence; the
    --stage2 check rejects a stage-1 key, an excluded key and an over-budget line, and accepts a fitting one."""
    import tempfile
    s1, s2a, s2b = stage1_keys(), stage2_keys(), stage2_keys()
    assert s2a == s2b and s2a and not set(s1) & set(s2a), "stage 2: not deterministic or overlaps stage 1"
    assert all(why.startswith("menu ") for why in s2a.values())
    names = mapfile.glyph_names(GLYPHS)
    by_loc = {loc: uid(ws) for _, _, _, loc, ws, _, _, _ in all_items()}
    assert by_loc["nameentry:1:3"] not in s2a and by_loc["nameentry:2:2"] not in s2a  # default name, grid tab
    assert not any(k.startswith("0x") for k in s2a)  # no EBOOT UTF-8 string (insect parts) in stage 2
    box = menu_boxes()
    assert [stage2_budget(l, cells_of(l), box[stage2_menu(l)]) for l in
            ("settings:0", "settings:3", "settings:8", "settings:9", "item:3:0", "item:4:0", "onmem:Button:2",
             "nameentry:1:0", "nameentry:1:5", "nameentry:2:1")] == [2, 7, 6, 4, 3, 14, 5, 13, 6, 9]
    first1 = next(iter(s1))
    rows = {"settings:9": "Back", "settings:0": "Settings", by_loc["item:3:0"]: "Bag", first1: "x",
            by_loc["onmem:MusiName:1"]: "x"}
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "s2.tsv"
        f.write_text("#key\ten\n" + "".join(f"{k}\t{v}\n" for k, v in rows.items()), encoding="utf-8")
        check(f, stage2_only=True)
        rep = [l.split("\t") for l in Path(str(f) + ".report.tsv").read_text(encoding="utf-8").splitlines()[1:]]
    errs = {(r[1], r[2]) for r in rep if r[0] == "error"}
    assert ("width-stage2", "settings:0") in errs and ("not-stage2", first1) in errs
    assert ("not-stage2", by_loc["onmem:MusiName:1"]) in errs
    assert not any(k in ("settings:9", by_loc["item:3:0"]) for _, k in errs), errs
    print(f"selftest: stage 2: {len(s2a)} rows, deterministic, disjoint from stage 1; budgets match the evidence; "
          f"--stage2 rejects stage-1/excluded keys and an over-budget title, accepts fitting lines")


def script_glyphs_after_q(ja):
    """Characters that follow a <qXX> directly but are not the next page's text start (used by selftest_800b)."""
    return [m for m in re.findall(r"<q[0-9a-f]+>(.)", ja) if m in "？！"]


def selftest_800b():
    """0x800b is a page end with one argument word (0xafb68 treats it like 0x8002; findings/renderer.md): export
    shows it as <qXX> (not as the glyph its argument happens to be), the Japanese round-trips word for word, and an
    English <qXX> text wraps, counts lines per page and keeps its controls like <pXX>."""
    names = mapfile.glyph_names(GLYPHS)
    hits = [(loc, ws) for _, _, _, loc, ws, kind, _, _ in all_items() if 0x800b in ws]
    assert hits, "selftest: no 0x800b text found"
    for loc, ws in hits:
        ja = markup(ws, names)
        assert ja.count("<q") == ws.count(0x800b) and "<800b>" not in ja, loc
        args = [ws[i + 1] for i, w in enumerate(ws) if w == 0x800b]  # the argument words, in order
        assert [int(a, 16) for a in re.findall(r"<q([0-9a-f]+)>", ja)] == args, f"{loc}: <qXX> arguments"
        assert sum(1 for c in controls(ja) if c.startswith("<q")) == len(args), loc
        assert script_glyphs_after_q(ja) == [], f"{loc}: an argument word shown as a glyph"
    en = "Driver: " + " ".join(f"Word{i}" for i in range(30)) + "<q8>Next<q9>Last"
    blob = wrap(en, hits[0][1])
    pl = page_lines(blob)
    assert len(pl) == 3 and pl[1:] == [1, 1] and pl[0] >= 2, pl
    assert controls(en) == ["<q8>", "<q9>"] and controls("A<q08>B<p8>") == ["<q8>", "<p8>"]
    ws = struct.unpack(">%dH" % (len(blob) // 2), blob)
    k = ws.index(0x800b); assert ws[k + 1] == 8 and mapedit.line_widths(blob)[-2:] == mapedit.line_widths(mapedit.encode_text("Next<q9>Last"))[-2:]
    print(f"selftest: 0x800b page end with argument: {len(hits)} location(s) export <qXX> with their argument words, none shown as a glyph; wrap/page-lines/controls ok")


def demo():
    assert NAME_RE.sub("{name}", "<8003>ボク<8007><8007>「うん") == "{name}「うん"
    assert name_placeholder([0x8003, 1, 2, 0x8007, 0x8007, 5]) == [0x8003, 1, 2, 0x8007, 0x8007]
    assert uid([0x7b, 0x8000]) == uid([0x7b, 0x8000]) and len(uid([1])) == 10
    w = [0x7b, 0x8000]
    tr = {uid(w): "shared", "M_D03000:a:18": "override"}
    assert pick(tr, "M_D03000:a:18", w) == "override" and pick(tr, "M_D03001:a:18", w) == "shared"
    assert pick({}, "M_D03000:a:18", w) is None and LOC_RE.match("M_A01000:1bbd:4")
    # stage-1 partition rules
    assert [event_shape(j) for j in ("おば「うん」", "{name}「え？」", "<8008>おばちゃん<8009>「ね」", "『どんぐり』",
            "「むしゃむしゃ」", "<8008>裸足の季節<8009>", "緑ちゃん|おばちゃん", "風かおる")] == \
        ["speech", "speech", "speech", "narration", "speech", "title", "other", "other"]
    assert loc_class("M_A04007:88cc:26", "勇人「おい」") == (True, "event speech")
    assert not loc_class("M_B05000:61b2:16", "こりぼん|イカ飯")[0] and not loc_class("nameentry:2:2", "ひらがな")[0]
    assert not loc_class("M_A:1:1", "風かおる")[0] and not loc_class("M_A:1:1", "{name}|")[0]
    assert not loc_class("item:6:0", "x")[0] and not loc_class("onmem:MusiName:1", "x")[0]
    assert loc_class("0x1002ed10", "x")[0] and not loc_class("0x1001c3e8", "太郎")[0]
    assert bulk_class("未知「うん」", ["M_A:1:1"], ["未知", "良"])[0] is False
    assert bulk_class("運転手「心地良く」", ["M_E01000:52da:278"], ["良"]) == (True, "event speech")
    assert bulk_class("はい", ["M_A:1:2", "nameentry:1:7"], [])[0] is False  # every location must be eligible
    assert choice_count_words([1, 2, 0x8001, 3, 0x8000]) == 2
    assert choice_options("Yes|No") == ["Yes", "No"] and choice_options("Yes||No") is None


if __name__ == "__main__":
    demo()
    args = sys.argv[1:]
    opt = lambda k, dflt: args[args.index(k) + 1] if k in args else dflt
    if args[:1] == ["export"]:
        export(Path(opt("--out", str(paths.WORK / "script"))))
    elif args[:1] == ["batches"]:
        batches(Path(opt("--out", str(paths.WORK / "batches"))), int(opt("--size", "200")))
    elif args[:1] == ["selftest"]:
        selftest()
    elif args[:1] == ["check"]:
        sys.exit(1 if check(args[1], "--stage1" in args, "--stage2" in args) else 0)
    elif args[:1] == ["import"]:
        only = set(opt("--only", "").split(",")) - {""} or None
        import_(args[1], Path(opt("--out", str(paths.BUILD / "USRDIR" / "map"))), only,
                Path(opt("--onmem-out", str(paths.BUILD / "USRDIR" / "onmem"))))
    else:
        sys.exit(__doc__)
