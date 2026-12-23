"""Generate the app icon (sabre through newspapers over a bold "S") as PNG + multi-size Windows .ico.

    .venv/Scripts/python tools/make_icon.py

Same family as the other Sablja apps: gradient rounded tile, white S, a curved sabre crossing it.
Here the sabre skewers two newspapers instead of kebab pieces. Sizes <= 48 px get a simplified drawing.
Requires Pillow (dev-only).
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
FONT = Path(r"C:\Windows\Fonts\seguibl.ttf")  # Segoe UI Black

TOP, BOTTOM = (226, 74, 66), (112, 18, 40)      # red -> deep crimson
GOLD, GOLD_DARK = (255, 200, 61), (214, 146, 18)
STEEL, STEEL_DARK = (246, 247, 250), (196, 202, 212)
GRIP = (40, 32, 36)
INK, INK_LIGHT = (28, 44, 84), (160, 170, 192)
ACCENT = (214, 58, 56)


def _gradient(size: int) -> Image.Image:
    g = Image.linear_gradient("L").resize((size * 2, size * 2)).rotate(45, resample=Image.BICUBIC)
    g = g.crop((size // 2, size // 2, size // 2 + size, size // 2 + size))
    return Image.composite(Image.new("RGB", (size, size), BOTTOM), Image.new("RGB", (size, size), TOP), g)


def _sabre(S: int, simple: bool) -> Image.Image:
    k = S / 1024
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = 512, 512

    def P(x, y):
        return ((cx + x) * k, (cy + y) * k)

    tip, guard = -400, 190
    half = 24 if simple else 16

    def curve(x):
        t = (guard - x) / (guard - tip)
        return -38 * t * t
    xs = list(range(tip + 50, guard + 1, 10))
    top = [P(x, curve(x) - half) for x in xs]
    bottom = [P(x, curve(x) + half) for x in reversed(xs)]
    tip_pt = P(tip, curve(tip) - half * 0.4)
    d.polygon([tip_pt, *top, *bottom], fill=STEEL)
    d.polygon([tip_pt, *[P(x, curve(x)) for x in xs], *bottom], fill=STEEL_DARK)
    gw, gh = (30, 82) if simple else (26, 74)
    d.rounded_rectangle([P(guard, -gh), P(guard + gw, gh)], radius=10 * k, fill=GOLD)
    grip_end = guard + gw + (95 if simple else 110)
    gr = 26 if simple else 20
    d.rounded_rectangle([P(guard + gw - 2, -gr), P(grip_end, gr)], radius=6 * k, fill=GRIP)
    if not simple:
        for bx in range(guard + gw + 22, grip_end - 10, 30):
            d.line([P(bx - 8, -gr + 2), P(bx + 8, gr - 2)], fill=GOLD_DARK, width=int(6 * k))
    pr = 28 if simple else 22
    d.ellipse([P(grip_end - 4, -pr), P(grip_end - 4 + 2 * pr, pr)], fill=GOLD)
    p0, p1, p2 = (guard + gw / 2, gh - 6), ((guard + grip_end) / 2 + 10, gh + 70), (grip_end + pr - 6, pr - 4)
    pts = [P((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / 30 for i in range(31))]
    d.line(pts, fill=GOLD, width=int((24 if simple else 18) * k), joint="curve")
    return layer.rotate(45, resample=Image.BICUBIC, center=(cx * k, cy * k))


def _sheet(S: int, simple: bool, angle: float) -> Image.Image:
    """A newspaper front page (masthead, picture, columns), tilted by `angle`."""
    k = S / 1024
    w, h = (200, 245) if simple else (182, 228)
    pad = 40
    im = Image.new("RGBA", (int((w + 2 * pad) * k), int((h + 2 * pad) * k)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    X = lambda v: (pad + v) * k

    def bar(x0, y0, x1, y1, fill, r=4):
        d.rounded_rectangle([X(x0), X(y0), X(x1), X(y1)], radius=r * k, fill=fill)

    d.rounded_rectangle([X(0), X(0), X(w), X(h)], radius=12 * k, fill=(255, 253, 248, 255), outline=INK, width=max(1, int(7 * k)))
    bar(16, 18, w - 16, 58 if simple else 48, INK)                       # masthead
    if simple:
        bar(16, 78, w - 16, 150, ACCENT)
        bar(16, 172, w - 16, 192, INK_LIGHT)
        bar(16, 206, w - 60, 226, INK_LIGHT)
        return im.rotate(angle, resample=Image.BICUBIC, expand=True)
    bar(16, 58, w - 16, 63, ACCENT, 2)
    bar(16, 76, 92, 134, ACCENT)                                         # picture
    d.polygon([(X(22), X(130)), (X(46), X(96)), (X(62), X(114)), (X(72), X(104)), (X(86), X(130))], fill=(255, 214, 204))
    for y in (78, 94, 110, 126):
        bar(102, y, w - 16 - (18 if y == 126 else 0), y + 8, INK_LIGHT)
    mid = w / 2
    for i, y in enumerate((148, 164, 180, 196)):
        bar(16, y, mid - 6 - (16 if i == 3 else 0), y + 8, INK_LIGHT)
        bar(mid + 6, y, w - 16 - (22 if i == 3 else 0), y + 8, INK_LIGHT)
    return im.rotate(angle, resample=Image.BICUBIC, expand=True)


def render(size: int, full: bool = False) -> Image.Image:
    """full: the gradient to the edges and the drawing smaller, for Android, which cuts its own shape (often a circle)."""
    simple = size <= 48
    S = max(size * 4, 1024)
    k = S / 1024
    margin, radius = (0, 0) if full else (24, 210) if simple else (56, 230)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([margin * k, margin * k, S - margin * k, S - margin * k],
                                           radius=radius * k, fill=255)
    if not full:
        img.paste(_gradient(S), (0, 0), mask)

    font = ImageFont.truetype(str(FONT), int((860 if simple else 760) * k))
    pos = (S / 2, S / 2 + (0 if simple else 10 * k))
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pos[0], pos[1] + 14 * k), "S", font=font, anchor="mm", fill=(60, 0, 12, 110))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12 * k)))
    ImageDraw.Draw(img).text(pos, "S", font=font, anchor="mm", fill=(255, 255, 255, 255))

    sabre = _sabre(S, simple)
    layers = [sabre]
    c45 = math.cos(math.radians(45))

    def along(x):  # point on the blade axis (local x) after the 45 degree rotation
        return ((512 + x * c45) * k, (512 - x * c45) * k)
    placements = [(-120, -7)] if simple else [(-215, 9), (-55, -8)]
    sheets = []
    for x, ang in placements:
        sh_img = _sheet(S, simple, ang)
        px, py = along(x)
        sheets.append((sh_img, (int(px - sh_img.width / 2), int(py - sh_img.height / 2))))
    # shadow for everything on the sabre, then sabre, then sheets (they hide the blade like threaded pages)
    shadow_src = sabre.copy()
    for s_img, p in sheets:
        shadow_src.alpha_composite(s_img, p)
    shadow = Image.new("RGBA", (S, S), (50, 0, 10, 0))
    shadow.putalpha(shadow_src.getchannel("A").point(lambda a: a * 0.45))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(10 * k)), (int(8 * k), int(14 * k)))
    img.alpha_composite(sabre)
    for s_img, p in sheets:
        img.alpha_composite(s_img, p)
    img.putalpha(Image.composite(img.getchannel("A"), Image.new("L", (S, S), 0), mask))
    if full:
        art, img = img.resize((int(S * 0.78),) * 2, Image.LANCZOS), _gradient(S).convert("RGBA")
        img.alpha_composite(art, ((S - art.width) // 2,) * 2)
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    big = render(1024)
    big.save(OUT / "icon.png")
    render(128).save(OUT / "logo.png")
    render(1024, full=True).save(OUT / "icon_android.png")
    big.save(OUT / "splash_android.png")
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = {s: render(s) for s in sizes}
    frames[256].save(OUT / "icon.ico", sizes=[(s, s) for s in sizes], append_images=[frames[s] for s in sizes if s != 256])
    sheet = Image.new("RGBA", (1024 + 40 + 256 + 20, 1024), (255, 255, 255, 255))
    sheet.alpha_composite(big, (0, 0))
    y = 20
    for s in (256, 64, 48, 32, 24, 16):
        sheet.alpha_composite(frames[s], (1064, y))
        y += s + 20
    sheet.save(ROOT / "tools" / "icon_preview.png")
    print("wrote", ", ".join(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
