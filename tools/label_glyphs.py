"""Build the glyph table for Boku 3's font and check the by-eye readings against a system font.

The readings live in translation/font_order.txt (one texture row of 32 glyphs per line). For each kanji
the game tile is compared (blurred, ink box scaled to 24x24, normalised correlation) with every JIS kanji
rendered in several Hiragino weights; a glyph is flagged when another kanji matches clearly better than
the reading. Flags are for checking by eye, not for overriding: the matcher alone is ~80% right.

usage: python3 label_glyphs.py <work/font/font.png> <translation/font_order.txt> <translation/glyphs.tsv>
Output columns: index, char, tile_sha1 (first 12 hex; identifies the tile without shipping it),
score of the reading, best other kanji and its score, flag.
"""
import sys, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

S = 24
FONTS = [f"/System/Library/Fonts/ヒラギノ角ゴシック W{w}.ttc" for w in (3, 4, 5, 6)] + \
        ["/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc"]
FIRST_KANJI = 279          # 一; everything before is symbols, digits, Latin, kana
PUA = {"": "(P", "": "S", "": "3)"}


def norm(a, blur=1.1):
    """Blur, crop to ink, pad to square, resize to SxS, zero-mean unit vector (None if blank)."""
    im = Image.fromarray(np.asarray(a, np.uint8))
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(im, np.float32)
    ys, xs = np.nonzero(a > 40)
    if len(xs) == 0:
        return None
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = a.shape
    m = max(h, w)
    sq = np.zeros((m, m), np.float32)
    sq[(m - h) // 2:(m - h) // 2 + h, (m - w) // 2:(m - w) // 2 + w] = a
    v = np.array(Image.fromarray(sq).resize((S, S), Image.BILINEAR), np.float32).ravel()
    v -= v.mean()
    n = np.linalg.norm(v)
    return v / n if n else None


def jis_kanji():
    out = []
    for hi in list(range(0x88, 0xa0)) + list(range(0xe0, 0xeb)):
        for lo in range(0x40, 0xfd):
            try:
                ch = bytes([hi, lo]).decode("shift_jis")
            except UnicodeDecodeError:
                continue
            if len(ch) == 1 and int.from_bytes(bytes([hi, lo]), "big") >= 0x889f:
                out.append(ch)
    return out


def level2(ch):
    return int.from_bytes(ch.encode("shift_jis"), "big") > 0x9872


def read_order(path):
    chars = {}
    for line in open(path, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        start, row = line.rstrip("\n").split("\t")
        for k, ch in enumerate(row):
            chars[int(start) + k] = PUA.get(ch, ch)
    return chars


def render(ch, font):
    im = Image.new("L", (48, 48), 0)
    ImageDraw.Draw(im).text((4, 4), ch, fill=255, font=font)
    return np.asarray(im)


def demo():
    assert norm(np.zeros((32, 32))) is None
    v = norm(np.pad(np.full((6, 4), 255), 8))
    assert abs(np.linalg.norm(v) - 1) < 1e-5
    assert "一" in jis_kanji() and "あ" not in jis_kanji()
    assert not level2("一") and level2("弌")


if __name__ == "__main__":
    demo()
    font_png, order_txt, out = sys.argv[1:4]
    img = np.array(Image.open(font_png))
    tiles = img[:, :1024].reshape(64, 32, 32, 32).swapaxes(1, 2).reshape(-1, 32, 32)
    chars = read_order(order_txt)
    n = max(chars) + 1
    assert sorted(chars) == list(range(n)), "gaps in font_order.txt"
    assert all(tiles[i].any() for i in range(1, n)) and not tiles[n:2048].any(), "glyph count mismatch"

    cand = jis_kanji()
    refs, ref_ch = [], []
    for fp in FONTS:
        f = ImageFont.truetype(fp, 36)
        for ch in cand:
            v = norm(render(ch, f), 1.1 * 1.4)
            if v is not None:
                refs.append(v); ref_ch.append(ch)
    R = np.stack(refs)
    ref_ch = np.array(ref_ch)
    pen = np.array([0.06 if level2(c) else 0.0 for c in ref_ch])

    flagged = 0
    with open(out, "w", encoding="utf-8") as fo:
        fo.write("index\tchar\ttile_sha1\tscore\tbest_other\tbest_other_score\tflag\n")
        for i in range(n):
            ch = chars[i]
            h = hashlib.sha1(tiles[i].tobytes()).hexdigest()[:12]
            score, other, oscore, flag = "", "", "", ""
            v = norm(tiles[i])
            if i >= FIRST_KANJI and v is not None and ch in cand:
                s = R @ v - pen
                mine = s[ref_ch == ch].max()
                others = s.copy(); others[ref_ch == ch] = -9
                k = int(np.argmax(others))
                score, other, oscore = f"{mine:.3f}", ref_ch[k], f"{others[k]:.3f}"
                if others[k] > mine + 0.03:
                    flag = "CHECK"; flagged += 1
            fo.write(f"{i}\t{ch}\t{h}\t{score}\t{other}\t{oscore}\t{flag}\n")
    print(f"{n} glyphs written to {out}; {flagged} kanji flagged for checking")
