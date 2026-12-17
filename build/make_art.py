#!/usr/bin/env python3
"""Generate Steam library artwork for DeckRAM32 Keeper.
Outputs into the directory given as argv[1] (default: ./art):
  capsule.png  600x900   vertical library capsule  ({appid}p.png)
  hero.png     1920x620  hero banner               ({appid}_hero.png)
  logo.png     transparent logo                    ({appid}_logo.png)
  header.png   920x430   horizontal capsule        ({appid}.png)
  icon.png     256x256   icon                       ({appid}_icon.png)
  icon.ico     multi-res icon (16..256)             (for hosts that prefer .ico)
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


def fit_font(d, text, max_w, start_sz, bold=True, floor=20):
    """Largest font (<= start_sz) whose rendered width fits in max_w."""
    sz = start_sz
    while sz > floor:
        f = font(sz, bold)
        bb = d.textbbox((0, 0), text, font=f)
        if (bb[2] - bb[0]) <= max_w:
            return f, sz
        sz -= 2
    return font(floor, bold), floor


def text_w(d, text, f):
    bb = d.textbbox((0, 0), text, font=f)
    return bb[2] - bb[0]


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
    # Chip sits in its own column on the right; the text block gets the rest.
    cs = 190
    chip_x = W - cs - 60                       # left edge of the chip
    img.alpha_composite(chip(cs, "32"), (chip_x, (H - cs) // 2))

    left = 86                                  # text starts here (clear of accent bar)
    gap = 48                                   # clear space between text and chip
    avail = chip_x - left - gap                # width the title may occupy
    fb, big_sz = fit_font(d, "DeckRAM32", avail, 92)
    fs = font(max(28, int(big_sz * 0.5)))
    ft = font(max(20, int(big_sz * 0.30)))

    # Vertically center the three stacked lines as a block.
    lh_big = d.textbbox((0, 0), "DeckRAM32", font=fb)
    lh_sub = d.textbbox((0, 0), "KEEPER", font=fs)
    lh_tag = d.textbbox((0, 0), "32GB RAM mod keeper", font=ft)
    h_big = lh_big[3] - lh_big[1]
    h_sub = lh_sub[3] - lh_sub[1]
    h_tag = lh_tag[3] - lh_tag[1]
    gap1, gap2 = 14, 16
    block_h = h_big + gap1 + h_sub + gap2 + h_tag
    y = (H - block_h) // 2

    d.text((left, y - lh_big[1]), "DeckRAM32", font=fb, fill=FG)
    y += h_big + gap1
    d.text((left, y - lh_sub[1]), "KEEPER", font=fs, fill=ACC_INK)
    y += h_sub + gap2
    d.text((left, y - lh_tag[1]), "32GB RAM mod keeper", font=ft, fill=MUTED)
    # accent bar spans the title+subtitle height
    bar_top = (H - block_h) // 2
    bar_bot = bar_top + h_big + gap1 + h_sub
    d.rounded_rectangle([left - 16, bar_top, left - 11, bar_bot], radius=3, fill=ACC)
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
    """App / Steam-shortcut icon. Rendered at 256 but must stay legible at the
    ~16-24 px the Steam library list shows, so it is deliberately simple: a bold
    rounded tile with a big high-contrast "32" and only a hint of chip pins -
    thin pins and a fine outline turn to mush when scaled down."""
    S = 256
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # solid blue tile (reads as a colored square even at 16 px)
    d.rounded_rectangle([4, 4, S - 4, S - 4], radius=52, fill=(17, 40, 62, 255))
    d.rounded_rectangle([4, 4, S - 4, S - 4], radius=52, outline=ACC, width=8)
    # short, chunky chip pins (survive downscaling better than thin ones)
    pw, plen = 20, 20
    for i in range(3):
        off = 78 + i * 52
        d.rounded_rectangle([off, 20, off + pw, 20 + plen], radius=4, fill=ACC)
        d.rounded_rectangle([off, S - 20 - plen, off + pw, S - 20], radius=4, fill=ACC)
        d.rounded_rectangle([20, off, 20 + plen, off + pw], radius=4, fill=ACC)
        d.rounded_rectangle([S - 20 - plen, off, S - 20, off + pw], radius=4, fill=ACC)
    # big "32" fills the tile - the one thing that must read at small sizes
    f, _ = fit_font(d, "32", int(S * 0.56), int(S * 0.6))
    bb = d.textbbox((0, 0), "32", font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((S - tw) / 2 - bb[0], (S - th) / 2 - bb[1]), "32", fill=(255, 255, 255, 255), font=f)
    img.save(os.path.join(OUT, "icon.png"))
    # also emit a multi-resolution .ico for hosts / Steam builds that prefer it
    try:
        img.save(os.path.join(OUT, "icon.ico"),
                 sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    except Exception:
        pass


make_capsule(); make_hero(); make_header(); make_logo(); make_icon()
print("art written to", OUT, "->", sorted(os.listdir(OUT)))
