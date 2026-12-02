"""
Builds og-image.png (1200x630), the preview picture shown when a Bull Brief link
is shared on iMessage, Discord, X, LinkedIn, Reddit, etc.

Run once by hand after changing the branding:  python scripts/make_og_image.py
Needs Pillow (pip install pillow). Uses system fonts; falls back to Pillow's default.
"""
import os
from PIL import Image, ImageChops, ImageDraw, ImageFont

W, H = 1200, 630
BG, BG2 = (6, 9, 18), (11, 15, 30)
ACCENT, TEXT, MUTED = (0, 229, 160), (240, 244, 255), (140, 150, 175)
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "og-image.png")


def font(names, size):
    dirs = [r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "/System/Library/Fonts"]
    for name in names:
        for d in dirs:
            path = os.path.join(d, name)
            if os.path.exists(path):
                return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


BOLD = ["segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"]
REG = ["segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf"]
MONO = ["consola.ttf", "DejaVuSansMono.ttf", "Menlo.ttc"]

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

# Soft diagonal gradient + accent glow, matching the site's dark fintech look.
for y in range(H):
    t = y / H
    d.line([(0, y), (W, y)], fill=tuple(int(BG[i] + (BG2[i] - BG[i]) * t) for i in range(3)))
glow = Image.new("RGB", (W, H), (0, 0, 0))
gd = ImageDraw.Draw(glow)
for r in range(420, 0, -6):  # concentric circles = cheap radial glow, top right
    a = int(38 * (1 - r / 420))
    gd.ellipse([W - 260 - r, -120 - r, W - 260 + r, -120 + r], fill=(0, a, int(a * 0.7)))
img = ImageChops.lighter(img, glow)
d = ImageDraw.Draw(img)

x = 90
d.line([(x, 150), (x + 48, 150)], fill=ACCENT, width=3)
d.text((x + 64, 136), "DAILY FINANCE BRIEF", font=font(MONO, 26), fill=ACCENT)

title = font(BOLD, 104)
d.text((x, 190), "The ", font=title, fill=TEXT)
w_the = d.textlength("The ", font=title)
d.text((x + w_the, 190), "Bull", font=title, fill=ACCENT)
w_bull = d.textlength("Bull ", font=title)
d.text((x + w_the + w_bull, 190), "Brief", font=title, fill=TEXT)

d.text((x, 340), "The financial world, explained for high schoolers.", font=font(REG, 40), fill=TEXT)
d.text((x, 400), "Real headlines, plain English, a word of the day and a quiz.", font=font(REG, 30), fill=MUTED)

pill = font(MONO, 24)
px = x
for label in ["FREE", "EVERY SCHOOL MORNING", "5-MIN READ"]:
    tw = d.textlength(label, font=pill)
    d.rounded_rectangle([px, 490, px + tw + 40, 540], radius=25, outline=ACCENT, width=2)
    d.text((px + 20, 500), label, font=pill, fill=ACCENT)
    px += tw + 60

img.save(OUT, optimize=True)
print(f"wrote {OUT} ({os.path.getsize(OUT) // 1024} KB)")
