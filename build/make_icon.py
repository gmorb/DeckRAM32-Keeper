#!/usr/bin/env python3
"""Generate a simple Steam-Deck-themed icon for DeckRAM32 Keeper."""
import sys
OUT = sys.argv[1] if len(sys.argv) > 1 else "deckram32.png"
S = 256
try:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # rounded dark panel
    d.rounded_rectangle([8, 8, S - 8, S - 8], radius=44, fill=(16, 26, 40, 255),
                        outline=(36, 64, 88, 255), width=3)
    # chip body
    d.rounded_rectangle([66, 66, S - 66, S - 66], radius=16, fill=(11, 15, 22, 255),
                        outline=(26, 159, 255, 255), width=4)
    # chip pins
    for i in range(4):
        x = 86 + i * 28
        d.rectangle([x, 44, x + 10, 66], fill=(26, 159, 255, 255))
        d.rectangle([x, S - 66, x + 10, S - 44], fill=(26, 159, 255, 255))
        d.rectangle([44, 86 + i * 28, 66, 96 + i * 28], fill=(26, 159, 255, 255))
        d.rectangle([S - 66, 86 + i * 28, S - 44, 96 + i * 28], fill=(26, 159, 255, 255))
    # "32"
    txt = "32"
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 72)
    except Exception:
        try:
            font = ImageFont.truetype("DejaVuSans-Bold.ttf", 72)
        except Exception:
            font = ImageFont.load_default()
    bb = d.textbbox((0, 0), txt, font=font)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((S - w) / 2 - bb[0], (S - h) / 2 - bb[1]), txt, fill=(207, 232, 255, 255), font=font)
    img.save(OUT)
    print("icon via PIL ->", OUT)
except Exception as e:
    # Fallback: write a minimal valid solid PNG with cairo
    try:
        import cairocffi as cairo
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
        cr = cairo.Context(surf)
        cr.set_source_rgba(0.06, 0.1, 0.16, 1); cr.paint()
        cr.set_source_rgba(0.1, 0.62, 1, 1)
        cr.rectangle(66, 66, S - 132, S - 132); cr.set_line_width(6); cr.stroke()
        surf.write_to_png(OUT)
        print("icon via cairo ->", OUT)
    except Exception as e2:
        print("icon generation failed:", e, e2); sys.exit(1)
