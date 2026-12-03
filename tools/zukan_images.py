"""Build all 128 English Insect Encyclopedia pages (submenu/insect_root/zukan_001..128.tm2.gzx).

usage: python zukan_images.py [--preview-dir DIR]

Reads clean original textures from USRDIR (preferring <file>.orig when installed) and
translation/images/zukan.tsv, preserves all insect photographs, colored index tabs,
scientific Latin names, curved divider rules, and book-page shading, replaces the
Japanese labels and descriptions with perspective-tilted English typography, verifies
every TIM2 header/CLUT/size via tim2.verify, and writes outputs under build/USRDIR/.
"""
import csv
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import paths, poke, tim2  # noqa: E402

MANIFEST = paths.ROOT / "translation" / "images" / "zukan.tsv"


def orig_path(rel):
    p = paths.USRDIR / rel
    bak = p.with_name(p.name + ".orig")
    return bak if bak.exists() else p


def find_font(*names):
    env = os.environ.get("BN3_ZUKAN_FONT")
    if env and Path(env).is_file():
        return Path(env)
    win = Path(r"C:\Windows\Fonts")
    for name in names:
        cand = win / name
        if cand.is_file():
            return cand
    raise SystemExit(f"none of {names} found in {win}; set BN3_ZUKAN_FONT")


FONT_SERIF_B = None
FONT_SERIF = None
FONT_SANS_B = None
FONT_SANS = None


def init_fonts():
    global FONT_SERIF_B, FONT_SERIF, FONT_SANS_B, FONT_SANS
    FONT_SERIF_B = find_font("georgiab.ttf", "timesbd.ttf", "segoeuib.ttf")
    FONT_SERIF = find_font("georgia.ttf", "times.ttf", "segoeui.ttf")
    FONT_SANS_B = find_font("segoeuib.ttf", "arialbd.ttf")
    FONT_SANS = find_font("seguisb.ttf", "segoeui.ttf", "arial.ttf")


def inpaint_ink_poly(img, pred, bbox, dilate=2, max_v=130):
    """Mask dark neutral ink pixels where pred(x, y) holds inside bbox, dilate, and inpaint from beige paper."""
    from PIL import Image, ImageFilter

    x0, y0, x1, y1 = bbox
    crop = img.crop(bbox)
    w, h = crop.size
    px = crop.load()
    masked = set()
    for cy in range(h):
        gy = y0 + cy
        for cx in range(w):
            gx = x0 + cx
            if not pred(gx, gy):
                continue
            r, g, b, a = px[cx, cy]
            if a > 180 and max(r, g, b) < max_v and (max(r, g, b) - min(r, g, b)) < 24:
                masked.add((cx, cy))
    for _ in range(dilate):
        masked |= {(x + dx, y + dy) for x, y in masked
                   for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                   if 0 <= x + dx < w and 0 <= y + dy < h and pred(x0 + x + dx, y0 + y + dy)}
    if not masked:
        return
    remaining = set(masked)
    while remaining:
        layer = []
        for x, y in remaining:
            nbrs = [(x + dx, y + dy) for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                    if 0 <= x + dx < w and 0 <= y + dy < h and (x + dx, y + dy) not in remaining
                    and px[x + dx, y + dy][3] > 200]
            if nbrs:
                col = tuple(sum(px[nx, ny][c] for nx, ny in nbrs) // len(nbrs) for c in range(4))
                layer.append((x, y, col))
        if not layer:
            break
        for x, y, col in layer:
            px[x, y] = col
            remaining.remove((x, y))
    mask = Image.new("L", (w, h), 0)
    mp = mask.load()
    for x, y in masked:
        mp[x, y] = 255
    blurred = crop.filter(ImageFilter.GaussianBlur(radius=1.1))
    crop.paste(blurred, mask=mask)
    img.paste(crop, (x0, y0))


def paste_rotated_text(img, text, center_xy, box_wh, font_file, max_size, min_size=11,
                       angle=0.0, fill=(24, 23, 21, 255), align="left", line_gap=4, wrap_lines=True):
    from PIL import Image, ImageDraw, ImageFont

    bw, bh = box_wh
    pad = 24
    canvas = Image.new("RGBA", (bw + 2 * pad, bh + 2 * pad), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    chosen = None
    for size in range(max_size, min_size - 1, -1):
        font = ImageFont.truetype(str(font_file), size)
        if wrap_lines:
            lines = []
            for para in text.split("\n"):
                words, cur = para.split(), ""
                for word in words:
                    cand = word if not cur else f"{cur} {word}"
                    if cur and (draw.textbbox((0, 0), cand, font=font)[2] - draw.textbbox((0, 0), cand, font=font)[0]) > bw:
                        lines.append(cur)
                        cur = word
                    else:
                        cur = cand
                lines.append(cur)
        else:
            lines = [text]
        bbs = [draw.textbbox((0, 0), ln, font=font) for ln in lines]
        ws = [bb[2] - bb[0] for bb in bbs]
        lh = size + line_gap
        tot_h = len(lines) * size + max(0, len(lines) - 1) * line_gap
        if max(ws) <= bw and tot_h <= bh:
            chosen = (font, lines, bbs, lh, tot_h)
            break
    assert chosen is not None, f"zukan text does not fit {bw}x{bh}: {text!r}"
    font, lines, bbs, lh, tot_h = chosen
    cy = pad + (bh - tot_h) // 2 if not wrap_lines else pad
    for ln, bb in zip(lines, bbs):
        lw = bb[2] - bb[0]
        if align == "center":
            lx = pad + (bw - lw) // 2 - bb[0]
        elif align == "right":
            lx = pad + bw - lw - bb[0]
        else:
            lx = pad - bb[0]
        draw.text((lx, cy - bb[1]), ln, font=font, fill=fill)
        cy += lh

    rot = canvas.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    rx = int(round(center_xy[0] - rot.width / 2))
    ry = int(round(center_xy[1] - rot.height / 2))
    img.alpha_composite(rot, (rx, ry))


def render_page(data, row, page_num):
    img = tim2.export_image(data)
    lay = row["layout"]
    ink = (25, 24, 22, 255)

    def r_rule_y(x):
        if page_num == 88:
            return (164.0 - 0.14 * (x - 385)) if x < 450 else (155.0 - 0.03 * (x - 450))
        return (153.0 - 0.154 * (x - 385)) if x < 450 else (143.0 - 0.026 * (x - 450))

    def l_rule_y(x):
        t = max(0.0, min(1.0, (x - 27.0) / 249.0))
        return 194.5 - 32.5 * t - 18.0 * t * (1.0 - t)

    # 1. Body description first (before right-margin title is drawn)
    if lay == "R":
        def pred_body_r(x, y):
            if y < 146 or y > 422:
                return False
            if y <= r_rule_y(x) + 4.5:
                return False
            x_lo = 386 + 0.165 * (y - 155)
            x_hi = 630 + 0.192 * (y - 155)
            return x_lo <= x <= x_hi

        inpaint_ink_poly(img, pred_body_r, (380, 144, 686, 426), dilate=2, max_v=126)
        paste_rotated_text(img, row["body_en"], (522, 282), (226, 224), FONT_SANS,
                           max_size=18, min_size=13, angle=2.5, fill=ink, align="left", line_gap=5)
    elif lay == "L":
        def pred_body_l(x, y):
            if y < 164 or y > 460:
                return False
            if y <= l_rule_y(x) + 4.5:
                return False
            x_lo = 30 + 0.145 * (y - 195)
            x_hi = 287 + 0.152 * (y - 195)
            return x_lo <= x <= x_hi

        inpaint_ink_poly(img, pred_body_l, (24, 162, 336, 464), dilate=2, max_v=122)
        paste_rotated_text(img, row["body_en"], (174, 308), (232, 218), FONT_SANS,
                           max_size=18, min_size=13, angle=6.8, fill=ink, align="left", line_gap=5)
    else:
        # Layout S: body on lower-left page below banner photo
        def pred_body_s(x, y):
            y_top = 207.0 - 0.095 * (x - 30)
            if y < y_top or y > 456:
                return False
            x_lo = 28 + 0.145 * (y - 207)
            x_hi = 298 + 0.148 * (y - 200)
            return x_lo <= x <= x_hi

        inpaint_ink_poly(img, pred_body_s, (24, 180, 342, 460), dilate=2, max_v=122)
        paste_rotated_text(img, row["body_en"], (172, 322), (234, 212), FONT_SANS,
                           max_size=18, min_size=13, angle=5.8, fill=ink, align="left", line_gap=5)

    # 2. Header (Sci: + Taxonomy above divider rule)
    if lay in ("R", "S"):
        if page_num == 88:
            inpaint_ink_poly(img, lambda x, y: 452 <= x <= 506 and 34 <= y <= 62, (448, 30, 512, 66), dilate=2, max_v=126)
            paste_rotated_text(img, "Sci. Name", (480, 48), (96, 22), FONT_SERIF_B,
                               max_size=15, min_size=11, angle=3.0, fill=ink, align="center", wrap_lines=False)
        else:
            inpaint_ink_poly(img, lambda x, y: 374 <= x <= 443 and 40 <= y <= 76, (370, 36, 446, 80), dilate=2, max_v=126)
            paste_rotated_text(img, "Sci:", (412, 58), (56, 26), FONT_SERIF_B,
                               max_size=18, min_size=13, angle=4.5, fill=ink, align="right", wrap_lines=False)

        def pred_tax_r(x, y):
            if x < 376 or x > 606:
                return False
            y_top = 115 if page_num == 88 else 102
            return y_top <= y <= r_rule_y(x) - 4.5

        inpaint_ink_poly(img, pred_tax_r, (372, 98, 610, 162), dilate=2, max_v=126)
        if page_num == 88:
            from PIL import ImageDraw
            ImageDraw.Draw(img).line([(385, 160), (450, 151), (614, 148)], fill=ink, width=2)
        tax_y = 134 if page_num == 88 else 125
        paste_rotated_text(img, row["taxonomy_en"], (494, tax_y), (222, 24), FONT_SANS_B,
                           max_size=15, min_size=11, angle=3.2, fill=ink, align="left", wrap_lines=False)
    else:
        # Layout L: header on Left page (colon '：' extends up to x=95; longest Latin genus 'Chrysozephyrus' starts at x=96)
        from PIL import ImageDraw
        inpaint_ink_poly(img, lambda x, y: 22 <= x <= 95 and 78 <= y <= 116, (18, 74, 98, 120), dilate=1, max_v=124)
        paste_rotated_text(img, "Sci:", (64, 96), (56, 26), FONT_SERIF_B,
                           max_size=18, min_size=13, angle=7.2, fill=ink, align="right", wrap_lines=False)

        def pred_tax_l(x, y):
            if x < 22 or x > 276:
                return False
            yr = l_rule_y(x)
            return (yr - 34.0) <= y <= (yr + 3.0)

        inpaint_ink_poly(img, pred_tax_l, (18, 120, 280, 198), dilate=2, max_v=124)
        ImageDraw.Draw(img).line([(28, 193), (150, 175), (275, 162)], fill=ink, width=2)
        paste_rotated_text(img, row["taxonomy_en"], (150, 158), (242, 24), FONT_SANS_B,
                           max_size=15, min_size=11, angle=7.5, fill=ink, align="left", wrap_lines=False)

    # 3. Right-margin vertical species name (all 128 pages; slanted parallel to right book edge below colored tab y>=42)
    def pred_margin(x, y):
        if y < 42 or y > 418:
            return False
        x_lo = 604 + 0.192 * (y - 42)
        x_hi = 662 + 0.192 * (y - 42)
        return x_lo <= x <= x_hi

    inpaint_ink_poly(img, pred_margin, (600, 40, 740, 424), dilate=2, max_v=114)
    paste_rotated_text(img, row["name_en"], (662, 228), (346, 36), FONT_SERIF_B,
                       max_size=24, min_size=15, angle=-79.1, fill=ink, align="left", wrap_lines=False)

    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)


def build(preview_dir=None):
    init_fonts()
    if preview_dir is not None:
        preview_dir.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader((ln for ln in f if not ln.startswith("#file")),
                                   fieldnames=("file", "layout", "name_en", "taxonomy_en", "body_en", "status"),
                                   delimiter="\t"))
    reviewed = [r for r in rows if r["status"] == "reviewed"]
    assert len(reviewed) == 128, f"expected 128 reviewed zukan rows, got {len(reviewed)}"
    for i, row in enumerate(reviewed, 1):
        rel = row["file"]
        src = orig_path(rel)
        raw, orig_t, gz = tim2.load(src)
        rebuilt_t, prev_im = render_page(orig_t, row, i)
        tim2.verify(orig_t, rebuilt_t)
        out = paths.BUILD / "USRDIR" / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(poke.pack(bytearray(rebuilt_t), gz, poke.gzip_header(raw)))
        if preview_dir is not None and i in (1, 2, 3, 11, 51, 70, 88, 124, 128):
            prev_im.save(preview_dir / f"zukan_{i:03d}.png")
    print(f"built {len(reviewed)} reviewed English encyclopedia page(s)")


if __name__ == "__main__":
    prev = None
    if sys.argv[1:2] == ["--preview-dir"] and len(sys.argv) == 3:
        prev = Path(sys.argv[2])
    elif len(sys.argv) != 1:
        raise SystemExit(__doc__)
    build(prev)
