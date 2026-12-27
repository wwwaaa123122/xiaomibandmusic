#!/usr/bin/env python3
"""Generate the SCHALE white-cat watchface backgrounds and preview assets.

Two selectable styles share one 336x480 layout:
  - 黑袜 (black tights) and 白袜 (white tights), from the two user-supplied
    1050x1498 illustrations (full-bleed, exact 0.7 aspect ratio).
  - Top-left: compact translucent cream pill "运动" (runner icon + text).
  - Top-right: floating navy date/week + HH:MM and warm-gold baseline-aligned
    seconds, with a tiny gold accent dash; feathered cream glow behind text
    (no visible box).
  - Bottom-left: compact translucent cream pill "设置" (gear icon + text).
  - Bottom-right: floating flame + calories and footprints + steps, soft feathered
    cream glow behind numbers.
  - Sample time/date/values are drawn only into preview_*.png (on-device uses Lua).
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

NAVY = (23, 35, 63, 255)           # #17233F deep navy text
NAVY_SOFT = (52, 72, 110, 255)     # #34486E secondary text
GOLD = (184, 134, 47, 255)         # #B8862F warm gold seconds / accent
GOLD_ICON = (198, 116, 48, 255)    # flame accent
SKY_ICON = (46, 124, 176, 255)     # #2E7CB0 running icon accent
NAVY_ICON = (46, 111, 168, 255)    # #2E6FA8 footprints accent
CREAM = (253, 252, 246, 228)       # pill fill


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

    col = (255, 255, 255, 255)
    w = int(10 * s)
    hx, hy, r = 63, 18, 9.5
    d.ellipse((pt(hx - r, hy - r), pt(hx + r, hy + r)), fill=col)
    d.line([pt(58, 30), pt(46, 55)], fill=col, width=w)
    d.line([pt(56, 35), pt(75, 43), pt(83, 36)], fill=col, width=w, joint="curve")
    d.line([pt(54, 37), pt(36, 48), pt(26, 44)], fill=col, width=w, joint="curve")
    d.line([pt(46, 55), pt(65, 67), pt(74, 86)], fill=col, width=w, joint="curve")
    d.line([pt(46, 55), pt(33, 71), pt(18, 78)], fill=col, width=w, joint="curve")
    return im.filter(ImageFilter.GaussianBlur(0.25))


def draw_icon_gear(size=160):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 100.0

    def pt(x, y):
        return (x * s, y * s)

    cx, cy = 50, 50
    ro, ri, teeth = 40, 30, 8
    pts = []
    # gear teeth with wider shoulders: 4 points per tooth for cleaner geometry
    for i in range(teeth):
        base = -math.pi / 2 + i * (2 * math.pi / teeth)
        for frac, r in [(-0.26, ri), (-0.13, ro), (0.13, ro), (0.26, ri)]:
            a = base + frac * (2 * math.pi / teeth) * 2
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    d.polygon([pt(x, y) for x, y in pts], fill=(255, 255, 255, 255))
    d.ellipse((pt(cx - 27, cy - 27), pt(cx + 27, cy + 27)), fill=(255, 255, 255, 255))
    d.ellipse((pt(cx - 13, cy - 13), pt(cx + 13, cy + 13)), fill=(0, 0, 0, 0))
    return im.filter(ImageFilter.GaussianBlur(0.25))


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
    d.polygon([pt(x, y) for x, y in p], fill=(255, 255, 255, 255))
    q = []
    q += bezier((50, 84), (34, 80), (30, 63), (39, 49))
    q += bezier((39, 49), (43, 61), (48, 63), (50, 51))
    q += bezier((50, 51), (54, 61), (63, 64), (66, 71))
    q += bezier((66, 71), (68, 81), (60, 85), (50, 84))
    d.polygon([pt(x, y) for x, y in q], fill=(0, 0, 0, 0))
    return im.filter(ImageFilter.GaussianBlur(0.2))


def draw_icon_steps(size=160):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    s = size / 100.0

    def pt(x, y):
        return (x * s, y * s)

    def footprint(cx, cy, rot, scale=1.0):
        tmp = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.ellipse((pt(cx - 11 * scale, cy - 8 * scale), pt(cx + 11 * scale, cy + 26 * scale)), fill=(255, 255, 255, 255))
        for dx, dy, r in [(-11, -18, 4.5), (-4, -22, 4.2), (3, -21, 4.0), (9, -17, 3.6), (14, -11, 3.0)]:
            td.ellipse(
                (pt(cx + (dx - r) * scale, cy + (dy - r) * scale), pt(cx + (dx + r) * scale, cy + (dy + r) * scale)),
                fill=(255, 255, 255, 255),
            )
        return tmp.rotate(rot, resample=Image.BICUBIC, center=(cx * s, cy * s))

    im.alpha_composite(footprint(34, 52, -18, 1.0))
    im.alpha_composite(footprint(68, 40, 16, 0.92))
    return im.filter(ImageFilter.GaussianBlur(0.25))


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


def soft_glow(canvas: Image.Image, center, rx, ry, alpha):
    """Feathered cream radial glow (max alpha at center, fades smoothly to 0)."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    px = layer.load()
    cx, cy = center
    x0, x1 = max(0, int(cx - rx)), min(W - 1, int(cx + rx))
    y0, y1 = max(0, int(cy - ry)), min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            d2 = dx * dx + dy * dy
            if d2 < 1.0:
                t = 1.0 - d2
                a = int(alpha * (t * t))
                px[x, y] = (255, 250, 242, a)
    canvas.alpha_composite(layer)


def make_pill(canvas: Image.Image, box, icon_img, label, font, icon_color, text_color, icon_pad=9):
    x0, y0, x1, y1 = box
    radius = (y1 - y0) // 2
    # soft shadow
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle((x0, y0 + 2, x1, y1 + 2), radius=radius, fill=(25, 45, 40, 52))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))

    pill = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill)
    pd.rounded_rectangle(box, radius=radius, fill=CREAM)
    canvas.alpha_composite(pill)

    iw, ih = icon_img.size
    canvas.alpha_composite(icon_img, (x0 + icon_pad, y0 + (y1 - y0 - ih) // 2))
    d = ImageDraw.Draw(canvas)
    bb = d.textbbox((0, 0), label, font=font)
    th = bb[3] - bb[1]
    d.text((x0 + icon_pad + iw + 5, y0 + (y1 - y0 - th) // 2 - bb[1]), label, font=font, fill=text_color)


def make_circle_button(canvas: Image.Image, cx: int, cy: int, r: int, icon_img: Image.Image):
    """Near-transparent circular button with a white icon + soft dark shadow."""
    # soft shadow under the circle
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse((cx - r, cy - r + 2, cx + r, cy + r + 2), fill=(12, 22, 40, 46))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))

    # almost transparent circle fill with a faint rim
    btn = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(btn)
    bd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 34), outline=(255, 255, 255, 58), width=1)
    canvas.alpha_composite(btn)

    # icon shadow (keeps white icon readable on bright sky/white hair)
    icon_shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    icon_shadow.alpha_composite(colorize(icon_img, (8, 16, 30, 150)), (cx - icon_img.width // 2 + 1, cy - icon_img.height // 2 + 2))
    canvas.alpha_composite(icon_shadow.filter(ImageFilter.GaussianBlur(1.4)))
    canvas.alpha_composite(icon_img, (cx - icon_img.width // 2, cy - icon_img.height // 2))


def compose_background(art_path: Path, font_dir: Path):
    raw = Image.open(art_path).convert("RGB")
    # source is 1050x1498 (0.7009, practically 336x480 @ 0.7); cover-crop keeps full art
    base = crop_cover(raw, W, H).convert("RGBA")

    # very gentle airy bloom so the illustration stays crisp but integrates with the UI
    rgb = base.convert("RGB")
    bloom = rgb.filter(ImageFilter.GaussianBlur(6))
    rgb = Image.blend(rgb, ImageChops.screen(rgb, bloom), 0.04)
    base = rgb.convert("RGBA")

    # feathered cream glows behind text zones (invisible edges, no frames/cards)
    soft_glow(base, (252, 72), 102, 84, 214)   # top-right time + date below it
    soft_glow(base, (270, 434), 98, 58, 168)   # bottom-right calories/steps

    WHITE = (255, 255, 255, 255)
    ic_run = colorize(draw_icon_running(160).resize((24, 24), Image.LANCZOS), WHITE)
    ic_gear = colorize(draw_icon_gear(160).resize((24, 24), Image.LANCZOS), WHITE)

    # circular near-transparent sport (top-left) & settings (bottom-left) buttons
    make_circle_button(base, 38, 38, 24, ic_run)
    make_circle_button(base, 38, 438, 24, ic_gear)

    # bottom-right metric icons (baked, aligned with Lua value positions)
    ic_flame = colorize(draw_icon_flame(160).resize((20, 20), Image.LANCZOS), GOLD_ICON)
    ic_steps = colorize(draw_icon_steps(160).resize((20, 20), Image.LANCZOS), NAVY_ICON)
    base.alpha_composite(ic_flame, (230, 401))
    base.alpha_composite(ic_steps, (230, 433))

    return base.convert("RGB")


def make_preview(bg: Image.Image, font_dir: Path, out_path: Path):
    im = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(im)
    f_date = load_font(font_dir, "MiSans-Demibold.ttf", 13)
    f_time = load_font(font_dir, "MiSans-Demibold.ttf", 34)
    f_sec = load_font(font_dir, "MiSans-Demibold.ttf", 16)
    f_val = load_font(font_dir, "MiSans-Demibold.ttf", 20)

    # time right-aligned to x=260, seconds left-aligned at x=263 (fixed slots, baseline-aligned)
    ty = 42
    time_bb = d.textbbox((0, 0), "16:42", font=f_time)
    d.text((260 - (time_bb[2] - time_bb[0]) - time_bb[0], ty), "16:42", font=f_time, fill=NAVY)
    sec_y = ty + (f_time.getmetrics()[0] - f_sec.getmetrics()[0])
    d.text((263, sec_y), ":50", font=f_sec, fill=GOLD)

    # day + weekday below HH:MM:SS, right-aligned with the seconds right edge (x=289)
    date_txt = "27 SUN"
    date_bb = d.textbbox((0, 0), date_txt, font=f_date)
    d.text((289 - (date_bb[2] - date_bb[0]) - date_bb[0], 90), date_txt, font=f_date, fill=NAVY_SOFT)

    # bottom-right values left-aligned after baked icons
    d.text((254, 397), "328", font=f_val, fill=NAVY)
    d.text((254, 429), "8654", font=f_val, fill=NAVY)
    im.convert("RGB").save(out_path)


def make_diptych(p_black: Path, p_white: Path, out_path: Path, font_dir: Path):
    """Side-by-side preview of both styles with labels in a header strip."""
    a = Image.open(p_black).convert("RGB")
    b = Image.open(p_white).convert("RGB")
    gap = 16
    pad = 16
    header = 44
    out = Image.new("RGB", (W * 2 + gap + pad * 2, H + pad * 2 + header), (18, 26, 44))
    out.paste(a, (pad, pad + header))
    out.paste(b, (pad + W + gap, pad + header))
    d = ImageDraw.Draw(out)
    f = load_font(font_dir, "MiSans-Demibold.ttf", 16)
    for label, cx in (("黑袜", pad + W // 2), ("白袜", pad + W + gap + W // 2)):
        bb = d.textbbox((0, 0), label, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        d.text((cx - tw // 2 - bb[0], pad + (header - th) // 2 - bb[1]), label, font=f, fill=(244, 246, 252))
    out.save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--font-dir", type=Path, default=Path("/tmp/fonts"))
    args = ap.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    for key, src, label in (
        ("black", ASSETS / "source_black.jpg", "黑袜"),
        ("white", ASSETS / "source_white.jpg", "白袜"),
    ):
        bg = compose_background(src, args.font_dir)
        bg_path = ASSETS / f"background_{key}.png"
        bg.save(bg_path)
        make_preview(bg, args.font_dir, ASSETS / f"preview_{key}.png")
        print("wrote", bg_path, ASSETS / f"preview_{key}.png")
    make_diptych(ASSETS / "preview_black.png", ASSETS / "preview_white.png", ASSETS / "preview.png", args.font_dir)
    print("wrote", ASSETS / "preview.png")


if __name__ == "__main__":
    main()
