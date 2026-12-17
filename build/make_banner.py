#!/usr/bin/env python3
"""Generate the README banner for DeckRAM32 Keeper -> docs/banner.png.

A standalone, sleek README header (distinct from the Steam library art in
make_art.py, which is left untouched). Rendered at 2x and downscaled for crisp
antialiasing. Needs Pillow and the Inter font family.
"""
import os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "banner.png")

W, H = 1600, 400
S = 2                                   # supersample factor
INTER = "/usr/share/fonts/opentype/inter/Inter-%s.otf"

# palette
BG0 = (8, 11, 18)
BG1 = (15, 36, 58)
ACC = (46, 160, 255)
ACC2 = (120, 210, 255)
WHITE = (238, 244, 251)
MUTED = (139, 163, 186)


def font(weight, px):
    return ImageFont.truetype(INTER % weight, px * S)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def w_of(d, text, f):
    bb = d.textbbox((0, 0), text, font=f)
    return bb[2] - bb[0]


def chip(px, label="32"):
    """A polished memory-chip emblem, RGBA, square side `px` (final px)."""
    s = px * S
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = int(s * 0.20)
    pin_w = max(4, s // 26)
    pin_l = int(s * 0.075)
    span = s - 2 * m
    for i in range(4):
        off = m + int(span * (i + 0.5) / 4) - pin_w // 2
        for (x0, y0, x1, y1) in [
            (off, m - pin_l, off + pin_w, m),
            (off, s - m, off + pin_w, s - m + pin_l),
            (m - pin_l, off, m, off + pin_w),
            (s - m, off, s - m + pin_l, off + pin_w)]:
            d.rounded_rectangle([x0, y0, x1, y1], radius=pin_w // 2, fill=ACC)
    # body with a soft inner gradient
    body = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    bd = ImageDraw.Draw(body)
    bd.rounded_rectangle([m, m, s - m, s - m], radius=int(s * 0.07),
                         fill=(13, 22, 36, 255), outline=ACC, width=max(3, s // 48))
    img.alpha_composite(body)
    d = ImageDraw.Draw(img)
    f = font("Black", int((s / S) * 0.30))
    bb = d.textbbox((0, 0), label, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((s - tw) / 2 - bb[0], (s - th) / 2 - bb[1]), label, font=f, fill=WHITE)
    return img


def build():
    w, h = W * S, H * S
    # diagonal gradient base
    img = Image.new("RGB", (w, h), BG0)
    px = img.load()
    for y in range(h):
        for band in range(0, w, 8):
            t = (band / w * 0.6 + y / h * 0.7)
            c = lerp(BG0, BG1, min(1.0, t))
            for x in range(band, min(band + 8, w)):
                px[x, y] = c
    img = img.convert("RGBA")

    # soft radial glow, right-of-centre
    glow = Image.new("L", (w, h), 0)
    gd = ImageDraw.Draw(glow)
    cx, cy, r = int(w * 0.80), int(h * 0.30), int(h * 0.75)
    gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=120)
    glow = glow.filter(ImageFilter.GaussianBlur(h * 0.22))
    blue = Image.new("RGBA", (w, h), ACC + (255,))
    img = Image.composite(blue, img, glow.point(lambda v: int(v * 0.30)))

    # faint tech grid
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdd = ImageDraw.Draw(grid)
    step = 54 * S
    for x in range(0, w, step):
        gdd.line([(x, 0), (x, h)], fill=(255, 255, 255, 10), width=1)
    for y in range(0, h, step):
        gdd.line([(0, y), (w, y)], fill=(255, 255, 255, 10), width=1)
    img.alpha_composite(grid)

    d = ImageDraw.Draw(img)
    left = 112 * S

    # accent rule
    d.rounded_rectangle([left, 150 * S, left + 8 * S, 268 * S], radius=4 * S, fill=ACC)

    tx = left + 40 * S
    # wordmark: "DeckRAM" white + "32" accent, one line
    f_title = font("Black", 92)
    base_y = 120 * S
    d.text((tx, base_y), "DeckRAM", font=f_title, fill=WHITE)
    wmark = w_of(d, "DeckRAM", f_title)
    d.text((tx + wmark, base_y), "32", font=f_title, fill=ACC2)

    # subtitle: KEEPER, letter-spaced accent
    f_sub = font("SemiBold", 34)
    kx = tx + 4 * S
    ky = base_y + 118 * S
    for ch in "KEEPER":
        d.text((kx, ky), ch, font=f_sub, fill=ACC)
        kx += w_of(d, ch, f_sub) + 10 * S

    # tagline
    f_tag = font("Medium", 27)
    d.text((tx + 4 * S, ky + 58 * S),
           "Keep the 32 GB RAM mod alive on Steam Deck LCD & OLED",
           font=f_tag, fill=MUTED)

    # right: chip emblem + a 16 -> 32 upgrade cue
    cs = 190
    chip_img = chip(cs, "32")
    cxp = W - cs - 150
    cyp = (H - cs) // 2 - 6
    img.alpha_composite(chip_img, (cxp * S, cyp * S))

    f_cue = font("Bold", 26)
    f_cue_s = font("SemiBold", 26)
    cue_y = (cyp + cs + 20) * S
    seg = [("16", MUTED), ("  GB", MUTED)]
    # center "16 GB -> 32 GB" under the chip
    label_parts = [("16 GB", MUTED, f_cue_s), ("  ->  ", ACC, f_cue),
                   ("32 GB", WHITE, f_cue)]
    total = sum(w_of(d, t, ff) for t, _, ff in label_parts)
    sx = (cxp + cs / 2) * S - total / 2
    for t, col, ff in label_parts:
        d.text((sx, cue_y), t, font=ff, fill=col)
        sx += w_of(d, t, ff)

    out = img.convert("RGB").resize((W, H), Image.LANCZOS)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.save(OUT)
    print("banner written to", OUT, out.size)


if __name__ == "__main__":
    build()
