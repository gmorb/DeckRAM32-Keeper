#!/usr/bin/env python3
"""Generate the GitHub social preview card -> docs/social-preview.png.

1280x640 (GitHub's 2:1 Open Graph size), rendered at 2x and downscaled for crisp
antialiasing. Needs Pillow and the Inter font. Upload under the repo's
Settings -> Social preview (that upload is browser-only; gh can't do it).
"""
import os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "social-preview.png")

W, H = 1280, 640
S = 2
INTER = "/usr/share/fonts/opentype/inter/Inter-%s.otf"

BG0 = (8, 11, 18)
BG1 = (15, 36, 58)
ACC = (46, 160, 255)
ACC2 = (120, 210, 255)
WHITE = (238, 244, 251)
MUTED = (139, 163, 186)
PILL_BG = (24, 48, 72)


def font(weight, px):
    return ImageFont.truetype(INTER % weight, px * S)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def w_of(d, text, f):
    bb = d.textbbox((0, 0), text, font=f)
    return bb[2] - bb[0]


def chip(px, label="32"):
    s = px * S
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = int(s * 0.20)
    pin_w, pin_l = max(4, s // 26), int(s * 0.075)
    span = s - 2 * m
    for i in range(4):
        off = m + int(span * (i + 0.5) / 4) - pin_w // 2
        for (x0, y0, x1, y1) in [
            (off, m - pin_l, off + pin_w, m),
            (off, s - m, off + pin_w, s - m + pin_l),
            (m - pin_l, off, m, off + pin_w),
            (s - m, off, s - m + pin_l, off + pin_w)]:
            d.rounded_rectangle([x0, y0, x1, y1], radius=pin_w // 2, fill=ACC)
    d.rounded_rectangle([m, m, s - m, s - m], radius=int(s * 0.07),
                        fill=(13, 22, 36, 255), outline=ACC, width=max(3, s // 44))
    f = font("Black", int((s / S) * 0.30))
    bb = d.textbbox((0, 0), label, font=f)
    d.text(((s - (bb[2] - bb[0])) / 2 - bb[0], (s - (bb[3] - bb[1])) / 2 - bb[1]),
           label, font=f, fill=WHITE)
    return img


def pill(d, x, y, text, f):
    pad_x, h = 18 * S, 46 * S
    tw = w_of(d, text, f)
    d.rounded_rectangle([x, y, x + tw + pad_x * 2, y + h], radius=h // 2,
                        fill=PILL_BG, outline=(40, 72, 104), width=2)
    bb = d.textbbox((0, 0), text, font=f)
    d.text((x + pad_x, y + (h - (bb[3] - bb[1])) / 2 - bb[1]), text, font=f, fill=ACC2)
    return x + tw + pad_x * 2 + 14 * S


def build():
    w, h = W * S, H * S
    img = Image.new("RGB", (w, h), BG0)
    px = img.load()
    for yy in range(h):
        for band in range(0, w, 8):
            t = band / w * 0.55 + yy / h * 0.75
            c = lerp(BG0, BG1, min(1.0, t))
            for xx in range(band, min(band + 8, w)):
                px[xx, yy] = c
    img = img.convert("RGBA")

    # corner glow, upper right
    glow = Image.new("L", (w, h), 0)
    gd = ImageDraw.Draw(glow)
    cx, cy, r = int(w * 0.82), int(h * 0.26), int(h * 0.85)
    gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=120)
    glow = glow.filter(ImageFilter.GaussianBlur(h * 0.16))
    blue = Image.new("RGBA", (w, h), ACC + (255,))
    img = Image.composite(blue, img, glow.point(lambda v: int(v * 0.26)))

    # grid
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdd = ImageDraw.Draw(grid)
    step = 56 * S
    for x in range(0, w, step):
        gdd.line([(x, 0), (x, h)], fill=(255, 255, 255, 9), width=1)
    for y in range(0, h, step):
        gdd.line([(0, y), (w, y)], fill=(255, 255, 255, 9), width=1)
    img.alpha_composite(grid)

    # border frame
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([14 * S, 14 * S, w - 14 * S, h - 14 * S], radius=22 * S,
                        outline=(42, 74, 104), width=3)

    left = 90 * S

    # chip emblem, upper right in its own column
    cs = 236
    chip_img = chip(cs, "32")
    cxp, cyp = W - cs - 104, 92
    img.alpha_composite(chip_img, (cxp * S, cyp * S))
    # 16 -> 32 cue centred under the chip
    f_cue = font("Bold", 28)
    f_cue_s = font("SemiBold", 28)
    parts = [("16 GB", MUTED, f_cue_s), ("  →  ", ACC, f_cue), ("32 GB", WHITE, f_cue)]
    total = sum(w_of(d, t, ff) for t, _, ff in parts)
    sx = (cxp + cs / 2) * S - total / 2
    cy2 = (cyp + cs + 26) * S
    for t, col, ff in parts:
        d.text((sx, cy2), t, font=ff, fill=col)
        sx += w_of(d, t, ff)

    text_right = cxp * S - 48 * S          # text column must end before the chip

    # kicker
    f_kick = font("SemiBold", 22)
    d.text((left + 4 * S, 94 * S), "STEAM DECK · 32 GB RAM MOD KEEPER",
           font=f_kick, fill=ACC)

    # wordmark
    f_title = font("Black", 112)
    ty = 128 * S
    d.text((left, ty), "DeckRAM", font=f_title, fill=WHITE)
    wmark = w_of(d, "DeckRAM", f_title)
    d.text((left + wmark, ty), "32", font=f_title, fill=ACC2)

    # KEEPER letter-spaced
    f_sub = font("SemiBold", 42)
    kx, ky = left + 6 * S, ty + 144 * S
    for ch in "KEEPER":
        d.text((kx, ky), ch, font=f_sub, fill=MUTED)
        kx += w_of(d, ch, f_sub) + 13 * S

    # tagline (kept within the text column)
    f_tag = font("Medium", 31)
    d.text((left + 4 * S, ky + 82 * S),
           "Restore the 32 GB RAM mod after every SteamOS",
           font=f_tag, fill=WHITE)
    d.text((left + 4 * S, ky + 124 * S),
           "update — signed, verified, with a backup.",
           font=f_tag, fill=MUTED)

    # feature pills, bottom row
    f_pill = font("SemiBold", 23)
    py = h - 176 * S
    x = left + 4 * S
    for t in ("QA-signed only", "Auto backup", "Verify live BIOS", "LCD & OLED"):
        x = pill(d, x, py, t, f_pill)

    # footer url
    f_url = font("Medium", 24)
    d.text((left + 4 * S, h - 76 * S), "github.com/gmorb/DeckRAM32-Keeper",
           font=f_url, fill=(120, 142, 166))

    out = img.convert("RGB").resize((W, H), Image.LANCZOS)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.save(OUT)
    print("social preview written to", OUT, out.size)


if __name__ == "__main__":
    build()
