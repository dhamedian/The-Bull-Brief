"""
Builds the profile picture and banner for the Bull Brief's own social accounts
(Bluesky first). Same look as og-image.png.

    python scripts/make_social_images.py
    -> assets/brand/avatar.png  (1000x1000, shown as a circle)
    -> assets/brand/banner.png  (3000x1000, Bluesky's banner size)
"""
import os
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "brand")
BG, BG2 = (6, 9, 18), (11, 15, 30)
ACCENT, TEXT, MUTED = (0, 229, 160), (240, 244, 255), (140, 150, 175)


def font(names, size):
    for name in names:
        for d in [r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "/System/Library/Fonts"]:
            p = os.path.join(d, name)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


BOLD = ["segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"]
REG = ["segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf"]
MONO = ["consola.ttf", "DejaVuSansMono.ttf", "Menlo.ttc"]


def background(w, h, glow_xy, glow_r):
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(BG[i] + (BG2[i] - BG[i]) * t) for i in range(3)))
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gx, gy = glow_xy
    for r in range(glow_r, 0, -6):
        a = int(46 * (1 - r / glow_r))
        gd.ellipse([gx - r, gy - r, gx + r, gy + r], fill=(0, a, int(a * 0.7)))
    return ImageChops.lighter(img, glow)


def centered(d, y, text, f, fill, w):
    d.text(((w - d.textlength(text, font=f)) / 2, y), text, font=f, fill=fill)


def avatar():
    S = 1000
    img = background(S, S, (S // 2, S // 2), 520)
    d = ImageDraw.Draw(img)
    # Everything inside the middle ~70% so the circle crop never clips it.
    # anchor "mm" = the text's visual middle sits exactly on the given point
    d.text((S / 2, 315), "THE", font=font(MONO, 64), fill=ACCENT, anchor="mm")
    d.text((S / 2, 490), "Bull", font=font(BOLD, 250), fill=ACCENT, anchor="mm")
    d.line([(400, 640), (600, 640)], fill=ACCENT, width=6)
    d.text((S / 2, 705), "BRIEF", font=font(MONO, 64), fill=TEXT, anchor="mm")
    return img


def banner():
    W, H = 3000, 1000
    img = background(W, H, (W - 500, 100), 900)
    d = ImageDraw.Draw(img)
    x = 1050  # right of where Bluesky overlaps the avatar (bottom-left)
    d.line([(x, 250), (x + 80, 250)], fill=ACCENT, width=5)
    d.text((x + 110, 222), "DAILY FINANCE BRIEF · AUTOMATED FEED", font=font(MONO, 46), fill=ACCENT)
    title = font(BOLD, 190)
    d.text((x, 300), "The ", font=title, fill=TEXT)
    w1 = d.textlength("The ", font=title)
    d.text((x + w1, 300), "Bull", font=title, fill=ACCENT)
    w2 = d.textlength("Bull ", font=title)
    d.text((x + w1 + w2, 300), "Brief", font=title, fill=TEXT)
    d.text((x, 560), "The financial world, explained for high schoolers.", font=font(REG, 70), fill=TEXT)
    d.text((x, 660), "Real headlines · plain English · free every weekday", font=font(REG, 54), fill=MUTED)
    return img


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, im in (("avatar.png", avatar()), ("banner.png", banner())):
        path = os.path.join(OUT, name)
        im.save(path, optimize=True)
        print(f"wrote {path} ({os.path.getsize(path) // 1024} KB)")
