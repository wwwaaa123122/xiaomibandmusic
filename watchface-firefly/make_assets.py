#!/usr/bin/env python3
"""Generate the Firefly (流萤) watchface background and preview assets.

Outputs:
  assets/firefly_render.png  - resized transparent official art used in the background
  assets/background.png      - 336x480 opaque watchface background (Firefly + glass cards + icons)
  assets/preview.png         - 336x480 preview with sample time/date/steps/calories

The official Firefly splash art is not redistributed here; pass --art /path/to/zero_4205841.png
if you have the source, otherwise the committed assets/firefly_render.png is reused.
"""
from __future__ import annotations

import argparse
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H = 336, 480
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"


def lerp(a, b, t):
    return int(round(a + (b - a) * t))


def vgrad(size, stops):
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        c = stops[-1][1]
        for i in range(len(stops) - 1):
            y0, c0 = stops[i]
            y1, c1 = stops[i + 1]
            if y0 <= y <= y1:
                t = (y - y0) / (y1 - y0) if y1 > y0 else 0
                c = tuple(lerp(c0[k], c1[k], t) for k in range(3))
                break
        for x in range(w):
            px[x, y] = c
    return img


def radial_glow(size, center, radius, color, max_alpha):
    w, h = size
    sw, sh = w // 2, h // 2
    g = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    px = g.load()
    cx, cy = center[0] / 2, center[1] / 2
    r = radius / 2
    for y in range(sh):
        for x in range(sw):
            d = math.hypot(x - cx, y - cy)
            if d < r:
                t = 1 - d / r
                a = int(max_alpha * (t ** 2))
                px[x, y] = (color[0], color[1], color[2], a)
    g = g.resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(8))
    return g


def rounded_card(base, box, radius, fill, border, width=2, glow_color=None):
    x0, y0, x1, y1 = box
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if glow_color:
        gl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gl)
        gd.rounded_rectangle(box, radius=radius, outline=glow_color, width=width + 2)
        gl = gl.filter(ImageFilter.GaussianBlur(5))
        base.alpha_composite(gl)
    d.rounded_rectangle(box, radius=radius, fill=fill, outline=border, width=width)
    d.rounded_rectangle((x0 + 8, y0 + 3, x1 - 8, y0 + 6), radius=3, fill=(255, 255, 255, 18))
    base.alpha_composite(layer)


def bezier(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
        y = mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
        out.append((x, y))
    return out


def draw_icon_running(size=160):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 100.0

    def pt(x, y):
        return (x * s, y * s)

    col = (150, 245, 255, 255)
    col2 = (255, 211, 107, 255)
    w = int(8 * s)
    for (x0, y0, x1, y1, c) in [
        (10, 42, 26, 42, (150, 245, 255, 120)),
        (6, 54, 22, 54, (150, 245, 255, 90)),
        (14, 66, 26, 66, (150, 245, 255, 70)),
    ]:
        d.line([pt(x0, y0), pt(x1, y1)], fill=c, width=int(4 * s))
    hx, hy, r = 62, 19, 9
    d.ellipse((pt(hx - r, hy - r), pt(hx + r, hy + r)), fill=col)
    d.line([pt(57, 31), pt(45, 56)], fill=col, width=w)
    d.line([pt(55, 36), pt(74, 44), pt(82, 38)], fill=col, width=w, joint="curve")
    d.line([pt(53, 38), pt(35, 48), pt(26, 44)], fill=col, width=w, joint="curve")
    d.line([pt(45, 56), pt(63, 68), pt(72, 86)], fill=col, width=w, joint="curve")
    d.line([pt(45, 56), pt(32, 72), pt(18, 78)], fill=col2, width=w, joint="curve")
    glow = im.filter(ImageFilter.GaussianBlur(int(3 * s)))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(im)
    return out


def draw_icon_gear(size=160):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 100.0

    def pt(x, y):
        return (x * s, y * s)

    cx, cy = 50, 50
    ro, ri, teeth = 38, 29, 10
    pts = []
    for i in range(teeth * 2):
        a = -math.pi / 2 + i * math.pi / teeth
        r = ro if i % 2 == 0 else ri
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    d.polygon([pt(x, y) for x, y in pts], fill=(255, 211, 107, 255))
    d.ellipse((pt(cx - 27, cy - 27), pt(cx + 27, cy + 27)), fill=(255, 211, 107, 255))
    d.ellipse((pt(cx - 14, cy - 14), pt(cx + 14, cy + 14)), fill=(0, 0, 0, 0))
    d.ellipse((pt(cx - 21, cy - 21), pt(cx + 21, cy + 21)), outline=(255, 240, 190, 220), width=int(4 * s))
    glow = im.filter(ImageFilter.GaussianBlur(int(3 * s)))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(im)
    return out


def draw_icon_flame(size=160):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 100.0

    def pt(x, y):
        return (x * s, y * s)

    p = []
    p += bezier((50, 92), (20, 86), (12, 58), (28, 38))
    p += bezier((28, 38), (33, 50), (38, 55), (40, 44))
    p += bezier((40, 44), (38, 26), (48, 14), (60, 8))
    p += bezier((60, 8), (58, 26), (72, 34), (78, 50))
    p += bezier((78, 50), (88, 70), (76, 90), (50, 92))
    d.polygon([pt(x, y) for x, y in p], fill=(255, 170, 64, 255))
    q = []
    q += bezier((50, 82), (32, 78), (28, 60), (38, 46))
    q += bezier((38, 46), (42, 58), (48, 60), (50, 48))
    q += bezier((50, 48), (54, 58), (64, 62), (68, 70))
    q += bezier((68, 70), (70, 80), (60, 84), (50, 82))
    d.polygon([pt(x, y) for x, y in q], fill=(255, 236, 160, 255))
    glow = im.filter(ImageFilter.GaussianBlur(int(3 * s)))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(im)
    return out


def draw_icon_steps(size=160):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    s = size / 100.0

    def pt(x, y):
        return (x * s, y * s)

    col = (140, 240, 255, 255)
    col2 = (210, 252, 255, 255)

    def footprint(cx, cy, rot, color, scale=1.0):
        tmp = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.ellipse((pt(cx - 11 * scale, cy - 10 * scale), pt(cx + 11 * scale, cy + 24 * scale)), fill=color)
        for dx, dy, r in [(-11, -20, 4.5), (-4, -24, 4.2), (3, -23, 4.0), (9, -19, 3.6), (14, -13, 3.0)]:
            td.ellipse((pt(cx + (dx - r) * scale, cy + (dy - r) * scale), pt(cx + (dx + r) * scale, cy + (dy + r) * scale)), fill=color)
        return tmp.rotate(rot, resample=Image.BICUBIC, center=(cx * s, cy * s))

    im.alpha_composite(footprint(34, 50, -18, col, 1.0))
    im.alpha_composite(footprint(68, 42, 16, col2, 0.92))
    glow = im.filter(ImageFilter.GaussianBlur(int(3 * s)))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(im)
    return out


def draw_butterfly(size=120, color=(140, 240, 255, 255)):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 100.0

    def pt(x, y):
        return (x * s, y * s)

    d.line([pt(50, 30), pt(50, 72)], fill=color, width=int(4 * s))
    for sign in (-1, 1):
        p = []
        p += bezier((50, 45), (50 + sign * 8, 20), (50 + sign * 34, 10), (50 + sign * 40, 28))
        p += bezier((50 + sign * 40, 28), (50 + sign * 42, 44), (50 + sign * 22, 50), (50, 48))
        d.polygon([pt(x, y) for x, y in p], fill=(color[0], color[1], color[2], 220))
        q = []
        q += bezier((50, 50), (50 + sign * 12, 50), (50 + sign * 30, 56), (50 + sign * 26, 72))
        q += bezier((50 + sign * 26, 72), (50 + sign * 18, 84), (50 + sign * 4, 68), (50, 58))
        d.polygon([pt(x, y) for x, y in q], fill=(color[0], color[1], color[2], 170))
    glow = im.filter(ImageFilter.GaussianBlur(int(4 * s)))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(im)
    return out


def load_font(font_dir: Path, name: str, size: int):
    p = font_dir / name
    if not p.exists():
        p = font_dir / "MiSans-Demibold.ttf"
    return ImageFont.truetype(str(p), size)


def make_background(art_path: Path, font_dir: Path, out_path: Path):
    base = vgrad((W, H), [(0, (2, 6, 13)), (180, (5, 20, 28)), (320, (7, 22, 30)), (480, (2, 6, 11))]).convert("RGBA")
    base.alpha_composite(radial_glow((W, H), (168, 220), 190, (20, 150, 160), 115))
    base.alpha_composite(radial_glow((W, H), (250, 300), 130, (255, 170, 70), 75))
    base.alpha_composite(radial_glow((W, H), (80, 110), 120, (60, 180, 220), 65))

    random.seed(7)
    stars = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stars)
    for _ in range(150):
        x = random.randint(0, W - 1)
        y = random.randint(0, H - 1)
        if 120 < y < 420 and random.random() < 0.5:
            continue
        r = random.choice([0, 0, 0, 1, 1, 2])
        a = random.randint(40, 160)
        c = random.choice([(255, 255, 255), (150, 240, 255), (255, 225, 150)])
        if r == 0:
            sd.point((x, y), fill=(c[0], c[1], c[2], a))
        else:
            sd.ellipse((x - r, y - r, x + r, y + r), fill=(c[0], c[1], c[2], a))
    base.alpha_composite(stars)

    bf = draw_butterfly(120, (150, 245, 255, 255))
    for (cx, cy, sz, rot, op) in [(52, 160, 44, -18, 150), (286, 170, 34, 20, 130), (70, 320, 28, 12, 100), (300, 330, 38, -10, 120)]:
        b = bf.resize((sz, sz), Image.LANCZOS).rotate(rot, resample=Image.BICUBIC, expand=True)
        if op < 255:
            a = b.getchannel("A").point(lambda v: int(v * op / 255))
            b.putalpha(a)
        base.alpha_composite(b, (cx - b.width // 2, cy - b.height // 2))

    if art_path.exists():
        art_src = Image.open(art_path).convert("RGBA")
        ah = 470
        aw = int(art_src.width * ah / art_src.height)
        art = art_src.resize((aw, ah), Image.LANCZOS)
        art.save(ASSETS / "firefly_render.png")
    else:
        art = Image.open(ASSETS / "firefly_render.png").convert("RGBA")

    art = ImageEnhance.Brightness(art).enhance(1.12)
    art = ImageEnhance.Color(art).enhance(1.08)
    alpha = art.getchannel("A")
    glow = Image.new("RGBA", art.size, (40, 220, 220, 0))
    glow.putalpha(alpha.point(lambda v: int(v * 0.38)))
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    gx = (W - art.width) // 2
    gy = 0
    base.alpha_composite(glow, (gx, gy))
    base.alpha_composite(art, (gx, gy))

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    op = ov.load()
    for y in range(H):
        a = 0
        if y < 150:
            a = int(90 * (1 - y / 150))
        if y > 290:
            a = max(a, int(150 * ((y - 290) / 190)))
        for x in range(W):
            v = a
            if x < 40:
                v = max(v, int(55 * (1 - x / 40)))
            if x > W - 40:
                v = max(v, int(55 * (1 - (W - 1 - x) / 40)))
            op[x, y] = (0, 0, 0, min(v, 255))
    base.alpha_composite(ov)

    random.seed(11)
    em = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ed = ImageDraw.Draw(em)
    for _ in range(26):
        x = random.randint(20, W - 20)
        y = random.randint(150, 430)
        r = random.choice([1, 1, 2, 2, 3])
        c = random.choice([(255, 200, 90), (255, 150, 60), (160, 250, 255)])
        ed.ellipse((x - r, y - r, x + r, y + r), fill=(c[0], c[1], c[2], random.randint(120, 220)))
    em = em.filter(ImageFilter.GaussianBlur(1))
    base.alpha_composite(em)

    rounded_card(base, (14, 22, 118, 118), 22, (4, 12, 20, 170), (120, 235, 225, 120), 2, (60, 220, 220, 80))
    rounded_card(base, (128, 22, 322, 150), 22, (4, 12, 20, 165), (255, 211, 107, 120), 2, (255, 190, 80, 70))
    rounded_card(base, (14, 376, 118, 460), 22, (4, 12, 20, 170), (120, 235, 225, 120), 2, (60, 220, 220, 80))
    rounded_card(base, (128, 340, 322, 460), 22, (4, 12, 20, 175), (120, 235, 225, 120), 2, (60, 220, 220, 80))

    pill = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill)
    pd.rounded_rectangle((262, 84, 310, 126), radius=12, fill=(255, 200, 90, 42), outline=(255, 211, 107, 140), width=2)
    base.alpha_composite(pill)

    # subtle divider in stats card
    div = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(div)
    dd.line((142, 398, 308, 398), fill=(120, 220, 230, 45), width=1)
    base.alpha_composite(div)

    icons = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    icons.alpha_composite(draw_icon_running(160).resize((42, 42), Image.LANCZOS), (45, 34))
    icons.alpha_composite(draw_icon_gear(160).resize((34, 34), Image.LANCZOS), (22, 398))
    icons.alpha_composite(draw_icon_flame(160).resize((28, 28), Image.LANCZOS), (142, 366))
    icons.alpha_composite(draw_icon_steps(160).resize((28, 28), Image.LANCZOS), (142, 410))
    base.alpha_composite(icons)

    d = ImageDraw.Draw(base)
    f_sport = load_font(font_dir, "MiSans-Demibold.ttf", 18)
    f_set = load_font(font_dir, "MiSans-Demibold.ttf", 18)
    f_unit = load_font(font_dir, "MiSans-Regular.ttf", 12)

    def center_text(txt, cx, y, font, fill):
        bb = d.textbbox((0, 0), txt, font=font)
        w = bb[2] - bb[0]
        d.text((cx - w / 2 - bb[0], y - bb[1]), txt, font=font, fill=fill)

    center_text("运动", 66, 84, f_sport, (240, 252, 255, 255))
    d.text((61, 404), "设置", font=f_set, fill=(240, 252, 255, 255))
    d.text((284, 372), "千卡", font=f_unit, fill=(170, 215, 230, 255))
    d.text((294, 416), "步", font=f_unit, fill=(170, 215, 230, 255))

    base.convert("RGB").save(out_path)
    return base.convert("RGB")


def make_preview(bg: Image.Image, font_dir: Path, out_path: Path):
    im = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(im)
    f_date = load_font(font_dir, "MiSans-Demibold.ttf", 14)
    f_time = load_font(font_dir, "MiSans-Demibold.ttf", 40)
    f_sec = load_font(font_dir, "MiSans-Demibold.ttf", 20)
    f_val = load_font(font_dir, "MiSans-Demibold.ttf", 22)

    def right_text(txt, right, y, font, fill):
        bb = d.textbbox((0, 0), txt, font=font)
        d.text((right - (bb[2] - bb[0]) - bb[0], y - bb[1]), txt, font=font, fill=fill)

    right_text("2026.12.26 周六", 310, 36, f_date, (191, 233, 245, 255))
    bb = d.textbbox((0, 0), "16:32", font=f_time)
    d.text((142 - bb[0], 64 - bb[1]), "16:32", font=f_time, fill=(255, 255, 255, 255))
    bb = d.textbbox((0, 0), ":05", font=f_sec)
    d.text((286 - (bb[2] - bb[0]) / 2 - bb[0], 95 - bb[1]), ":05", font=f_sec, fill=(255, 211, 107, 255))
    right_text("328", 278, 362, f_val, (255, 230, 176, 255))
    right_text("8654", 278, 406, f_val, (221, 249, 255, 255))
    im.convert("RGB").save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--art", type=Path, default=Path("/tmp/firefly/zero_4205841.png"))
    ap.add_argument("--font-dir", type=Path, default=Path("/tmp/fonts"))
    args = ap.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    bg = make_background(args.art, args.font_dir, ASSETS / "background.png")
    make_preview(bg, args.font_dir, ASSETS / "preview.png")
    print("wrote", ASSETS / "background.png", ASSETS / "preview.png")


if __name__ == "__main__":
    main()
