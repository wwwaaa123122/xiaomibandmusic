#!/usr/bin/env python3
"""Generate the Spring Missive (春日手信) watchface background and preview assets.

Source art: official Honkai: Star Rail Firefly "Spring Missive" wallpaper
(assets/spring_missive_scene.png, cropped/resized from the official 4K wallpaper).
Layout follows the reference watchface style: full-bleed illustration,
small white sport chip top-left, and a white rounded bottom bar with time/date,
settings, calories and steps. No dark glass cards or borders.
"""
from __future__ import annotations

import argparse
import math
import random
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H = 336, 480
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"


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
    w = int(9 * s)
    for x0, y0, x1, y1, c in [
        (10, 42, 26, 42, (150, 245, 255, 140)),
        (6, 54, 22, 54, (150, 245, 255, 105)),
        (14, 66, 26, 66, (150, 245, 255, 80)),
    ]:
        d.line([pt(x0, y0), pt(x1, y1)], fill=c, width=int(4 * s))
    hx, hy, r = 62, 19, 9
    d.ellipse((pt(hx - r, hy - r), pt(hx + r, hy + r)), fill=col)
    d.line([pt(57, 31), pt(45, 56)], fill=col, width=w)
    d.line([pt(55, 36), pt(74, 44), pt(82, 38)], fill=col, width=w, joint="curve")
    d.line([pt(53, 38), pt(35, 48), pt(26, 44)], fill=col, width=w, joint="curve")
    d.line([pt(45, 56), pt(63, 68), pt(72, 86)], fill=col, width=w, joint="curve")
    d.line([pt(45, 56), pt(32, 72), pt(18, 78)], fill=col2, width=w, joint="curve")
    return im.filter(ImageFilter.GaussianBlur(0.3))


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
    d.ellipse((pt(cx - 21, cy - 21), pt(cx + 21, cy + 21)), outline=(255, 240, 190, 230), width=int(4 * s))
    return im.filter(ImageFilter.GaussianBlur(0.3))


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
    d.polygon([pt(x, y) for x, y in p], fill=(255, 176, 70, 255))
    q = []
    q += bezier((50, 82), (32, 78), (28, 60), (38, 46))
    q += bezier((38, 46), (42, 58), (48, 60), (50, 48))
    q += bezier((50, 48), (54, 58), (64, 62), (68, 70))
    q += bezier((68, 70), (70, 80), (60, 84), (50, 82))
    d.polygon([pt(x, y) for x, y in q], fill=(255, 238, 170, 255))
    return im.filter(ImageFilter.GaussianBlur(0.3))


def draw_icon_steps(size=160):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    s = size / 100.0

    def pt(x, y):
        return (x * s, y * s)

    col = (150, 244, 255, 255)
    col2 = (220, 253, 255, 255)

    def footprint(cx, cy, rot, color, scale=1.0):
        tmp = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.ellipse((pt(cx - 11 * scale, cy - 10 * scale), pt(cx + 11 * scale, cy + 24 * scale)), fill=color)
        for dx, dy, r in [(-11, -20, 4.5), (-4, -24, 4.2), (3, -23, 4.0), (9, -19, 3.6), (14, -13, 3.0)]:
            td.ellipse(
                (pt(cx + (dx - r) * scale, cy + (dy - r) * scale), pt(cx + (dx + r) * scale, cy + (dy + r) * scale)),
                fill=color,
            )
        return tmp.rotate(rot, resample=Image.BICUBIC, center=(cx * s, cy * s))

    im.alpha_composite(footprint(34, 50, -18, col, 1.0))
    im.alpha_composite(footprint(68, 42, 16, col2, 0.92))
    return im.filter(ImageFilter.GaussianBlur(0.3))


def colorize(im: Image.Image, color) -> Image.Image:
    out = Image.new("RGBA", im.size, color)
    out.putalpha(im.getchannel("A"))
    return out


def load_font(font_dir: Path, name: str, size: int):
    p = font_dir / name
    if not p.exists():
        p = font_dir / "MiSans-Demibold.ttf"
    return ImageFont.truetype(str(p), size)


def crop_cover(im: Image.Image, w: int, h: int) -> Image.Image:
    im = im.convert("RGB")
    sw, sh = im.size
    target = w / h
    if sw / sh > target:
        nw = int(round(sh * target))
        im = im.crop(((sw - nw) // 2, 0, (sw - nw) // 2 + nw, sh))
    else:
        nh = int(round(sw / target))
        im = im.crop((0, (sh - nh) // 2, sw, (sh - nh) // 2 + nh))
    return im.resize((w, h), Image.LANCZOS)


def make_background(art_path: Path, font_dir: Path, out_path: Path):
    art = crop_cover(Image.open(art_path), W, H)
    # gentle soft-illustration finish: slight bloom, warm brightness, fine grain
    bloom = art.filter(ImageFilter.GaussianBlur(6))
    art = Image.blend(art, ImageChops.screen(art, bloom), 0.10)
    art = ImageEnhance.Color(art).enhance(1.04)
    art = ImageEnhance.Brightness(art).enhance(1.02)
    random.seed(5)
    px = art.load()
    for y in range(H):
        for x in range(W):
            n = random.randint(-4, 4)
            r, g, b = px[x, y]
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)))
    base = art.convert("RGBA")

    # soft shadow above bottom bar
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    for y in range(372, 392):
        a = int(55 * ((y - 372) / 20) ** 1.5)
        sd.line((0, y, W, y), fill=(30, 50, 40, a))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(2)))

    # white rounded bottom bar
    bar = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bar)
    bd.rounded_rectangle((0, 390, W, 486), radius=24, fill=(250, 252, 247, 252))
    base.alpha_composite(bar)

    # small white sport chip top-left
    chip_sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chip_sh)
    cd.rounded_rectangle((14, 20, 106, 56), radius=18, fill=(20, 40, 30, 40))
    base.alpha_composite(chip_sh.filter(ImageFilter.GaussianBlur(3)))
    chip = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chip)
    cd.rounded_rectangle((14, 18, 106, 54), radius=18, fill=(250, 252, 247, 238))
    base.alpha_composite(chip)

    # dark icons on light surfaces
    icons = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    icons.alpha_composite(colorize(draw_icon_running(160).resize((22, 22), Image.LANCZOS), (34, 118, 108, 255)), (23, 25))
    icons.alpha_composite(colorize(draw_icon_gear(160).resize((20, 20), Image.LANCZOS), (178, 136, 48, 255)), (14, 400))
    icons.alpha_composite(colorize(draw_icon_flame(160).resize((16, 16), Image.LANCZOS), (220, 132, 54, 255)), (205, 400))
    icons.alpha_composite(colorize(draw_icon_steps(160).resize((16, 16), Image.LANCZOS), (38, 126, 120, 255)), (205, 430))
    base.alpha_composite(icons)

    d = ImageDraw.Draw(base)
    f_label = load_font(font_dir, "MiSans-Demibold.ttf", 13)
    f_set = load_font(font_dir, "MiSans-Demibold.ttf", 9)
    f_unit = load_font(font_dir, "MiSans-Regular.ttf", 10)
    d.text((52, 27), "运动", font=f_label, fill=(34, 52, 44, 255))
    bb = d.textbbox((0, 0), "设置", font=f_set)
    d.text((24 - (bb[2] - bb[0]) / 2 - bb[0], 427), "设置", font=f_set, fill=(74, 94, 84, 255))
    for txt, y in [("千卡", 402), ("步", 432)]:
        bb = d.textbbox((0, 0), txt, font=f_unit)
        d.text((314 - (bb[2] - bb[0]) - bb[0], y), txt, font=f_unit, fill=(95, 112, 102, 255))

    base.convert("RGB").save(out_path)
    return base.convert("RGB")


def make_preview(bg: Image.Image, font_dir: Path, out_path: Path):
    im = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(im)
    f_time = load_font(font_dir, "MiSans-Demibold.ttf", 32)
    f_sec = load_font(font_dir, "MiSans-Demibold.ttf", 15)
    f_date = load_font(font_dir, "MiSans-Demibold.ttf", 11)
    f_val = load_font(font_dir, "MiSans-Demibold.ttf", 16)

    def right_text(txt, right, y, font, fill):
        bb = d.textbbox((0, 0), txt, font=font)
        d.text((right - (bb[2] - bb[0]) - bb[0], y), txt, font=font, fill=fill)

    time_y = 396
    right_text("16:42", 140, time_y, f_time, (28, 36, 32, 255))
    ascent_t = f_time.getmetrics()[0]
    ascent_s = f_sec.getmetrics()[0]
    d.text((143, time_y + (ascent_t - ascent_s)), ":50", font=f_sec, fill=(176, 138, 60, 255))
    d.text((48, 436), "2026.12.26 周六", font=f_date, fill=(104, 120, 110, 255))
    right_text("328", 282, 397, f_val, (28, 36, 32, 255))
    right_text("8654", 282, 427, f_val, (28, 36, 32, 255))
    im.convert("RGB").save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--art", type=Path, default=ASSETS / "spring_missive_scene.png")
    ap.add_argument("--font-dir", type=Path, default=Path("/tmp/fonts"))
    args = ap.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    bg = make_background(args.art, args.font_dir, ASSETS / "background.png")
    make_preview(bg, args.font_dir, ASSETS / "preview.png")
    print("wrote", ASSETS / "background.png", ASSETS / "preview.png")


if __name__ == "__main__":
    main()
