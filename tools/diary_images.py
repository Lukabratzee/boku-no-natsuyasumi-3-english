"""Build reviewed English picture-diary pages from translation/images/diary.tsv.

usage: python diary_images.py [--font FONT.ttf]

The drawing panel becomes horizontal English; the child's illustration and the
date/weather panel remain untouched. Outputs go to build/USRDIR/.
"""
import csv
import colorsys
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import paths, tim2  # noqa: E402

MANIFEST = paths.ROOT / "translation" / "images" / "diary.tsv"
ART_MANIFEST = paths.ROOT / "translation" / "images" / "diary_art.tsv"
PANEL = (4, 356, 782, 598)


def font_path(args):
    if args[:1] == ["--font"]:
        return Path(args[1])
    configured = os.environ.get("BN3_IMAGE_FONT")
    if configured:
        return Path(configured)
    for candidate in (Path(r"C:\Windows\Fonts\segoepr.ttf"),
                      Path("/System/Library/Fonts/Supplemental/Comic Sans MS.ttf")):
        if candidate.exists():
            return candidate
    raise SystemExit("pass --font FONT.ttf or set BN3_IMAGE_FONT")


def wrap(draw, text, font, width):
    lines = []
    for paragraph in text.split("\n"):
        words, line = paragraph.split(), ""
        for word in words:
            trial = f"{line} {word}".strip()
            if line and draw.textbbox((0, 0), trial, font=font)[2] > width:
                lines.append(line); line = word
            else:
                line = trial
        lines.append(line)
    return lines


def box(value):
    coords = tuple(int(part) for part in value.split(","))
    assert len(coords) == 4 and coords[0] < coords[2] and coords[1] < coords[3]
    return coords


def render_art_label(image, spec, font_file):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    original = image.copy()
    mask_boxes = [box(value) for value in spec["mask_boxes"].split(";")]
    label_box = box(spec["label_box"])
    hue = None if spec["hue"] == "*" else float(spec["hue"])
    hue_tolerance = float(spec["hue_tolerance"])
    sat_min = float(spec["sat_min"])
    value_max = float(spec["value_max"])
    pixels = image.load()
    masked = set()
    for left, top, right, bottom in mask_boxes:
        for y in range(top, bottom):
            for x in range(left, right):
                red, green, blue, _ = pixels[x, y]
                pixel_hue, saturation, value = colorsys.rgb_to_hsv(
                    red / 255, green / 255, blue / 255)
                distance = min(abs(pixel_hue - hue), 1 - abs(pixel_hue - hue)) if hue is not None else 0
                if distance <= hue_tolerance and saturation >= sat_min and value <= value_max:
                    masked.add((x, y))
    if spec.get("force_boxes"):
        for left, top, right, bottom in (box(value) for value in spec["force_boxes"].split(";")):
            masked |= {(x, y) for y in range(top, bottom) for x in range(left, right)}

    # Include the antialiased fringe around each crayon stroke, then fill it
    # inward from the surrounding drawing. This removes only the selected ink;
    # broad rectangular paint-over blocks would destroy the child's artwork.
    for _ in range(2):
        masked |= {(x + dx, y + dy) for x, y in masked
                   for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                   if 0 <= x + dx < image.width and 0 <= y + dy < PANEL[1]}
    remaining = set(masked)
    while remaining:
        layer = []
        for x, y in remaining:
            neighbours = [(x + dx, y + dy) for dx, dy in
                          ((-1, 0), (1, 0), (0, -1), (0, 1))
                          if 0 <= x + dx < image.width and 0 <= y + dy < PANEL[1]
                          and (x + dx, y + dy) not in remaining]
            if neighbours:
                channels = tuple(sum(pixels[nx, ny][channel] for nx, ny in neighbours) // len(neighbours)
                                 for channel in range(4))
                layer.append((x, y, channels))
        assert layer, f"cannot fill art-text mask: {spec['file']}"
        for x, y, channels in layer:
            pixels[x, y] = channels
            remaining.remove((x, y))

    # Palette remapping makes tiny inpaint gradients look blocky. Smooth only
    # the replaced strokes, leaving the untouched crayon texture and artwork
    # pixel-identical.
    mask = Image.new("L", image.size)
    mask_pixels = mask.load()
    for x, y in masked:
        mask_pixels[x, y] = 255
    softened = image.filter(ImageFilter.GaussianBlur(radius=2.5))
    image.paste(softened, mask=mask)
    if spec.get("clone_boxes"):
        for value in spec["clone_boxes"].split(";"):
            destination, source = (box(part) for part in value.split(">"))
            patch = original.crop(source)
            assert patch.size == (destination[2] - destination[0], destination[3] - destination[1])
            feather = Image.new("L", patch.size)
            feather_draw = ImageDraw.Draw(feather)
            feather_draw.rectangle((5, 5, patch.width - 6, patch.height - 6), fill=255)
            feather = feather.filter(ImageFilter.GaussianBlur(radius=5))
            image.paste(patch, destination, feather)
    if spec.get("fill_boxes"):
        for value in spec["fill_boxes"].split(";"):
            destination_text, colour = value.split(">")
            destination = box(destination_text)
            size = (destination[2] - destination[0], destination[3] - destination[1])
            patch = Image.new("RGBA", size, colour)
            feather = Image.new("L", size)
            feather_draw = ImageDraw.Draw(feather)
            feather_draw.rounded_rectangle((4, 4, size[0] - 5, size[1] - 5), radius=18, fill=255)
            feather = feather.filter(ImageFilter.GaussianBlur(radius=5))
            image.paste(patch, destination, feather)

    draw = ImageDraw.Draw(image)
    width = label_box[2] - label_box[0] - 20
    height = label_box[3] - label_box[1] - 14
    for size in (32, 30, 28, 26, 24, 22, 20):
        font = ImageFont.truetype(str(font_file), size)
        lines = wrap(draw, spec["english"], font, width)
        line_height = size + 7
        if len(lines) * line_height <= height:
            break
    else:
        raise AssertionError(f"art label does not fit: {spec['file']}")
    y = label_box[1] + (height - len(lines) * line_height) // 2 + 6
    for line in lines:
        bounds = draw.textbbox((0, 0), line, font=font, stroke_width=1)
        x = label_box[0] + (label_box[2] - label_box[0] - (bounds[2] - bounds[0])) // 2
        ink = tuple(bytes.fromhex(spec["ink"].removeprefix("#"))) + (255,)
        draw.text((x, y), line, font=font, fill=ink)
        y += line_height


def draw_box_text(draw, text, bounds, font_file, maximum, minimum=8, spacing=3,
                  align="left", fill=(35, 35, 35, 255)):
    from PIL import ImageFont

    left, top, right, bottom = bounds
    for size in range(maximum, minimum - 1, -1):
        font = ImageFont.truetype(str(font_file), size)
        lines = wrap(draw, text, font, right - left)
        line_height = size + spacing
        if len(lines) * line_height <= bottom - top:
            break
    else:
        raise AssertionError(f"reference text does not fit: {text}")
    y = top
    for line in lines:
        x = left
        if align == "center":
            width = draw.textbbox((0, 0), line, font=font)[2]
            x += (right - left - width) // 2
        draw.text((x, y), line, font=font, fill=fill)
        y += line_height


def render_reference_page(image, english, font_file, page):
    """Localise the two pasted encyclopedia pages without touching the diary grid."""
    from PIL import Image, ImageDraw, ImageFont

    draw = ImageDraw.Draw(image)
    background = image.getpixel((0, 0))
    parts = english.split("\n")

    if page == "nikki253":
        assert len(parts) == 9
        draw.rectangle((68, 15, 345, 58), fill=background)
        draw_box_text(draw, parts[0], (74, 18, 340, 55), font_file, 18, 12, align="center")
        draw.rectangle((36, 62, 388, 238), fill=background)
        draw_box_text(draw, parts[1], (45, 66, 380, 112), font_file, 19, 13, align="center")
        draw_box_text(draw, parts[2] + " " + parts[3], (44, 119, 380, 232), font_file, 11, 8)
        draw.rectangle((360, 233, 388, 390), fill=background)
        draw.rectangle((42, 242, 183, 283), fill=background)
        draw_box_text(draw, parts[4], (46, 246, 179, 279), font_file, 11, 8, align="center")
        draw.rectangle((221, 347, 303, 378), fill=background)
        draw_box_text(draw, parts[5], (225, 351, 299, 374), font_file, 12, 9, align="center")
        draw.rectangle((32, 347, 141, 416), fill=background)
        draw_box_text(draw, parts[6], (38, 355, 135, 408), font_file, 10, 8, align="center")
        draw.rectangle((136, 426, 204, 472), fill=background)
        draw_box_text(draw, parts[7], (143, 437, 197, 462), font_file, 12, 9, align="center")
        draw.rectangle((138, 510, 388, 559), fill=background)
        draw_box_text(draw, parts[8], (153, 518, 380, 553), font_file, 10, 8, align="center")
        return

    assert page == "nikki254"
    assert len(parts) == 10
    draw.rectangle((495, 15, 775, 58), fill=background)
    draw_box_text(draw, parts[0], (501, 18, 770, 55), font_file, 18, 12, align="center")
    draw.rectangle((780, 62, 814, 313), fill=background)
    draw = ImageDraw.Draw(image)
    draw.rectangle((556, 60, 760, 120), fill=background)
    draw_box_text(draw, parts[2], (562, 65, 754, 115), font_file, 12, 9, align="center")
    draw.rectangle((698, 140, 812, 215), fill=background)
    draw_box_text(draw, parts[3], (700, 150, 780, 207), font_file, 10, 8, align="center")
    draw.rectangle((461, 225, 544, 290), fill=background)
    draw_box_text(draw, parts[4], (465, 229, 540, 254), font_file, 11, 8, align="center")
    draw.rectangle((608, 211, 779, 278), fill=background)
    draw_box_text(draw, parts[5] + "\n" + parts[6], (615, 218, 768, 266), font_file, 10, 8, align="center")
    draw.rectangle((544, 278, 779, 333), fill=background)
    draw_box_text(draw, parts[7], (550, 288, 773, 326), font_file, 10, 8, align="center")
    draw.rectangle((460, 322, 812, 558), fill=background)
    draw_box_text(draw, parts[8] + "\n\n" + parts[9], (468, 329, 771, 551), font_file, 12, 9)
    title_font = ImageFont.truetype(str(font_file), 15)
    title = Image.new("RGBA", (190, 24), (0, 0, 0, 0))
    ImageDraw.Draw(title).text((0, 1), parts[1].upper(), font=title_font,
                              fill=(35, 35, 35, 255))
    image.alpha_composite(title.rotate(90, expand=True), (786, 75))


def render(source, english, font_file, png, art=None):
    from PIL import Image, ImageDraw, ImageFont

    tim2.export_png(source, png)
    image = Image.open(png).convert("RGBA")
    page = source.name.removesuffix(".tm2.gzx")
    if page in {"nikki253", "nikki254"}:
        render_reference_page(image, english, font_file, page)
        image.save(png)
        return
    if art:
        render_art_label(image, art, font_file)
    draw = ImageDraw.Draw(image)
    crop = image.crop(PANEL)
    pixels = getattr(crop, "get_flattened_data", crop.getdata)()
    background = Counter(pixels).most_common(1)[0][0]
    draw.rectangle(PANEL, fill=background)
    for size in (34, 32, 30, 28, 26):
        font = ImageFont.truetype(str(font_file), size)
        lines = wrap(draw, english, font, PANEL[2] - PANEL[0] - 44)
        line_height = size + 12
        if len(lines) * line_height <= PANEL[3] - PANEL[1] - 24:
            break
    else:
        raise AssertionError("English text does not fit the diary panel")
    y = PANEL[1] + 12
    for line in lines:
        draw.text((PANEL[0] + 22, y), line, font=font, fill=(20, 20, 20, 255), stroke_width=1,
                  stroke_fill=(20, 20, 20, 255))
        y += line_height

    # The narrow right-hand form is shared by the diary pages. Keep both clock
    # faces and its blue frame, but replace the baked Japanese field labels.
    small = ImageFont.truetype(str(font_file), 10)
    fields = [
        ((786, 356, 846, 369), (801, 355), "WAKE"),
        ((786, 419, 813, 534), (790, 447), "DAY\n\nWX"),
        ((817, 419, 846, 534), (819, 447), "AUG\n\nDATE"),
        ((786, 537, 846, 550), (805, 536), "BED"),
    ]
    for box, at, label in fields:
        draw.rectangle(box, fill=background)
        draw.multiline_text(at, label, font=small, fill=(20, 20, 20, 255), spacing=7, align="center")
    image.save(png)


def build(args):
    font_file = font_path(args)
    assert font_file.is_file(), f"font not found: {font_file}"
    work = paths.WORK / "images" / "diary"
    work.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader((line for line in stream if not line.startswith("#file")),
                                   fieldnames=("file", "english", "status"), delimiter="\t"))
    with ART_MANIFEST.open(encoding="utf-8", newline="") as stream:
        art_rows = {row["file"]: row for row in csv.DictReader(stream, delimiter="\t")}
    reviewed = [row for row in rows if row["status"] == "reviewed"]
    assert reviewed
    reviewed_files = {row["file"] for row in reviewed}
    assert art_rows.keys() <= reviewed_files
    for row in reviewed:
        rel = Path(row["file"])
        source = paths.USRDIR / rel
        png = work / (rel.name.removesuffix(".tm2.gzx") + ".png")
        output = paths.BUILD / "USRDIR" / rel
        output.parent.mkdir(parents=True, exist_ok=True)
        render(source, row["english"].replace("\\n", "\n"), font_file, png, art_rows.get(row["file"]))
        tim2.import_png(source, png, output)
    print(f"built {len(reviewed)} reviewed English diary page(s); {len(rows) - len(reviewed)} deferred")


if __name__ == "__main__":
    build(sys.argv[1:])
