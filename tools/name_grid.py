"""Build the English player-name grid in title/nameentry/nameentry.bin.gzx.

usage: python name_grid.py [SOURCE] [OUTPUT]

With no arguments, augments an existing build output when present (run it after
script.py import), otherwise reads the untouched game file, and writes the build path.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mapedit, mapfile, paths, poke  # noqa: E402

REL = Path("title/nameentry/nameentry.bin.gzx")
GRID_SECTIONS = {4, 5, 7}
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-'."
LOWER = "abcdefghijklmnopqrstuvwxyz0123456789-'."


def original(path):
    backup = path.with_name(path.name + ".orig")
    return backup if backup.exists() else path


def page(text):
    """Ninety selectable values: 9 rows x 10 cells, unused cells stay blank."""
    values = poke.encode(text)
    assert len(values) <= 90 and len(set(values)) == len(values)
    return values + [0] * (90 - len(values))


def display(values):
    """The visible 5 + gap + 5 grid (9 rows); final row ends with 0x8000."""
    out = []
    for n in range(9):
        row = values[n * 10:(n + 1) * 10]
        out += row[:5] + [0] + row[5:] + [0x8000 if n == 8 else 0x8001]
    assert len(out) == 108
    return struct.pack(">108H", *out)


def value_rows(values, final=0x8001):
    out = []
    for n in range(9):
        out += values[n * 10:(n + 1) * 10] + [final if n == 8 else 0x8001]
    assert len(out) == 99
    return out


def rows(body):
    words = struct.unpack(">%dH" % (len(body) // 2), body)
    out, row = [], []
    for word in words:
        if word in (0x8000, 0x8001):
            out.append(row); row = []
        else:
            row.append(word)
    assert not row
    return out


def apply(data):
    upper, lower = page(UPPER), page(LOWER)

    # Default name and page tabs are ordinary index-addressed menu records.
    for section, replacements in ((1, {3: "Boku"}), (2, {2: "ABC", 3: "abc"})):
        off, size = mapfile.sections(data)[section]
        recs = mapfile.records(data[off:off + size])
        for index, text in replacements.items():
            recs[index] = poke.encode(text)
        data = mapedit.replace_section(data, section, mapfile.join_records(recs))

    data = mapedit.replace_section(data, 4, display(upper))
    data = mapedit.replace_section(data, 5, display(lower))

    off, size = mapfile.sections(data)[7]
    old_rows = rows(data[off:off + size])
    assert len(old_rows) == 20 and all(len(row) == 10 for row in old_rows)
    words = []
    for row in old_rows[:2]:  # class grid (1-9 and A-I), unrelated to name entry
        words += row + [0x8001]
    words += value_rows(upper) + value_rows(lower, 0x8000)
    assert len(words) == 220
    return mapedit.replace_section(data, 7, struct.pack(">220H", *words))


def verify(old, new):
    assert new == apply(old), "name-entry build differs from the deterministic English grid"
    before, after = mapfile.sections(old), mapfile.sections(new)
    assert len(before) == len(after)
    for section in (0, 3, 6):
        a, n = before[section]; b, m = after[section]
        assert old[a:a + n] == new[b:b + m], f"section {section} changed"


def build(src, out):
    raw = src.read_bytes()
    old = mapfile.load(src)
    new = apply(old)
    verify(old, new)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(poke.pack(bytearray(new), True, poke.gzip_header(raw)))
    assert mapfile.load(out) == new
    print(f"English name grid -> {out} (verified)")


def demo():
    assert len(page(UPPER)) == 90 and page(UPPER)[:10] == poke.encode("ABCDEFGHIJ")
    assert page(LOWER)[20:30] == poke.encode("uvwxyz0123")
    assert len(display(page(UPPER))) == 216 and len(value_rows(page(UPPER))) == 99


if __name__ == "__main__":
    demo()
    output = Path(sys.argv[2]) if len(sys.argv) > 2 else paths.BUILD / "USRDIR" / REL
    source = original(Path(sys.argv[1])) if len(sys.argv) > 1 else output if output.exists() else original(paths.USRDIR / REL)
    build(source, output)
