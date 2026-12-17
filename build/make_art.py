#!/usr/bin/env python3
"""Generate Steam library artwork for DeckRAM32 Keeper.
Outputs into the directory given as argv[1] (default: ./art):
  capsule.png  600x900   vertical library capsule  ({appid}p.png)
  hero.png     1920x620  hero banner               ({appid}_hero.png)
  logo.png     transparent logo                    ({appid}_logo.png)
  header.png   920x430   horizontal capsule        ({appid}.png)
  icon.png     256x256   icon                       ({appid}_icon.png)
"""
import os, sys, math
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else "art"
os.makedirs(OUT, exist_ok=True)

BG0 = (10, 13, 19)      # #0a0d13
BG1 = (17, 40, 62)      # deep steam blue
ACC = (26, 159, 255)    # #1a9fff
ACC_INK = (207, 232, 255)
OK = (91, 200, 138)
FG = (232, 238, 246)
MUTED = (147, 162, 182)

FONTDIR = "/usr/share/fonts/truetype/dejavu"


def font(sz, bold=True):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for p in (os.path.join(FONTDIR, name), name):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            continue
    return ImageFont.load_default()


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient(w, h, top, bottom, diagonal=False):
    img = Image.new("RGB", (w, h), top)
    px = img.load()
    for y in range(h):
        for x in range(0, w, 1 if w <= 1 else 1):
            pass
    # row-based gradient (fast enough at these sizes via per-row fill)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=lerp(top, bottom, t))
    if diagonal:
        # add a soft diagonal glow from top-left
        glow = Image.new("L", (w, h), 0)
        gd = ImageDraw.Draw(glow)
        gd.ellipse([-w * 0.3, -h * 0.6, w * 0.7, h * 0.9], fill=70)
        glow = glow.resize((w, h))
        blue = Image.new("RGB", (w, h), ACC)
        img = Image.composite(blue, img, glow.point(lambda v: int(v * 0.35)))
    return img


def draw_grid(d, w, h, step=40, color=(255, 255, 255), alpha=10):
    # subtle tech grid overlay drawn faintly
    c = tuple(color) + (alpha,)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for x in range(0, w, step):
        od.line([(x, 0), (x, h)], fill=c, width=1)
    for y in range(0, h, step):
        od.line([(0, y), (w, y)], fill=c, width=1)
    return overlay


def chip(size, label="32", pin=True):
    """Return an RGBA chip glyph of given square size."""
    S = size
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = int(S * 0.22)
    # pins
    if pin:
        pw = max(3, S // 36)
        plen = int(S * 0.07)
        n = 4
        span = S - 2 * m
        for i in range(n):
            off = m + int(span * (i + 0.5) / n) - pw // 2
            d.rectangle([off, m - plen, off + pw, m], fill=ACC)
            d.rectangle([off, S - m, off + pw, S - m + plen], fill=ACC)
            d.rectangle([m - plen, off, m, off + pw], fill=ACC)
            d.rectangle([S - m, off, S - m + plen, off + pw], fill=ACC)
    # body
    d.rounded_rectangle([m, m, S - m, S - m], radius=int(S * 0.06),
                        fill=(11, 15, 22, 255), outline=ACC, width=max(3, S // 60))
    # label
    f = font(int((S - 2 * m) * 0.5))
    bb = d.textbbox((0, 0), label, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((S - tw) / 2 - bb[0], (S - th) / 2 - bb[1]), label, fill=ACC_INK, font=f)
    return img


def title_block(d, x, y, big="DeckRAM32", small="KEEPER", big_sz=120, gap=6,
                anchor_left=True, color=FG, acc=ACC):
    fb = font(big_sz)
    fs = font(int(big_sz * 0.52))
    d.text((x, y), big, font=fb, fill=color)
    bb = d.textbbox((x, y), big, font=fb)
    d.text((x, bb[3] + gap), small, font=fs, fill=acc)
    return bb


# ---------- capsule (vertical 600x900) ----------
def make_capsule():
    W, H = 600, 900
    img = gradient(W, H, BG1, BG0).convert("RGBA")
    img.alpha_composite(draw_grid(None, W, H, 48))
    d = ImageDraw.Draw(img)
    cs = 300
    ch = chip(cs, "32")
    img.alpha_composite(ch, ((W - cs) // 2, 120))
    # title centered
    fb = font(76); fs = font(40); ft = font(28)
    for text, f, col, yy in [("DeckRAM32", fb, FG, 500),
                             ("KEEPER", fs, ACC_INK, 590),
                             ("32GB RAM mod", ft, MUTED, 660)]:
        bb = d.textbbox((0, 0), text, font=f)
        d.text(((W - (bb[2] - bb[0])) / 2 - bb[0], yy), text, font=f, fill=col)
    # accent bar
    d.rounded_rectangle([W // 2 - 70, 470, W // 2 + 70, 476], radius=3, fill=ACC)
    # footer chip-safe note
    bb = d.textbbox((0, 0), "Steam Deck LCD", font=ft)
    d.text(((W - (bb[2] - bb[0])) / 2 - bb[0], 760), "Steam Deck LCD", font=ft, fill=(95, 112, 132))
    img.convert("RGB").save(os.path.join(OUT, "capsule.png"))


# ---------- hero (1920x620) ----------
def make_hero():
    # Backdrop ONLY. Steam overlays the logo (default bottom-left) on top of the
    # hero, so baking title text here causes double-text overlap. Keep the left
    # and bottom clear for the logo; put the motif on the right.
    W, H = 1920, 620
    img = gradient(W, H, BG1, BG0, diagonal=True).convert("RGBA")
    img.alpha_composite(draw_grid(None, W, H, 64))
    # large faint "32" watermark behind the chip, on the right
    wm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm)
    fwm = font(460)
    bb = wd.textbbox((0, 0), "32", font=fwm)
    wd.text((W - (bb[2] - bb[0]) - 120, (H - (bb[3] - bb[1])) // 2 - bb[1],),
            "32", font=fwm, fill=(26, 159, 255, 28))
    img.alpha_composite(wm)
    # crisp chip on the right third
    cs = 360
    img.alpha_composite(chip(cs, "32"), (W - cs - 220, (H - cs) // 2))
    img.convert("RGB").save(os.path.join(OUT, "hero.png"))


# ---------- header (920x430) ----------
def make_header():
    W, H = 920, 430
    img = gradient(W, H, BG1, BG0, diagonal=True).convert("RGBA")
    img.alpha_composite(draw_grid(None, W, H, 48))
    d = ImageDraw.Draw(img)
    cs = 250
    img.alpha_composite(chip(cs, "32"), (W - cs - 70, (H - cs) // 2))
    fb = font(92); fs = font(46); ft = font(28)
    d.text((70, 120), "DeckRAM32", font=fb, fill=FG)
    d.text((74, 220), "KEEPER", font=fs, fill=ACC_INK)
    d.text((76, 285), "32GB RAM mod keeper", font=ft, fill=MUTED)
    d.rounded_rectangle([72, 110, 77, 270], radius=3, fill=ACC)
    img.convert("RGB").save(os.path.join(OUT, "header.png"))


# ---------- logo (transparent) ----------
def make_logo():
    W, H = 900, 340
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    img.alpha_composite(chip(150, "32"), (0, 40))
    fb = font(96); fs = font(52)
    d.text((180, 70), "DeckRAM32", font=fb, fill=(255, 255, 255))
    d.text((184, 180), "KEEPER", font=fs, fill=ACC_INK)
    img.save(os.path.join(OUT, "logo.png"))


# ---------- icon ----------
def make_icon():
    S = 256
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 6, S - 6, S - 6], radius=44, fill=(16, 26, 40, 255),
                        outline=(36, 64, 88, 255), width=3)
    img.alpha_composite(chip(180, "32"), ((S - 180) // 2, (S - 180) // 2))
    img.save(os.path.join(OUT, "icon.png"))


make_capsule(); make_hero(); make_header(); make_logo(); make_icon()
print("art written to", OUT, "->", sorted(os.listdir(OUT)))
