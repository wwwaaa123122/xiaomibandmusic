#!/usr/bin/env python3
"""Generate the Firefly (流萤) watchface background and preview assets.

The background is an AI-generated night scene of Firefly (Anima via 2x.nz draw,
832x1216), resized to 336x480 with soft edge scrims (no cards/frames) and small
self-drawn icons + labels.  Sample time/date/values are added only to preview.png.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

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


def load_font(font_dir: Path, name: str, size: int):
    p = font_dir / name
    if not p.exists():
        p = font_dir / "MiSans-Demibold.ttf"
    return ImageFont.truetype(str(p), size)


def make_background(art_path: Path, font_dir: Path, out_path: Path):
    art = Image.open(art_path).convert("RGB")
    base = art.resize((W, H), Image.LANCZOS).convert("RGBA")

    # soft top/bottom scrims only -- no frames or cards
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    op = ov.load()
    for y in range(H):
        top = 118 * (1 - y / 120) if y < 120 else 0
        bottom = 188 * ((y - 320) / 160) if y > 320 else 0
        a = int(max(0, top, bottom))
        for x in range(W):
            v = a
            if x < 26:
                v = max(v, int(55 * (1 - x / 26)))
            if x > W - 26:
                v = max(v, int(55 * (1 - (W - 1 - x) / 26)))
            op[x, y] = (0, 0, 0, min(255, v))
    base.alpha_composite(ov)

    icons = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    icons.alpha_composite(draw_icon_running(160).resize((25, 25), Image.LANCZOS), (17, 31))
    icons.alpha_composite(draw_icon_gear(160).resize((24, 24), Image.LANCZOS), (17, 418))
    icons.alpha_composite(draw_icon_flame(160).resize((19, 19), Image.LANCZOS), (214, 391))
    icons.alpha_composite(draw_icon_steps(160).resize((19, 19), Image.LANCZOS), (214, 421))
    base.alpha_composite(icons)

    d = ImageDraw.Draw(base)
    f_label = load_font(font_dir, "MiSans-Demibold.ttf", 14)
    f_unit = load_font(font_dir, "MiSans-Regular.ttf", 11)

    def shadow_text(x, y, txt, font, fill, shadow=(0, 0, 0, 190), off=(1, 1)):
        d.text((x + off[0], y + off[1]), txt, font=font, fill=shadow)
        d.text((x, y), txt, font=font, fill=fill)

    shadow_text(48, 34, "运动", f_label, (244, 253, 255, 255))
    shadow_text(48, 421, "设置", f_label, (244, 253, 255, 255))
    # units right-aligned to x=308, baseline-aligned with the value rows
    bb = d.textbbox((0, 0), "千卡", font=f_unit)
    shadow_text(308 - (bb[2] - bb[0]) - bb[0], 391, "千卡", f_unit, (196, 230, 240, 255))
    bb = d.textbbox((0, 0), "步", font=f_unit)
    shadow_text(308 - (bb[2] - bb[0]) - bb[0], 421, "步", f_unit, (196, 230, 240, 255))

    base.convert("RGB").save(out_path)
    return base.convert("RGB")


def make_preview(bg: Image.Image, font_dir: Path, out_path: Path):
    im = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(im)
    f_date = load_font(font_dir, "MiSans-Demibold.ttf", 13)
    f_time = load_font(font_dir, "MiSans-Demibold.ttf", 34)
    f_sec = load_font(font_dir, "MiSans-Demibold.ttf", 16)
    f_val = load_font(font_dir, "MiSans-Demibold.ttf", 17)

    def right_text(txt, right, y, font, fill):
        # y is the ascender top (same as LVGL label y); baseline = y + ascent
        bb = d.textbbox((0, 0), txt, font=font)
        d.text((right - (bb[2] - bb[0]) - bb[0], y), txt, font=font, fill=fill)

    right_text("2026.12.26 周六", 304, 24, f_date, (214, 244, 255, 255))
    # baseline-aligned time + seconds
    time_y = 38
    right_text("16:42", 276, time_y, f_time, (255, 255, 255, 255))
    ascent_t = f_time.getmetrics()[0]
    ascent_s = f_sec.getmetrics()[0]
    sec_y = time_y + (ascent_t - ascent_s)
    right_text(":50", 304, sec_y, f_sec, (255, 211, 107, 255))
    right_text("328", 282, 385, f_val, (255, 232, 184, 255))
    right_text("8654", 282, 415, f_val, (224, 250, 255, 255))
    im.convert("RGB").save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--art", type=Path, default=ASSETS / "firefly_ai_scene.png")
    ap.add_argument("--font-dir", type=Path, default=Path("/tmp/fonts"))
    args = ap.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    bg = make_background(args.art, args.font_dir, ASSETS / "background.png")
    make_preview(bg, args.font_dir, ASSETS / "preview.png")
    print("wrote", ASSETS / "background.png", ASSETS / "preview.png")


if __name__ == "__main__":
    main()
