"""Export and rebuild the TIM2 pictures used by Boku 3 (single-CLUT, BUV multi-CLUT, and 32-bit RGBA).

usage: python tim2.py export SOURCE.tm2[.gzx] OUTPUT.png
       python tim2.py import SOURCE.tm2[.gzx] EDITED.png OUTPUT.tm2[.gzx]

The importer keeps the TIM2 header, BUV sub-region table, and palettes byte-for-byte.
Untouched pixels keep their original byte values; edited pixels in indexed sheets are
mapped to the nearest colour within that pixel's assigned CLUT. An unchanged exported
PNG produces a byte-identical output.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import poke  # noqa: E402


def load(path):
    raw = Path(path).read_bytes()
    gz = raw[4:7] == b"\x1f\x8b\x08"
    return raw, bytes(poke.unpack(raw, gz)), gz


def parse_buv(data, start, header_size):
    ext = data[start + 0x30:start + header_size]
    if ext[:4] != b"BUV\x00":
        return []
    count, = struct.unpack_from("<I", ext, 4)
    assert 8 + count * 12 <= len(ext), "truncated BUV table"
    return [struct.unpack_from("<HHHHHH", ext, 8 + 12 * i) for i in range(count)]


def layout(data):
    """Return (width, height, image_type, cluts, pixels, palette_or_end, buvs)."""
    assert data[:4] == b"TIM2" and data[4] == 4, "not a TIM2 v4 file"
    assert data[6:8] == b"\x01\x00", "only one-picture TIM2 files are supported"
    start = {0: 0x10, 1: 0x80}.get(data[5])
    assert start is not None, f"unsupported TIM2 alignment {data[5]}"
    total, clut_size, image_size = struct.unpack_from("<III", data, start)
    header_size, colors = struct.unpack_from("<HH", data, start + 0x0c)
    _, mipmaps, clut_type, image_type = struct.unpack_from("<BBBB", data, start + 0x10)
    width, height = struct.unpack_from("<HH", data, start + 0x14)
    assert header_size >= 0x30 and total == header_size + image_size + clut_size
    assert start + total == len(data), "trailing data or truncated TIM2 picture"
    pixels = start + header_size
    palette = pixels + image_size
    buvs = parse_buv(data, start, header_size)
    if image_type == 5:
        assert colors >= 256 and colors % 256 == 0 and clut_size == colors * 4, \
            f"unexpected 8-bit CLUT size ({colors} colors, {clut_size} bytes)"
        assert clut_type & 0x3f == 3, f"palette is not 32-bit RGBA ({clut_type:#x})"
        assert image_size == width * height
        cluts = colors // 256
        assert cluts == 1 or buvs, "multi-CLUT TIM2 without BUV table"
        for _, _, _, _, ci, _ in buvs:
            assert ci < cluts, f"BUV CLUT index {ci} >= {cluts}"
        return width, height, image_type, cluts, pixels, palette, buvs
    if image_type == 3:
        assert colors == 0 and clut_size == 0, "unexpected CLUT on 32-bit RGBA TIM2"
        assert width * height * 4 <= image_size < width * height * 4 + 0x80
        return width, height, image_type, 0, pixels, palette, buvs
    raise AssertionError(f"unsupported TIM2 image_type {image_type}")


def picture(data):
    """Single-CLUT 8-bit compatibility helper."""
    width, height, image_type, cluts, pixels, palette, _ = layout(data)
    assert image_type == 5 and cluts == 1, "only single-CLUT 8-bit TIM2 supported here"
    return width, height, pixels, palette


def rgba_palette(data, offset):
    return [tuple(data[offset + n:offset + n + 4]) for n in range(0, 1024, 4)]


def clut_map_for(width, height, buvs):
    cmap = bytearray(width * height)
    for u, v, bw, bh, ci, _ in buvs:
        if ci == 0:
            continue
        x1 = min(u + bw, width)
        if x1 <= u:
            continue
        span = bytes([ci]) * (x1 - u)
        for y in range(v, min(v + bh, height)):
            row = y * width
            cmap[row + u:row + x1] = span
    return cmap


def _color_dist(c1, c2):
    a1, a2 = c1[3], c2[3]
    if a1 == 0 and a2 == 0:
        return 0
    p_err = sum((c1[k] * a1 - c2[k] * a2) ** 2 for k in range(3)) // (255 * 255)
    rgb_err = sum((c1[k] - c2[k]) ** 2 for k in range(3)) // 16
    return p_err + rgb_err + 4 * (a1 - a2) ** 2


def nearest_indices(image, colours):
    exact = {colour: index for index, colour in enumerate(colours)}
    cache = {}
    out = bytearray()
    get_pixels = getattr(image, "get_flattened_data", image.getdata)
    for colour in get_pixels():
        index = exact.get(colour)
        if index is None:
            index = cache.get(colour)
            if index is None:
                index = min(range(256), key=lambda n: _color_dist(colour, colours[n]))
                cache[colour] = index
        out.append(index)
    return out, len(cache)


def export_image(data):
    from PIL import Image

    width, height, image_type, cluts, pixels, palette, buvs = layout(data)
    if image_type == 3:
        return Image.frombytes("RGBA", (width, height), data[pixels:pixels + width * height * 4])
    pals = [rgba_palette(data, palette + ci * 1024) for ci in range(cluts)]
    idx = data[pixels:palette]
    image = Image.new("RGBA", (width, height))
    if cluts == 1:
        pal0 = pals[0]
        image.putdata([pal0[i] for i in idx])
    else:
        cmap = clut_map_for(width, height, buvs)
        image.putdata([pals[cmap[p]][idx[p]] for p in range(width * height)])
    return image


def verify(old, new):
    """A rebuilt picture may change pixels, but not its layout, header, BUV table or palette."""
    a = layout(old)
    b = layout(new)
    assert a == b, "TIM2 picture layout changed"
    width, height, image_type, _, pixels, palette, _ = a
    assert old[:pixels] == new[:pixels], "TIM2 header or BUV table changed"
    assert old[palette:] == new[palette:], "TIM2 palette or trailer changed"
    if image_type == 3:
        raw_end = pixels + width * height * 4
        assert old[raw_end:palette] == new[raw_end:palette], "TIM2 32-bit padding changed"
    else:
        assert len(new[pixels:palette]) == width * height


def import_image(data, image):
    """Rebuild `data` from RGBA `image`, returning (rebuilt_bytes, approximated_count)."""
    width, height, image_type, cluts, pixels, palette, buvs = layout(data)
    image = image.convert("RGBA")
    assert image.size == (width, height), f"PNG is {image.size}, expected {(width, height)}"
    if image_type == 3:
        raw_rgba = image.tobytes()
        raw_end = pixels + width * height * 4
        if raw_rgba == data[pixels:raw_end]:
            return bytes(data), 0
        rebuilt = bytearray(data)
        rebuilt[pixels:raw_end] = raw_rgba
        verify(data, rebuilt)
        return bytes(rebuilt), 0

    pals = [rgba_palette(data, palette + ci * 1024) for ci in range(cluts)]
    exacts = [{c: i for i, c in enumerate(pal)} for pal in pals]
    caches = [{} for _ in range(cluts)]
    old_idx = data[pixels:palette]
    cmap = None if cluts == 1 else clut_map_for(width, height, buvs)
    get_pixels = getattr(image, "get_flattened_data", image.getdata)
    new_rgba = list(get_pixels())
    out = bytearray(old_idx)
    changed = False
    for p, colour in enumerate(new_rgba):
        ci = 0 if cmap is None else cmap[p]
        if colour == pals[ci][old_idx[p]]:
            continue
        changed = True
        index = exacts[ci].get(colour)
        if index is None:
            index = caches[ci].get(colour)
            if index is None:
                pal = pals[ci]
                index = min(range(256), key=lambda n: _color_dist(colour, pal[n]))
                caches[ci][colour] = index
        out[p] = index
    if not changed or out == old_idx:
        return bytes(data), 0
    rebuilt = bytearray(data)
    rebuilt[pixels:palette] = out
    verify(data, rebuilt)
    return bytes(rebuilt), sum(len(c) for c in caches)


def export_png(source, output):
    _, data, _ = load(source)
    image = export_image(data)
    image.save(output)
    width, height = image.size
    print(f"{width}x{height} TIM2 -> {output}")


def import_png(source, edited, output):
    from PIL import Image

    raw, data, gz = load(source)
    image = Image.open(edited).convert("RGBA")
    rebuilt, approximated = import_image(data, image)
    if rebuilt == data:
        Path(output).write_bytes(raw)
        print(f"unchanged {output} (byte-identical)")
        return
    packed = poke.pack(rebuilt, gz, poke.gzip_header(raw)) if gz else rebuilt
    Path(output).write_bytes(packed)
    _, checked, _ = load(output)
    assert checked == rebuilt
    print(f"rebuilt {output}; {approximated} edited colour(s) mapped to existing palette(s)")


def demo():
    class Tiny:
        def getdata(self): return [(0, 0, 0, 255), (9, 9, 9, 255), (0, 0, 0, 0)]
    pal = [(0, 0, 0, 255), (10, 10, 10, 255), (255, 255, 255, 0)] + [(255, 0, 0, 255)] * 253
    indices, approximated = nearest_indices(Tiny(), pal)
    assert indices == b"\x00\x01\x02" and approximated == 2


if __name__ == "__main__":
    demo()
    if sys.argv[1:2] == ["export"] and len(sys.argv) == 4:
        export_png(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["import"] and len(sys.argv) == 5:
        import_png(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1:2] == ["selftest"]:
        print("tim2 selftest OK")
    else:
        raise SystemExit(__doc__)
