"""Build English UI sprite sheets (TIM2 textures in standalone files, .bin.gzx sections, and onmem archives).

usage: python ui_images.py [--preview-dir DIR]

Reads clean original textures from USRDIR (preferring <file>.orig when installed), renders
English sub-sprites within each BUV region, and writes verified outputs under build/USRDIR/.
When a container in build/USRDIR/ already holds translated text sections from script.py import
or name_grid.py, only the target TIM2 section/entry is replaced so text and graphics compose.
"""
import collections
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import archive, mapedit, mapfile, paths, poke, tim2  # noqa: E402


def orig_path(rel):
    p = paths.USRDIR / rel
    bak = p.with_name(p.name + ".orig")
    return bak if bak.exists() else p


def find_font(*names):
    env = os.environ.get("BN3_UI_FONT")
    if env and Path(env).is_file():
        return Path(env)
    win = Path(r"C:\Windows\Fonts")
    for name in names:
        cand = win / name
        if cand.is_file():
            return cand
    raise SystemExit(f"none of {names} found in {win}; set BN3_UI_FONT")


FONT_BOLD = None
FONT_SEMI = None
FONT_HAND = None


def init_fonts():
    global FONT_BOLD, FONT_SEMI, FONT_HAND
    FONT_BOLD = find_font("segoeuib.ttf", "arialbd.ttf", "trebucbd.ttf")
    FONT_SEMI = find_font("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf")
    FONT_HAND = find_font("segoeprb.ttf", "segoepr.ttf", "comicbd.ttf", "segoeuib.ttf")


def fit_font(draw, lines, font_file, max_w, max_h, max_size, min_size=9, stroke=0, line_gap=4):
    from PIL import ImageFont

    for size in range(max_size, min_size - 1, -1):
        font = ImageFont.truetype(str(font_file), size)
        widths, heights = [], []
        for line in lines:
            bb = draw.textbbox((0, 0), line, font=font, stroke_width=stroke)
            widths.append(bb[2] - bb[0])
            heights.append(bb[3] - bb[1])
        total_h = len(lines) * size + max(0, len(lines) - 1) * line_gap
        if max(widths) <= max_w and max(total_h, sum(heights)) <= max_h:
            return font, size
    raise AssertionError(f"UI text {lines!r} does not fit {max_w}x{max_h} even at {min_size}px")


def draw_centered(img, box, text, font_file, max_size, fill=(20, 20, 20, 255),
                  stroke_width=0, stroke_fill=(0, 0, 0, 255), shadow=None,
                  pad_x=10, pad_y=8, align="center", line_gap=2):
    from PIL import Image, ImageDraw

    u0, v0, u1, v1 = box
    bw, bh = u1 - u0, v1 - v0
    layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    lines = text.split("\n")
    font, _ = fit_font(draw, lines, font_file, bw - 2 * pad_x, bh - 2 * pad_y,
                       max_size, stroke=stroke_width, line_gap=line_gap)
    bbs = [draw.textbbox((0, 0), line, font=font, stroke_width=stroke_width) for line in lines]
    hs = [bb[3] - bb[1] for bb in bbs]
    total_h = sum(hs) + max(0, len(lines) - 1) * line_gap
    cur_y = (bh - total_h) // 2
    for line, bb, lh in zip(lines, bbs, hs):
        lw = bb[2] - bb[0]
        if align == "center":
            lx = (bw - lw) // 2 - bb[0]
        elif align == "left":
            lx = pad_x - bb[0]
        else:
            lx = bw - pad_x - lw - bb[0]
        ly = cur_y - bb[1]
        if shadow is not None:
            sx, sy, scol = shadow
            draw.text((lx + sx, ly + sy), line, font=font, fill=scol,
                      stroke_width=stroke_width, stroke_fill=scol)
        draw.text((lx, ly), line, font=font, fill=fill,
                  stroke_width=stroke_width, stroke_fill=stroke_fill)
        cur_y += lh + line_gap
    img.alpha_composite(layer, (u0, v0))


def clear_speech_bubble(img, box):
    """Erase interior lettering of an oval speech bubble while keeping border and tail intact."""
    u0, v0, u1, v1 = box
    crop = img.crop(box)
    w, h = crop.size
    px = crop.load()

    outside = set()
    q = collections.deque()
    for x in range(w):
        for y in (0, h - 1):
            if px[x, y][3] < 200 or min(px[x, y][:3]) < 165:
                outside.add((x, y)); q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if (x, y) not in outside and (px[x, y][3] < 200 or min(px[x, y][:3]) < 165):
                outside.add((x, y)); q.append((x, y))
    while q:
        x, y = q.popleft()
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in outside:
                r, g, b, a = px[nx, ny]
                if a < 200 or min(r, g, b) < 170:
                    outside.add((nx, ny))
                    q.append((nx, ny))
    # Keep 2px inner anti-aliased rim of the black oval border untouched
    protected = set(outside)
    for _ in range(2):
        protected |= {(x + dx, y + dy) for x, y in protected
                      for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                      if 0 <= x + dx < w and 0 <= y + dy < h}
    samples = [px[x, y] for y in range(h // 4, 3 * h // 4)
               for x in range(w // 4, 3 * w // 4)
               if (x, y) not in protected and min(px[x, y][:3]) > 180]
    bg = collections.Counter(samples).most_common(1)[0][0]
    for y in range(h):
        for x in range(w):
            if (x, y) not in protected:
                px[x, y] = bg
    img.paste(crop, (u0, v0))


def render_bubble(img, buvs, idx, text, max_size=26):
    u, v, bw, bh, _, _ = buvs[idx]
    box = (u, v, u + bw, v + bh)
    clear_speech_bubble(img, box)
    # Shift text slightly away from top/bottom tail if asymmetric, center works well in 160x128
    draw_centered(img, (u + 12, v + 14, u + bw - 12, v + bh - 16),
                  text, FONT_BOLD, max_size, fill=(18, 18, 18, 255),
                  pad_x=6, pad_y=4, line_gap=2)


def inpaint_masked(crop, masked, vertical_bias=False):
    from PIL import Image, ImageFilter

    w, h = crop.size
    px = crop.load()
    remaining = set(masked)
    steps = ((-1, 0, 1), (1, 0, 1), (0, -1, 3 if vertical_bias else 1), (0, 1, 3 if vertical_bias else 1))
    while remaining:
        layer = []
        for x, y in remaining:
            nbrs = [(x + dx, y + dy, wt) for dx, dy, wt in steps
                    if 0 <= x + dx < w and 0 <= y + dy < h and (x + dx, y + dy) not in remaining]
            if nbrs:
                tw = sum(wt for _, _, wt in nbrs)
                col = tuple(sum(px[nx, ny][c] * wt for nx, ny, wt in nbrs) // tw for c in range(4))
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
    blurred = crop.filter(ImageFilter.GaussianBlur(radius=0.9))
    crop.paste(blurred, mask=mask)


def render_wood_sign(img, buvs, idx, text, max_size=28, text_box_inset=(14, 10, 14, 14),
                     red_also=False):
    u, v, bw, bh, _, _ = buvs[idx]
    crop = img.crop((u, v, u + bw, v + bh))
    w, h = crop.size
    px = crop.load()
    exterior = {(x, y) for y in range(h) for x in range(w) if px[x, y][3] < 220}
    near_edge = set(exterior)
    for _ in range(5):
        near_edge |= {(x + dx, y + dy) for x, y in near_edge
                      for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                      if 0 <= x + dx < w and 0 <= y + dy < h}
    masked = set()
    for y in range(h):
        for x in range(w):
            if (x, y) in near_edge:
                continue
            r, g, b, _ = px[x, y]
            low_sat_halo = (r - b < 18 and r < 152)
            if (r < 96 and g < 86 and b < 76) or low_sat_halo or (red_also and r - g > 40):
                masked.add((x, y))
    for _ in range(2):
        masked |= {(x + dx, y + dy) for x, y in masked
                   for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                   if 0 <= x + dx < w and 0 <= y + dy < h and (x + dx, y + dy) not in exterior}
    if masked:
        inpaint_masked(crop, masked, vertical_bias=True)
    img.paste(crop, (u, v))
    l, t, r_in, b_in = text_box_inset
    draw_centered(img, (u + l, v + t, u + bw - r_in, v + bh - b_in),
                  text, FONT_BOLD, max_size,
                  fill=(30, 20, 12, 255),
                  shadow=(1, 1, (210, 182, 138, 120)),
                  pad_x=2, pad_y=2)


def clear_hud_bar(img, box, x_start):
    u0, v0, u1, v1 = box
    crop = img.crop(box)
    w, h = crop.size
    px = crop.load()
    sample_end = min(w - 10, x_start + 120)
    for y in range(h):
        row_bg = min((px[x, y] for x in range(x_start, max(x_start + 1, sample_end))),
                     key=lambda c: c[0] + c[1] + c[2])
        for x in range(x_start, w):
            orig = px[x, y]
            a = min(row_bg[3], orig[3]) if x > w - 32 else row_bg[3]
            px[x, y] = (row_bg[0], row_bg[1], row_bg[2], a)
    img.paste(crop, (u0, v0))


# --- 1. onmemtex.tm2 ---
def patch_onmemtex(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    from PIL import ImageDraw
    draw = ImageDraw.Draw(img)

    # BUV[5] (216, 92, 432, 128): 0123456789ミリ -> replace (396, 92, 432, 128) with baseline-aligned "mm"
    draw.rectangle((396, 92, 431, 127), fill=(0, 0, 0, 0))
    # Like the original digits, the unit is plain white + alpha with no outline: the game tints it (black on the
    # specimen-box card, where a dark stroke turned "mm" into a solid smear; white on the Jumbo cage).
    draw_centered(img, (396, 98, 432, 128), "mm", FONT_SEMI, 27,
                  fill=(255, 255, 255, 255), pad_x=1, pad_y=1)

    # BUV[23] (672, 48, 944, 84): 0123456789. :センチ -> replace (888, 48, 944, 84) with baseline-aligned "cm"
    draw.rectangle((888, 48, 943, 83), fill=(0, 0, 0, 0))
    draw_centered(img, (888, 54, 944, 84), "cm", FONT_SEMI, 28,
                  fill=(255, 255, 255, 255), pad_x=2, pad_y=1)

    # BUV[22] (0, 0, 680, 44): *何回使っても１日１匹しか減りません*
    clear_hud_bar(img, (0, 0, 680, 44), 8)
    draw_centered(img, (12, 2, 668, 42),
                  "* Reuse freely: at most 1 bug is used up per day *",
                  FONT_SEMI, 23, fill=(238, 238, 238, 255),
                  shadow=(1, 1, (0, 0, 0, 220)), pad_x=8, pad_y=4)

    # BUV[26] OK, BUV[27] Back
    for idx, label in ((26, "OK"), (27, "Back")):
        u, v, bw, bh, _, _ = buvs[idx]
        clear_hud_bar(img, (u, v, u + bw, v + bh), 4)
        draw_centered(img, (u + 4, v + 2, u + bw - 4, v + bh - 2),
                      label, FONT_SEMI, 24, fill=(240, 240, 240, 255),
                      shadow=(1, 1, (0, 0, 0, 220)), pad_x=4, pad_y=3)

    # BUV[29..34]: button icon(s) on left + Japanese action prompt on right
    hud_prompts = [
        (29, 64, "Dive In"),
        (30, 64, "Take Out Rod"),
        (31, 64, "Cast Line"),
        (32, 115, "Catch & Rig"),
        (33, 64, "Stop"),
        (34, 64, "Spread Sugar Water"),
    ]
    for idx, x_start, label in hud_prompts:
        u, v, bw, bh, _, _ = buvs[idx]
        clear_hud_bar(img, (u, v, u + bw, v + bh), x_start)
        draw_centered(img, (u + x_start + 2, v + 4, u + bw - 8, v + bh - 4),
                      label, FONT_SEMI, 24, fill=(240, 240, 240, 255),
                      shadow=(1, 1, (0, 0, 0, 220)), pad_x=2, pad_y=4, align="left")

    # BUV[8] (800, 172, 872, 204): [音声] badge -> [VOICE] (red border is x_rel=10..62, y_rel=0..29)
    u, v, bw, bh, _, _ = buvs[8]
    draw.rectangle((u + 15, v + 4, u + 57, v + 25), fill=(0, 0, 0, 255))
    draw_centered(img, (u + 13, v + 3, u + 59, v + 26), "VOICE",
                  FONT_BOLD, 15, fill=(238, 238, 238, 255), pad_x=1, pad_y=1)

    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)



# --- 2. Title screen (title.bin[0] and title_mrg.tm2.gzx) ---
TITLE_ITEMS = ("New Game", "Continue", "Memories", "Settings")
TITLE_Y_CENTERS = (33, 91, 149, 206)


def draw_title_menu_block(img, u, v, bw, bh):
    from PIL import ImageDraw
    ImageDraw.Draw(img).rectangle((u, v, u + bw - 1, v + bh - 1), fill=(0, 0, 0, 0))
    for yc, label in zip(TITLE_Y_CENTERS, TITLE_ITEMS):
        box = (u + 6, v + yc - 24, u + bw - 6, v + yc + 24)
        # Outer pale halo + inner green outline + white core (matches PRESS START BUTTON)
        draw_centered(img, box, label, FONT_BOLD, 31,
                      fill=(238, 242, 236, 255),
                      stroke_width=5, stroke_fill=(192, 198, 190, 220),
                      pad_x=4, pad_y=2)
        draw_centered(img, box, label, FONT_BOLD, 31,
                      fill=(242, 245, 240, 255),
                      stroke_width=3, stroke_fill=(54, 104, 24, 255),
                      pad_x=4, pad_y=2)


def patch_title_bin0(data):
    img = tim2.export_image(data)
    draw_title_menu_block(img, 0, 48, 300, 240)
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)



def patch_title_mrg(data):
    from PIL import ImageDraw

    img = tim2.export_image(data)
    draw = ImageDraw.Draw(img)
    # BUV[3] (1696, 40, 2016, 280): 4 title menu items
    draw_title_menu_block(img, 1696, 40, 320, 240)
    # BUV[1] (0, 432, 856, 568): subtitle pill (opaque white x=145..305, y=481..542) with transparent grass-knockout "North"
    from PIL import Image
    pill_bg = img.getpixel((152, 485))
    draw.rectangle((146, 488, 300, 535), fill=pill_bg)
    ko = Image.new("RGBA", (154, 48), (0, 0, 0, 0))
    draw_centered(ko, (2, 2, 152, 46), "North", FONT_BOLD, 26,
                  fill=(255, 255, 255, 255), pad_x=4, pad_y=2)
    kpx = ko.load()
    ipx = img.load()
    for ky in range(48):
        for kx in range(154):
            ka = kpx[kx, ky][3]
            if ka > 0:
                r0, g0, b0, a0 = ipx[146 + kx, 488 + ky]
                ipx[146 + kx, 488 + ky] = (r0, g0, b0, max(0, a0 - ka))
    draw.rectangle((302, 472, 855, 558), fill=(0, 0, 0, 0))
    draw_centered(img, (306, 476, 850, 552), "Little Boku's Big Prairie",
                  FONT_BOLD, 36, fill=(252, 252, 252, 255),
                  stroke_width=3, stroke_fill=(178, 178, 178, 220),
                  shadow=(2, 2, (140, 140, 140, 180)),
                  pad_x=4, pad_y=4, align="left")
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)



# --- 3. Submenu desk speech bubbles (base.tm2 & sysimg/img_submenu_base.tm2) ---
DESK_BUBBLES = {
    10: "Settings",
    11: "Bug Net",
    12: "Bag",
    13: "Tackle",
    14: "Outfit",
    15: "Bug Kit",
    16: "Back",
}


def patch_desk_bubbles(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    for idx, label in DESK_BUBBLES.items():
        render_bubble(img, buvs, idx, label, max_size=26)
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


# --- 4. Bug Kit / Specimen sheets ---
SPECIMEN_BUBBLES = {
    7: "Jumbo\nCage",
    8: "Release\nBug",
    9: "Bug Cage",
    10: "View\nList",
    11: "Prev\nPage",
    12: "Next\nPage",
    13: "Erase\nEntry",
    14: "Loupe",
    15: "Syringe",
    16: "Jar",
    17: "Open\nPage",
    18: "Next\nPage",
    19: "Prev\nPage",
}


def patch_specimen_parts(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    for idx, label in SPECIMEN_BUBBLES.items():
        render_bubble(img, buvs, idx, label, max_size=25)
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


def patch_submenu_icon(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    render_bubble(img, buvs, 24, "Sort", max_size=28)
    render_wood_sign(img, buvs, 2, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))
    render_wood_sign(img, buvs, 3, "Pick", max_size=28, text_box_inset=(32, 32, 22, 32))
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


def patch_specimen_base(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    render_wood_sign(img, buvs, 14, "Back", max_size=26, text_box_inset=(24, 22, 24, 26))
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


# --- 5. Fishing (submenu/fish/fish.bin.gzx[0]) ---
def patch_fish0(data):
    from PIL import ImageDraw

    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    draw = ImageDraw.Draw(img)

    # BUV[7] (0, 112, 408, 192): Catch stats strip — keep exact dynamic number blank slots!
    bg = img.getpixel((5, 117))
    ink = (22, 22, 22, 255)
    # Row 0 (y=112..152): [Max: 0..83] [digits 84..143] [. 144..148] [digit 149..169] [cm / Aug 170..339] [day 340..380] [erase 日 380..407]
    draw.rectangle((0, 112, 83, 151), fill=bg)
    draw_centered(img, (2, 114, 83, 150), "Max:", FONT_SEMI, 24, fill=ink, pad_x=2, pad_y=2, align="right")
    draw.rectangle((170, 112, 339, 151), fill=bg)
    draw_centered(img, (172, 114, 338, 150), "cm  /  Aug", FONT_SEMI, 23, fill=ink, pad_x=2, pad_y=2, align="center")
    draw.rectangle((380, 112, 407, 151), fill=bg)

    # Row 1 (y=152..192): [count 0..40] [caught  Avg: 41..258] [digits 259..319] [. 320..324] [digit 325..345] [cm 346..407]
    draw.rectangle((41, 152, 258, 191), fill=bg)
    draw_centered(img, (44, 154, 142, 190), "caught", FONT_SEMI, 22, fill=ink, pad_x=2, pad_y=2, align="left")
    draw_centered(img, (152, 154, 257, 190), "Avg:", FONT_SEMI, 23, fill=ink, pad_x=2, pad_y=2, align="right")
    draw.rectangle((346, 152, 407, 191), fill=bg)
    draw_centered(img, (348, 154, 404, 190), "cm", FONT_SEMI, 23, fill=ink, pad_x=2, pad_y=2, align="left")

    # BUV[35] (0, 192, 210, 572): unselected rig labels over teal woven mat — copy from BUV[35]'s own clean rows!
    orig_fish = img.copy()
    rigs = ("Tight-line", "Fly", "Float")
    for (yc, src_y), label in zip(((101, 43), (190, 128), (280, 218)), rigs):
        patch = orig_fish.crop((14, 192 + src_y, 196, 192 + src_y + 42))
        img.paste(patch, (14, 192 + yc - 21))
        draw_centered(img, (14, 192 + yc - 20, 196, 192 + yc + 20), label,
                      FONT_SEMI, 24, fill=(216, 228, 226, 255),
                      shadow=(2, 2, (8, 36, 38, 230)), pad_x=4, pad_y=2)

    # BUV[36, 37, 38] (840, 362..554, 1016): selected large rig labels (176x64 each)
    for idx, label in zip((36, 37, 38), rigs):
        u, v, bw, bh, _, _ = buvs[idx]
        patch = orig_fish.crop((456 + 120, 72 + 110, 456 + 120 + bw, 72 + 110 + bh))
        img.paste(patch, (u, v))
        draw_centered(img, (u + 4, v + 4, u + bw - 4, v + bh - 4), label,
                      FONT_BOLD, 38, fill=(224, 234, 232, 255),
                      stroke_width=2, stroke_fill=(10, 38, 40, 240),
                      shadow=(3, 3, (6, 26, 28, 220)), pad_x=4, pad_y=2)

    # BUV[0] wooden Back arrow
    render_wood_sign(img, buvs, 0, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))

    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)



# --- 6. Clothes (sysimg/img_clothes_base.tm2) ---
CLOTHES_PAIRS = [
    (6, 7, "Shoes On"),
    (8, 9, "Barefoot"),
    (30, 31, "Teddy Bear"),
    (32, 33, "Puppy"),
    (34, 35, "Fishy"),
    (36, 37, "Plain White"),
    (38, 39, "Battler 7"),
    (40, 41, "Jet Cider"),
    (42, 43, "Original"),
    (46, 47, "Shirtless"),
]


def patch_clothes(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    # Clean green woven mat is BUV[64] (0, 520, 416, 1016) in clut=4!
    for small_idx, big_idx, label in CLOTHES_PAIRS:
        for idx, is_big in ((small_idx, False), (big_idx, True)):
            u, v, bw, bh, _, _ = buvs[idx]
            mx = 8 + (400 - min(bw, 400)) // 2
            my = 528 + ((idx * 17) % (470 - bh))
            img.paste(img.crop((mx, my, mx + bw, my + bh)), (u, v))
            if is_big:
                draw_centered(img, (u + 4, v + 2, u + bw - 4, v + bh - 2), label,
                              FONT_BOLD, 40, fill=(222, 230, 222, 255),
                              stroke_width=2, stroke_fill=(14, 36, 16, 240),
                              shadow=(3, 3, (8, 24, 10, 220)), pad_x=4, pad_y=2)
            else:
                draw_centered(img, (u + 3, v + 1, u + bw - 3, v + bh - 1), label,
                              FONT_SEMI, 22, fill=(214, 224, 214, 255),
                              shadow=(2, 2, (10, 28, 12, 230)), pad_x=2, pad_y=1)
    render_wood_sign(img, buvs, 0, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


# --- 7. Settings (sysimg/img_config_parts.tm2) ---
CONFIG_GROUPS_3 = [
    (4, (5, 6, 7), ("Relaxed", "Normal", "Instant")),
    (8, (9, 10, 11), ("Always On", "With Net Only", "Hidden")),
    (12, (13, 14, 15), ("Voice + Subs", "Voice Only", "Subs Only")),
    (16, (17, 18, 19), ("Large", "Small", "Mini")),
    (20, (21, 22, 23), ("Crisp", "Normal", "Soft")),
    (28, (29, 30, 31), ("Low", "Normal", "High")),
]
CONFIG_GROUP_2 = (24, (25, 26), ("Normal", "Midnight Mode"))


def patch_config(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    orig = img.copy()

    # Clean vignette-preserving horizontal red-mat bands from orig BUV[24] (0, 40, 420, 330) & BUV[4] (1296, 290, 1716, 580)
    u24, v24, _, _, _, _ = buvs[24]
    u4, v4, _, _, _, _ = buvs[4]
    clean_top = orig.crop((u24, v24 + 28, u24 + 420, v24 + 68))      # 420x40
    clean_mid = orig.crop((u24, v24 + 124, u24 + 420, v24 + 166))    # 420x42
    clean_bot = orig.crop((u24, v24 + 218, u24 + 420, v24 + 258))    # 420x40
    clean_strip64 = orig.crop((u24, v24 + 114, u24 + 420, v24 + 178))  # 420x64
    clean_2a = orig.crop((u4, v4 + 82, u4 + 420, v4 + 122))          # 420x40
    clean_2b = orig.crop((u4, v4 + 166, u4 + 420, v4 + 208))         # 420x42

    for mat_idx, sel_idxs, labels in CONFIG_GROUPS_3:
        um, vm, bw, bh, _, _ = buvs[mat_idx]
        img.paste(clean_top, (um, vm + 44))
        img.paste(clean_mid, (um, vm + 124))
        img.paste(clean_bot, (um, vm + 204))
        for yc, label in zip((64, 144, 224), labels):
            draw_centered(img, (um + 24, vm + yc - 18, um + bw - 24, vm + yc + 18),
                          label, FONT_SEMI, 23, fill=(224, 220, 220, 255),
                          shadow=(2, 2, (36, 8, 8, 230)), pad_x=4, pad_y=2)
        for s_idx, label in zip(sel_idxs, labels):
            us, vs, sbw, sbh, _, _ = buvs[s_idx]
            sx = (420 - sbw) // 2
            img.paste(clean_strip64.crop((sx, 0, sx + sbw, sbh)), (us, vs))
            draw_centered(img, (us + 6, vs + 4, us + sbw - 6, vs + sbh - 4),
                          label, FONT_BOLD, 40, fill=(230, 226, 226, 255),
                          stroke_width=2, stroke_fill=(38, 10, 10, 240),
                          shadow=(3, 3, (28, 6, 6, 220)), pad_x=4, pad_y=2)

    mat_idx, sel_idxs, labels = CONFIG_GROUP_2
    um, vm, bw, bh, _, _ = buvs[mat_idx]
    img.paste(clean_2a, (um, vm + 68))
    img.paste(clean_2b, (um, vm + 176))
    for yc, label in zip((88, 197), labels):
        draw_centered(img, (um + 24, vm + yc - 18, um + bw - 24, vm + yc + 18),
                      label, FONT_SEMI, 23, fill=(224, 220, 220, 255),
                      shadow=(2, 2, (36, 8, 8, 230)), pad_x=4, pad_y=2)
    for s_idx, label in zip(sel_idxs, labels):
        us, vs, sbw, sbh, _, _ = buvs[s_idx]
        sx = (420 - sbw) // 2
        img.paste(clean_strip64.crop((sx, 0, sx + sbw, sbh)), (us, vs))
        draw_centered(img, (us + 6, vs + 4, us + sbw - 6, vs + sbh - 4),
                      label, FONT_BOLD, 40, fill=(230, 226, 226, 255),
                      stroke_width=2, stroke_fill=(38, 10, 10, 240),
                      shadow=(3, 3, (28, 6, 6, 220)), pad_x=4, pad_y=2)

    render_wood_sign(img, buvs, 0, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


# --- 8. Bag / Items (submenu/item/item.bin.gzx[0] and [2]) ---
def patch_item0(data):
    """Localize the Radio Exercise Stamp Card in item.bin.gzx section 0 BUV[0] (1208, 0, 328, 440)."""
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    u, v, bw, bh, _, _ = buvs[0]
    card = img.crop((u, v, u + bw, v + bh))
    px = card.load()
    # Mask blue printed Japanese title (left of boy illustration x<188, below punch hole y>34) and bottom motto
    masked = set()
    for y in range(34, 116):
        for x in range(18, 188):
            r, g, b, _ = px[x, y]
            if b - r > 12 or min(r, g, b) < 165:
                masked.add((x, y))
    for y in range(404, 430):
        for x in range(50, 278):  # preserve the two printed '*' asterisks at x~38 and x~289
            r, g, b, _ = px[x, y]
            if b - r > 12 or min(r, g, b) < 165:
                masked.add((x, y))
    for _ in range(1):
        masked |= {(x + dx, y + dy) for x, y in masked
                   for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                   if 16 <= x + dx < bw - 16 and 32 <= y + dy < bh - 8}
    inpaint_masked(card, masked)
    img.paste(card, (u, v))
    blue_ink = (52, 115, 142, 245)
    draw_centered(img, (u + 20, v + 38, u + 188, v + 72), "Radio Exercise",
                  FONT_BOLD, 22, fill=blue_ink, pad_x=2, pad_y=1, align="left")
    draw_centered(img, (u + 20, v + 72, u + 188, v + 112), "Stamp Card",
                  FONT_BOLD, 28, fill=blue_ink, pad_x=2, pad_y=1, align="left")
    draw_centered(img, (u + 50, v + 404, u + 278, v + 430), "Have a lively summer vacation!",
                  FONT_SEMI, 15, fill=blue_ink, pad_x=2, pad_y=1)
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)



BOTTLE_CAPS = [
    "01. Japan",
    "02. Kingdom of Bhutan",
    "03. India",
    "04. Republic of Indonesia",
    "05. Dem. Rep. of Vietnam",
    "06. Mongolian People's Rep.",
    "07. Kingdom of Nepal",
    "08. Pakistan",
    "09. People's Rep. of Bangladesh",
    "10. Malaysia",
    "11. Australia",
    "12. Kingdom of Tonga",
    "13. Republic of Nauru",
    "14. Western Samoa",
    "15. New Zealand",
    "16. Papua New Guinea",
    "17. United Kingdom",
    "18. French Republic",
    "19. Republic of San Marino",
    "20. Kingdom of Belgium",
    "21. Principality of Monaco",
    "22. West Germany (FRG)",
    "23. East Germany (GDR)",
    "24. Soviet Union (USSR)",
    "25. Swiss Confederation",
    "26. Kingdom of the Netherlands",
    "27. Vatican City State",
    "28. Kingdom of Norway",
    "29. United Arab Emirates",
    "30. Kingdom of Jordan",
    "31. Republic of Turkey",
    "32. Kingdom of Saudi Arabia",
    "33. State of Qatar",
    "34. Republic of Cyprus",
    "35. Algeria",
    "36. Fed. Rep. of Nigeria",
    "37. Arab Republic of Egypt",
    "38. Republic of Kenya",
    "39. Republic of Ghana",
    "40. Kingdom of Swaziland",
    "41. Republic of Burundi",
    "42. United Rep. of Tanzania",
    "43. United States of America",
    "44. Canada",
    "45. Republic of Cuba",
    "46. Jamaica",
    "47. Fed. Rep. of Brazil",
    "48. Republic of Panama",
    "49. Argentine Republic",
    "50. Republic of Chile",
]

GLASS_CRAFTS = [
    '"Fox"',
    '"Swallows"',
    '"Squirrel"',
    '"Angel"',
    '"Summer Sky"',
    '"Summer Prairie"',
    '"Winter Snow"',
]


def patch_item2(data):
    from PIL import ImageDraw

    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    draw = ImageDraw.Draw(img)

    # Wooden signs: BUV[0] Back, BUV[2] Use (つかう), BUV[1] Eat (食べる)
    render_wood_sign(img, buvs, 0, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))
    render_wood_sign(img, buvs, 2, "Use", max_size=28, text_box_inset=(14, 10, 14, 12))
    render_wood_sign(img, buvs, 1, "Eat", max_size=28, text_box_inset=(14, 10, 14, 12))

    # Count badges BUV[28, 29, 30] (60x104): clear Japanese counter kanji (匹/枚/個) at bottom of badge
    for idx in (28, 29, 30):
        u, v, bw, bh, _, _ = buvs[idx]
        badge_bg = img.getpixel((u + 30, v + 24))
        draw.rectangle((u + 8, v + 56, u + bw - 8, v + bh - 8), fill=badge_bg)

    # BUV[32] (0, 40, 408, 2040): 50 bottle-cap country headers (40px each)
    draw.rectangle((0, 40, 407, 2039), fill=(0, 0, 0, 0))
    for i, name in enumerate(BOTTLE_CAPS):
        ry = 40 + i * 40
        draw_centered(img, (6, ry + 3, 404, ry + 37), name, FONT_BOLD, 24,
                      fill=(242, 242, 242, 255),
                      stroke_width=3, stroke_fill=(68, 68, 68, 235),
                      shadow=(1, 1, (40, 40, 40, 180)),
                      pad_x=2, pad_y=2, align="left")

    # BUV[33] (408, 322, 816, 602): 7 glass-craft headers (40px each; left prefix on rows 0..3, right title on rows 0..6)
    draw.rectangle((408, 322, 815, 601), fill=(0, 0, 0, 0))
    for i, title in enumerate(GLASS_CRAFTS):
        ry = 322 + i * 40
        if i < 4:
            draw_centered(img, (414, ry + 3, 628, ry + 37), "Glass Craft:", FONT_BOLD, 23,
                          fill=(242, 242, 242, 255),
                          stroke_width=3, stroke_fill=(68, 68, 68, 235),
                          shadow=(1, 1, (40, 40, 40, 180)),
                          pad_x=2, pad_y=2, align="left")
        draw_centered(img, (632, ry + 3, 812, ry + 37), title, FONT_BOLD, 22,
                      fill=(242, 242, 242, 255),
                      stroke_width=3, stroke_fill=(68, 68, 68, 235),
                      shadow=(1, 1, (40, 40, 40, 180)),
                      pad_x=2, pad_y=2, align="center")

    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


# --- 9. Diary UI (diary_d.bin.gzx & diary_n.bin.gzx sections 0 and 1) ---
def patch_diary0(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    render_bubble(img, buvs, 3, "Sleep", max_size=26)
    render_bubble(img, buvs, 1, "Next\nPage", max_size=25)
    render_bubble(img, buvs, 2, "Prev\nPage", max_size=25)
    render_wood_sign(img, buvs, 0, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


def patch_diary1(data):
    from PIL import ImageDraw

    img = tim2.export_image(data)
    draw = ImageDraw.Draw(img)
    bg = img.getpixel((324, 27))
    # BUV[3] (324, 27, 513, 54): 7 weekday stamps, 27x27 each
    draw.rectangle((324, 27, 512, 53), fill=bg)
    for i, wd in enumerate(("Su", "Mo", "Tu", "We", "Th", "Fr", "Sa")):
        cx = 324 + i * 27
        draw_centered(img, (cx + 1, 28, cx + 26, 53), wd, FONT_BOLD, 16,
                      fill=(19, 19, 19, 255), pad_x=0, pad_y=1)
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


# --- 10. Name-entry notebook & Done arrow + Memory/Favorites screens ---
def patch_nameentry0(data):
    from PIL import ImageDraw

    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    render_wood_sign(img, buvs, 0, "Done", max_size=28, text_box_inset=(12, 28, 28, 28))

    # BUV[30] (448, 172, 410, 584): Japonica Picture Diary sunflower cover
    u, v, bw, bh, _, _ = buvs[30]
    draw = ImageDraw.Draw(img)
    teal_bg = img.getpixel((u + 280, v + 52))
    draw.rectangle((u + 18, v + 40, u + 288, v + 109), fill=teal_bg)
    draw_centered(img, (u + 22, v + 41, u + 286, v + 63), "Illustrated Nature Series",
                  FONT_SEMI, 16, fill=(64, 164, 200, 255), pad_x=2, pad_y=1, align="left")
    draw_centered(img, (u + 20, v + 63, u + 288, v + 107), "Japonica Study Book",
                  FONT_BOLD, 28, fill=(224, 220, 184, 255), pad_x=2, pad_y=2, align="left")

    card_bg = img.getpixel((u + 120, v + 430))
    # Rounded [タテ] badge (x_rel=36..95, y_rel=444..468) -> [Note], えにっき (x_rel=97..224, y_rel=430..472) -> Picture Diary
    draw.rectangle((u + 41, v + 447, u + 90, v + 465), fill=card_bg)
    draw_centered(img, (u + 40, v + 445, u + 91, v + 467), "Note",
                  FONT_SEMI, 13, fill=(72, 72, 72, 255), pad_x=1, pad_y=0)
    draw.rectangle((u + 96, v + 430, u + 224, v + 473), fill=card_bg)
    draw_centered(img, (u + 98, v + 432, u + 224, v + 473), "Picture Diary",
                  FONT_BOLD, 24, fill=(18, 18, 18, 255), pad_x=2, pad_y=2, align="left")

    line_bg = img.getpixel((u + 250, v + 506))
    draw.rectangle((u + 80, v + 498, u + 230, v + 516), fill=line_bg)
    lbl_ink = (42, 42, 42, 255)
    draw_centered(img, (u + 79, v + 498, u + 136, v + 516), "th Grade",
                  FONT_SEMI, 12, fill=lbl_ink, pad_x=1, pad_y=0, align="left")
    draw_centered(img, (u + 150, v + 498, u + 196, v + 516), "Class",
                  FONT_SEMI, 12, fill=lbl_ink, pad_x=1, pad_y=0, align="left")
    draw_centered(img, (u + 214, v + 498, u + 266, v + 516), "Name",
                  FONT_SEMI, 12, fill=lbl_ink, pad_x=1, pad_y=0, align="left")

    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)



def patch_memory0(data):
    """Localize Memories menu Back sign + 3 Japanese-bearing preview thumbnails in img_memory_root.bin.gzx[0]."""
    from PIL import ImageDraw

    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    render_wood_sign(img, buvs, 0, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))

    # 1. Specimen card thumbnail in BUV[12] around (40, 220, 260, 390)
    spec = img.crop((40, 220, 260, 390))
    spx = spec.load()
    smask = set()
    for y in range(64, 140):
        for x in range(44, 174):
            r, g, b, _ = spx[x, y]
            # Black ink has low chroma (g - r <= 10), preserving green beetle/leaf corner stamps!
            if max(r, g, b) < 118 and g - r <= 10:
                smask.add((x, y))
    for _ in range(1):
        smask |= {(x + dx, y + dy) for x, y in smask
                  for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                  if 40 <= x + dx < 180 and 62 <= y + dy < 142}
    inpaint_masked(spec, smask)
    img.paste(spec, (40, 220))
    draw_centered(img, (84, 286, 206, 314), "Ageha Cho 11",
                  FONT_SEMI, 18, fill=(24, 24, 22, 255), pad_x=2, pad_y=1)
    draw_centered(img, (84, 326, 208, 354), "Aug 10   86 mm",
                  FONT_SEMI, 16, fill=(24, 24, 22, 255), pad_x=2, pad_y=1)

    # 2. Mini Aug 1 Picture Diary thumbnail in BUV[11] around (0, 680, 420, 840)
    diary = img.crop((0, 720, 420, 832))
    dpx = diary.load()
    for x0, x1 in ((15, 203), (213, 374)):
        for y in range(5, 104):
            # Sample clean paper pixels on this scanline (brightest neutral grey)
            row_samples = sorted((dpx[x, y] for x in range(x0, x1)), key=lambda c: c[0] + c[1] + c[2], reverse=True)
            bg = row_samples[min(8, len(row_samples) - 1)]
            for x in range(x0, x1):
                dpx[x, y] = bg
    img.paste(diary, (0, 720))
    ddraw = ImageDraw.Draw(img)
    for ry in (748, 772, 796, 820):
        ddraw.line([(16, ry), (202, ry)], fill=(120, 134, 138, 180), width=1)
        ddraw.line([(214, ry), (373, ry)], fill=(120, 134, 138, 180), width=1)
    draw_centered(img, (18, 728, 201, 822),
                  "Finally arrived at\nUncle's house!\nIt's a huge place,",
                  FONT_HAND, 16, fill=(26, 26, 26, 245), pad_x=2, pad_y=1, align="left", line_gap=4)
    draw_centered(img, (216, 728, 372, 822),
                  "with a giant\nmountain right\nin front of us!",
                  FONT_HAND, 16, fill=(26, 26, 26, 245), pad_x=2, pad_y=1, align="left", line_gap=4)

    # 3. Haiku preview thumbnail in BUV[15] (840, 480, 1260, 960)
    hk = img.crop((840, 480, 1260, 960))
    hpx = hk.load()
    # White halo (min>148) + black core (max<58) inside (74..316, 48..444)
    halo = {(x, y) for y in range(48, 444) for x in range(74, 316) if min(hpx[x, y][:3]) > 145}
    core = {(x, y) for y in range(48, 444) for x in range(74, 316) if max(hpx[x, y][:3]) < 58}
    near_halo = set(halo)
    for _ in range(5):
        near_halo |= {(x + dx, y + dy) for x, y in near_halo
                      for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                      if 70 <= x + dx < 320 and 44 <= y + dy < 448}
    hmask = halo | (core & near_halo)
    for _ in range(3):
        hmask |= {(x + dx, y + dy) for x, y in hmask
                  for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                  if 70 <= x + dx < 320 and 44 <= y + dy < 448}
    inpaint_masked(hk, hmask)
    img.paste(hk, (840, 480))
    poem_box = (876, 560, 1224, 860)
    poem_txt = "Sweet breeze\nat this house tonight,\nJingisukan!\n\n          - Hiromi"
    draw_centered(img, poem_box, poem_txt, FONT_BOLD, 28,
                  fill=(18, 20, 18, 255), stroke_width=3, stroke_fill=(240, 244, 238, 230),
                  shadow=(0, 0, (240, 244, 238, 180)),
                  pad_x=8, pad_y=8, line_gap=8)

    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)



def patch_wood_buv0(data):
    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    render_wood_sign(img, buvs, 0, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))
    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, img


# --- 11. Bug Sumo & Bug Trade (sysimg/img_sumo_00.tm2) ---
SUMO_BUBBLES = {
    5: "Release\nBug",
    6: "Trade\nBug",
    7: "Bug Cage",
    8: "Jumbo\nCage",
    9: "Bug\nRank",
    10: "Match\nNotes",
    11: "Place\nBug",
    12: "Ring\nBell",
}


def patch_sumo(data):
    from PIL import ImageDraw

    img = tim2.export_image(data)
    _, _, _, _, _, _, buvs = tim2.layout(data)
    draw = ImageDraw.Draw(img)

    for idx, label in SUMO_BUBBLES.items():
        render_bubble(img, buvs, idx, label, max_size=25)

    # BUV[15] (328, 1380, 440, 1476): starburst 新技! -> New!
    u, v, bw, bh, _, _ = buvs[15]
    sb_bg = img.getpixel((u + bw // 2, v + 22))
    draw.rectangle((u + 26, v + 30, u + bw - 26, v + bh - 30), fill=sb_bg)
    draw_centered(img, (u + 22, v + 28, u + bw - 22, v + bh - 28), "New!",
                  FONT_BOLD, 20, fill=(18, 18, 18, 255), pad_x=1, pad_y=1)

    # Wood signs: BUV[0] Back, BUV[1] Close, BUV[2] ↑Trade↓
    render_wood_sign(img, buvs, 0, "Back", max_size=28, text_box_inset=(24, 10, 24, 18))
    render_wood_sign(img, buvs, 1, "Close", max_size=26, text_box_inset=(14, 10, 14, 12))
    render_wood_sign(img, buvs, 2, "Trade", max_size=26, text_box_inset=(18, 10, 18, 12), red_also=True)

    # BUV[78] (1288, 1744, 1424, 1816): carved Stamina plaque
    u, v, bw, bh, _, _ = buvs[78]
    plaque_wood = img.getpixel((u + 20, v + 14))
    draw.rectangle((u + 12, v + 13, u + bw - 13, v + bh - 14), fill=plaque_wood)
    draw_centered(img, (u + 12, v + 12, u + bw - 12, v + bh - 12), "Stamina",
                  FONT_BOLD, 24, fill=(196, 162, 102, 255),
                  stroke_width=2, stroke_fill=(44, 30, 14, 245), pad_x=2, pad_y=2)

    # Chalkboard labels BUV[68] Weak, BUV[69] Strong, BUV[70] King (inpaint bright chalk > 125)
    for idx, word in ((68, "Weak"), (69, "Strong"), (70, "King")):
        u, v, bw, bh, _, _ = buvs[idx]
        crop = img.crop((u, v, u + bw, v + bh))
        px = crop.load()
        masked = {(x, y) for y in range(2, bh - 2) for x in range(2, bw - 2)
                  if max(px[x, y][:3]) > 122}
        for _ in range(2):
            masked |= {(x + dx, y + dy) for x, y in masked
                       for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                       if 1 <= x + dx < bw - 1 and 1 <= y + dy < bh - 1}
        inpaint_masked(crop, masked)
        img.paste(crop, (u, v))
        draw_centered(img, (u + 10, v + 14, u + bw - 10, v + bh - 14), word,
                      FONT_HAND, 40, fill=(198, 194, 188, 235), pad_x=4, pad_y=4)

    # 3 notebook valuation lines: ノコギリクワガタ換算で [red oval 450..562; '.' at ~510, '匹' at ~532..560] の価値
    orig_sumo = img.copy()
    for y0, y1 in ((405, 437), (747, 779), (1053, 1085)):
        # Copy clean gradient-matched paper strip from 36px above (y0 - 36 .. y0 - 4)
        clean_paper = orig_sumo.crop((136, y0 - 36, 450, y0 - 4))
        img.paste(clean_paper, (136, y0))
        clean_paper_r = orig_sumo.crop((562, y0 - 36, 668, y0 - 4))
        img.paste(clean_paper_r, (562, y0))
        # Inpaint dark '匹' strokes (x=526..562) inside the right end of the pink/red oval while keeping '.' at x<524
        oval_r = img.crop((526, y0, 563, y1))
        opx = oval_r.load()
        ow, oh = oval_r.size
        omask = {(x, y) for y in range(oh) for x in range(ow) if opx[x, y][1] < 105 and opx[x, y][2] < 105}
        for _ in range(1):
            omask |= {(x + dx, y + dy) for x, y in omask
                      for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                      if 0 <= x + dx < ow and 0 <= y + dy < oh}
        if omask:
            inpaint_masked(oval_r, omask)
        img.paste(oval_r, (526, y0))
        draw_centered(img, (200, y0, 446, y1), "Worth", FONT_SEMI, 23,
                      fill=(24, 24, 24, 255), pad_x=2, pad_y=1, align="right")
        draw_centered(img, (568, y0, 750, y1), "Stag Beetle(s)", FONT_SEMI, 22,
                      fill=(24, 24, 24, 255), pad_x=2, pad_y=1, align="left")

    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)


# --- 11b. Bug Sumo 75 Winning-Move Banners (sysimg/kimarite.tm2) ---
KIMARITE_75 = [
    "FINISHER",         # 00: 決まり手
    "DOUBLE DRAW",      # 01: 両者、引き分け
    "PUSH OUT",         # 02: 押し出し
    "STAMINA WIN",      # 03: スタミナ勝ち
    "SELF KO",          # 04: 自爆
    "TOMOE",            # 05: 巴投げ
    "DODGE CRASH",      # 06: いなし自爆
    "PALM SLAP",        # 07: 張り手
    "LEG PULL",         # 08: 足引き
    "PALM THRUST",      # 09: つっぱり
    "LIFT OUT",         # 10: つり出し
    "GIANT SLAP",       # 11: 大張り手
    "SPIN TOSS",        # 12: カサ回し
    "HEAD-ON",          # 13: ガチンコ
    "BACK CRUSH",       # 14: サバ折り
    "ARM THROW",        # 15: 上手投げ
    "BODY SLAM",        # 16: 叩きつけ
    "RING PIVOT",       # 17: うっちゃり
    "BULL RUSH",        # 18: がぶりより
    "FLING AWAY",       # 19: 弾き飛ばし
    "SIDESTEP",         # 20: やりすごし
    "LEG SWEEP",        # 21: すそはらい
    "SCOOP THROW",      # 22: すくい投げ
    "HEAD CHARGE",      # 23: ぶちかまし
    "FORCE DOWN",       # 24: あびせ倒し
    "SELF BOMBER",      # 25: 自分ボンバー
    "PIVOT THROW",      # 26: うっちゃり投げ
    "BRAINBUSTER",      # 27: ブレンバスター
    "MANTIS SLAM",      # 28: カマキリバスター
    "HORN FLICK",       # 29: ツノハジキ
    "SPIN CHARGE",      # 30: トルネードぶちかまし
    "HORN DRILL",       # 31: ツノドリル
    "COMBO CRUSH",      # 32: 連弾あびせ倒し
    "COIN TOSS",        # 33: コイントスこい
    "FIERCE RUSH",      # 34: 激がぶりより
    "SPIN THRUST",      # 35: トルネードつっぱり
    "JUMP SWEEP",       # 36: トランポリンけたぐり
    "DUNG ROLL",        # 37: ふんころがし
    "CHOMP BITE",       # 38: かみつき
    "KARATE CHOP",      # 39: カラテチョップ
    "ROUNDHOUSE",       # 40: 回し蹴り
    "DOUBLE JAB",       # 41: 二連突き
    "TWO-STEP JAB",     # 42: 二段突き
    "FLIP KICK",        # 43: サマーソルトキック
    "FLYING KNEE",      # 44: 真空飛び膝蹴り
    "KARATE KICK",      # 45: カラテキック
    "KILLER SLIDE",     # 46: 殺人スライディング
    "CROSS COUNTER",    # 47: クロスカウンター
    "DROP KICK",        # 48: 飛び蹴り
    "COUNTER",          # 49: カウンター
    "CORNER KICK",      # 50: 三角蹴り
    "AIR 2-KICK",       # 51: 空中二段蹴り
    "DRILL BUTT",       # 52: ドリル頭突き
    "1-2 HEADBUTT",     # 53: ワンツー頭突き
    "HEADBUTT",         # 54: 頭突き
    "JUMP BUTT",        # 55: ジャンプ頭突き
    "ROCKET BUTT",      # 56: ロケット頭突き
    "RAPID JAB",        # 57: 連続突き
    "SCYTHE DROP",      # 58: カマギロチン
    "PULL TRAP",        # 59: 引き込み
    "SCYTHE DRAG",      # 60: カマトラクター
    "HORN SPEAR",       # 61: ツノスピアー
    "MEGA FLIP",        # 62: 超ひっくり返し
    "CLAW HAMMER",      # 63: ハサミトンカチ
    "PINCER SNIP",      # 64: ハサミジャキジャキ
    "HEAVY SWAT",       # 65: ひっぱたき
    "TAIL WHIP",        # 66: シッポムチ
    "PILEDRIVER",       # 67: パイルドライバー
    "JUGGLE HIT",       # 68: お手玉アタック
    "BODY PRESS",       # 69: ボディプレス
    "RAGE DRIVER",      # 70: 怒パイルドライバー
    "MEGA CHARGE",      # 71: 超ぶちかまし
    "TRUE PIVOT",       # 72: 真うっちゃり
    "PIVOT JUMP",       # 73: うっちゃりジャンプ
    "THRUST OUT",       # 74: 突き出し
]


def patch_kimarite(data):
    """Render all 75 upright vertical 64xH Bug Sumo winning-move banners in kimarite.tm2."""
    from PIL import Image, ImageDraw, ImageFont

    _, _, _, _, _, _, buvs = tim2.layout(data)
    assert len(buvs) == len(KIMARITE_75) == 75
    img = Image.new("RGBA", tim2.export_image(data).size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    for (u, v, bw, bh, _, _), label in zip(buvs, KIMARITE_75):
        chars = list(label)
        avail_h = bh - 12
        avail_w = bw - 8
        chosen = None
        for size in range(40, 12, -1):
            font = ImageFont.truetype(str(FONT_BOLD), size)
            sw = 4 if size >= 24 else 3
            bbs = [None if ch == " " else draw.textbbox((0, 0), ch, font=font, stroke_width=sw) for ch in chars]
            sp_h = max(6, size // 3)
            hs = [sp_h if bb is None else (bb[3] - bb[1]) for bb in bbs]
            ws = [0 if bb is None else (bb[2] - bb[0]) for bb in bbs]
            gap = -1 if size >= 24 else -2
            tot_h = sum(hs) + max(0, len(chars) - 1) * gap
            if max(ws) <= avail_w and tot_h <= avail_h:
                chosen = (font, sw, bbs, hs, gap, tot_h)
                break
        assert chosen is not None, f"kimarite {label!r} did not fit {bw}x{bh}"
        font, sw, bbs, hs, gap, tot_h = chosen
        cy = v + (bh - tot_h) // 2
        for ch, bb, ch_h in zip(chars, bbs, hs):
            if bb is not None:
                cw = bb[2] - bb[0]
                lx = u + (bw - cw) // 2 - bb[0]
                ly = cy - bb[1]
                draw.text((lx, ly), ch, font=font, fill=(255, 255, 255, 255),
                          stroke_width=sw, stroke_fill=(0, 0, 0, 255))
            cy += ch_h + gap

    rebuilt, _ = tim2.import_image(data, img)
    return rebuilt, tim2.export_image(rebuilt)


# --- 12. Autosave 32-bit RGBA banners ---
def patch_autosave(sysimg_map):
    from PIL import Image, ImageDraw, ImageFilter

    w, h = 628, 73
    mask = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw_centered(mask, (6, 4, w - 6, 36), "Saving system data...",
                  FONT_SEMI, 22, fill=(255, 255, 255, 255), pad_x=2, pad_y=1, align="left")
    draw_centered(mask, (6, 38, w - 6, 70),
                  "Do not turn off the power while the HDD indicator is flashing.",
                  FONT_SEMI, 19, fill=(255, 255, 255, 255), pad_x=2, pad_y=1, align="left")

    # system_save_m.tm2: white text on opaque black
    img_m = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    img_m.alpha_composite(mask, (0, 0))

    # system_save_k.tm2: blurred black shadow on transparent
    alpha = mask.getchannel("A").filter(ImageFilter.GaussianBlur(radius=2.6))
    img_k = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    blk = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    blk.putalpha(alpha)
    img_k.alpha_composite(blk, (2, 2))

    # now_system_save.tm2: white text + dark outline/drop shadow on transparent
    img_now = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    img_now.alpha_composite(img_k, (0, 0))
    draw_centered(img_now, (6, 4, w - 6, 36), "Saving system data...",
                  FONT_SEMI, 22, fill=(250, 250, 250, 255),
                  stroke_width=1, stroke_fill=(60, 60, 60, 200),
                  pad_x=2, pad_y=1, align="left")
    draw_centered(img_now, (6, 38, w - 6, 70),
                  "Do not turn off the power while the HDD indicator is flashing.",
                  FONT_SEMI, 19, fill=(250, 250, 250, 255),
                  stroke_width=1, stroke_fill=(60, 60, 60, 200),
                  pad_x=2, pad_y=1, align="left")

    out = {}
    for name, im in (("now_system_save.tm2", img_now),
                     ("system_save_k.tm2", img_k),
                     ("system_save_m.tm2", img_m)):
        rebuilt, _ = tim2.import_image(sysimg_map[name], im)
        out[name] = (rebuilt, im)
    return out


# --- Orchestration ---
def write_bin_gzx(rel, sec_patches, preview_dir):
    orig_file = orig_path(rel)
    orig_raw = orig_file.read_bytes()
    orig_dec = mapfile.load(orig_file)
    orig_secs = mapfile.sections(orig_dec)

    out_file = paths.BUILD / "USRDIR" / rel
    base_dec = mapfile.load(out_file) if out_file.exists() else orig_dec

    for sec_idx, patch_fn in sec_patches.items():
        oa, sa = orig_secs[sec_idx]
        rebuilt_tim2, preview_img = patch_fn(orig_dec[oa:oa + sa])
        tim2.verify(orig_dec[oa:oa + sa], rebuilt_tim2)
        base_dec = mapedit.replace_section(base_dec, sec_idx, rebuilt_tim2)
        if preview_dir is not None:
            stem = rel.replace("/", "__").removesuffix(".bin.gzx")
            preview_img.save(preview_dir / f"{stem}_sec{sec_idx}.png")

    out_file.parent.mkdir(parents=True, exist_ok=True)
    packed = poke.pack(bytearray(base_dec), True, poke.gzip_header(orig_raw))
    out_file.write_bytes(packed)
    assert mapfile.load(out_file) == base_dec


def build(preview_dir=None):
    init_fonts()
    if preview_dir is not None:
        preview_dir.mkdir(parents=True, exist_ok=True)

    # 1. Standalone .tm2: submenu/root/base.tm2
    rel = "submenu/root/base.tm2"
    orig_b = orig_path(rel).read_bytes()
    rebuilt_b, prev = patch_desk_bubbles(orig_b)
    tim2.verify(orig_b, rebuilt_b)
    out = paths.BUILD / "USRDIR" / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(rebuilt_b)
    if preview_dir is not None:
        prev.save(preview_dir / "submenu__root__base.png")

    # 2. Standalone .tm2.gzx: title/title/title_mrg.tm2.gzx
    rel = "title/title/title_mrg.tm2.gzx"
    raw, orig_t, gz = tim2.load(orig_path(rel))
    rebuilt_t, prev = patch_title_mrg(orig_t)
    tim2.verify(orig_t, rebuilt_t)
    out = paths.BUILD / "USRDIR" / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(poke.pack(bytearray(rebuilt_t), gz, poke.gzip_header(raw)))
    if preview_dir is not None:
        prev.save(preview_dir / "title__title__title_mrg.png")

    # 3. .bin.gzx containers (composing with any existing script.py / name_grid.py build outputs)
    write_bin_gzx("title/title/title.bin.gzx", {0: patch_title_bin0}, preview_dir)
    write_bin_gzx("title/nameentry/nameentry.bin.gzx", {0: patch_nameentry0}, preview_dir)
    write_bin_gzx("submenu/fish/fish.bin.gzx", {0: patch_fish0}, preview_dir)
    write_bin_gzx("submenu/item/item.bin.gzx", {0: patch_item0, 2: patch_item2}, preview_dir)
    write_bin_gzx("submenu/diary/diary_d.bin.gzx", {0: patch_diary0, 1: patch_diary1}, preview_dir)
    write_bin_gzx("submenu/diary/diary_n.bin.gzx", {0: patch_diary0, 1: patch_diary1}, preview_dir)
    write_bin_gzx("submenu/memory/img_memory_root.bin.gzx", {0: patch_memory0}, preview_dir)
    write_bin_gzx("submenu/memory/okiniiri_top.bin.gzx", {0: patch_wood_buv0}, preview_dir)

    # 4. onmem/onmemdata.bin -> onmemtex.tm2 (preserving ozicall/evsys/subsys if already built)
    rel = "onmem/onmemdata.bin"
    orig_onmem = orig_path(rel).read_bytes()
    orig_ot = dict(archive.parse(orig_onmem))["onmemtex.tm2"]
    rebuilt_ot, prev = patch_onmemtex(orig_ot)
    tim2.verify(orig_ot, rebuilt_ot)
    out_onmem = paths.BUILD / "USRDIR" / rel
    base_onmem = out_onmem.read_bytes() if out_onmem.exists() else orig_onmem
    out_onmem.parent.mkdir(parents=True, exist_ok=True)
    out_onmem.write_bytes(archive.rebuild(base_onmem, {"onmemtex.tm2": rebuilt_ot}))
    if preview_dir is not None:
        prev.save(preview_dir / "onmem__onmemtex.png")

    # 5. onmem/sysimg.bin
    rel = "onmem/sysimg.bin"
    orig_sys = orig_path(rel).read_bytes()
    sys_map = dict(archive.parse(orig_sys))
    sys_updates = {}
    for entry_name, fn in (
        ("img_submenu_base.tm2", patch_desk_bubbles),
        ("img_specimen_parts.tm2", patch_specimen_parts),
        ("submenu_icon.tm2", patch_submenu_icon),
        ("img_specimen_base.tm2", patch_specimen_base),
        ("img_clothes_base.tm2", patch_clothes),
        ("img_config_parts.tm2", patch_config),
        ("img_sumo_00.tm2", patch_sumo),
        ("kimarite.tm2", patch_kimarite),
    ):
        rebuilt_e, prev = fn(sys_map[entry_name])
        tim2.verify(sys_map[entry_name], rebuilt_e)
        sys_updates[entry_name] = rebuilt_e
        if preview_dir is not None:
            prev.save(preview_dir / f"sysimg__{entry_name.removesuffix('.tm2')}.png")
    for entry_name, (rebuilt_e, prev) in patch_autosave(sys_map).items():
        tim2.verify(sys_map[entry_name], rebuilt_e)
        sys_updates[entry_name] = rebuilt_e
        if preview_dir is not None:
            prev.save(preview_dir / f"sysimg__{entry_name.removesuffix('.tm2')}.png")
    out_sys = paths.BUILD / "USRDIR" / rel
    out_sys.parent.mkdir(parents=True, exist_ok=True)
    out_sys.write_bytes(archive.rebuild(orig_sys, sys_updates))

    print("built 12 English UI container(s) (23 TIM2 sprite sheets)")


if __name__ == "__main__":
    prev = None
    if sys.argv[1:2] == ["--preview-dir"] and len(sys.argv) == 3:
        prev = Path(sys.argv[2])
    elif len(sys.argv) != 1:
        raise SystemExit(__doc__)
    build(prev)
