#!/usr/bin/env python3
"""Generate SHIROKO NEO watchface backgrounds and preview assets.

The two user-supplied Shiroko illustrations (black / white tights) remain the
full-bleed background.  A modern anime "tactical HUD" layer is composed on top:

  * top-left  : bright cyan->blue slanted SPORT button (runner icon + 运动)
  * below it  : compact glass status pill with battery + weather slots
  * top-right : chamfered glass clock card (SHIROKO / ABYDOS micro label,
                big white HH:MM, cyan :SS, 12/28 SUN date line)
  * bottom    : chamfered glass activity dock (STEPS / KCAL / BPM columns,
                baked icons + labels + step-goal track; values are live Lua)
  * bottom-left: round glass settings button (gear)

Sample values are drawn only into preview_*.png; on-device numbers are live.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H = 336, 480
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

# Palette (modern anime HUD: deep navy glass + electric cyan + coral/pink accents)
NAVY = (8, 15, 34, 255)
NAVY_SOFT = (18, 32, 60, 255)
WHITE = (255, 255, 255, 255)
CYAN = (103, 232, 249, 255)        # #67E8F9
CYAN_BRIGHT = (34, 211, 238, 255)  # #22D3EE
BLUE = (59, 130, 246, 255)         # #3B82F6
CORAL = (255, 138, 122, 255)       # #FF8A7A
PINK = (255, 154, 194, 255)        # #FF9AC2
SOFT = (216, 236, 255, 255)

# Layout constants shared with watchface.lua / build_face.py / verify_face.py
CLOCK_RIGHT_TIME = 292
CLOCK_RIGHT_DATE = 320
CLOCK_SEC_X = 296
CLOCK_TIME_Y = 26
CLOCK_SEC_Y = 47
CLOCK_DATE_Y = 78

DOCK_VALUE_Y = 403
DOCK_STEP_TRACK_X = 76
DOCK_STEP_TRACK_W = 64
DOCK_STEP_TRACK_Y = 434
DOCK_COLS = (76, 160, 248)


def font(font_dir: Path, size: int, name: str = "MiSans-Demibold.ttf") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(font_dir / name), size)


def crop_cover(im: Image.Image, w: int, h: int) -> Image.Image:
    im = im.convert("RGB")
    sw, sh = im.size
    target = w / h
    if sw / sh > target:
        nw = int(round(sh * target))
        left = (sw - nw) // 2
        im = im.crop((left, 0, left + nw, sh))
    else:
        nh = int(round(sw / target))
        top = (sh - nh) // 2
        im = im.crop((0, top, sw, top + nh))
    return im.resize((w, h), Image.LANCZOS)


def bezier(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
        y = mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
        out.append((x, y))
    return out


# --------------------------------------------------------------------------
# Vector icons (drawn at 4x and downsampled for clean anti-aliasing)
# --------------------------------------------------------------------------
def _icon_canvas(size: int, ss: int = 4):
    return Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))


def _finish(im: Image.Image, size: int) -> Image.Image:
    return im.resize((size, size), Image.LANCZOS)


def icon_running(size: int) -> Image.Image:
    ss = 4
    im = _icon_canvas(size, ss)
    d = ImageDraw.Draw(im)
    s = size * ss / 100.0

    def pt(x, y):
        return (x * s, y * s)

    col = WHITE
    w = int(10.5 * s)
    hx, hy, r = 63, 17, 9.5
    d.ellipse((pt(hx - r, hy - r), pt(hx + r, hy + r)), fill=col)
    d.line([pt(58, 30), pt(45, 55)], fill=col, width=w)
    d.line([pt(56, 35), pt(75, 43), pt(84, 35)], fill=col, width=w, joint="curve")
    d.line([pt(54, 37), pt(36, 48), pt(25, 43)], fill=col, width=w, joint="curve")
    d.line([pt(45, 55), pt(64, 67), pt(73, 87)], fill=col, width=w, joint="curve")
    d.line([pt(45, 55), pt(32, 71), pt(17, 79)], fill=col, width=w, joint="curve")
    # rounded ends
    for x, y, rr in [(84, 35, 5.2), (25, 43, 5.2), (73, 87, 5.2), (17, 79, 5.2)]:
        d.ellipse((pt(x - rr, y - rr), pt(x + rr, y + rr)), fill=col)
    return _finish(im, size)


def icon_gear(size: int) -> Image.Image:
    ss = 4
    im = _icon_canvas(size, ss)
    d = ImageDraw.Draw(im)
    s = size * ss / 100.0

    def pt(x, y):
        return (x * s, y * s)

    cx, cy = 50, 50
    ro, ri, teeth = 41, 30, 8
    pts = []
    for i in range(teeth):
        base = -math.pi / 2 + i * (2 * math.pi / teeth)
        for frac, r in [(-0.26, ri), (-0.13, ro), (0.13, ro), (0.26, ri)]:
            a = base + frac * (2 * math.pi / teeth) * 2
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    d.polygon([pt(x, y) for x, y in pts], fill=WHITE)
    d.ellipse((pt(cx - 27, cy - 27), pt(cx + 27, cy + 27)), fill=WHITE)
    d.ellipse((pt(cx - 13, cy - 13), pt(cx + 13, cy + 13)), fill=(0, 0, 0, 0))
    return _finish(im, size)


def icon_flame(size: int, color=CORAL) -> Image.Image:
    ss = 4
    im = _icon_canvas(size, ss)
    d = ImageDraw.Draw(im)
    s = size * ss / 100.0

    def pt(x, y):
        return (x * s, y * s)

    p = []
    p += bezier((50, 93), (18, 87), (11, 58), (28, 37))
    p += bezier((28, 37), (33, 50), (38, 55), (40, 44))
    p += bezier((40, 44), (38, 25), (48, 13), (61, 7))
    p += bezier((61, 7), (58, 26), (73, 34), (79, 50))
    p += bezier((79, 50), (89, 70), (77, 91), (50, 93))
    d.polygon([pt(x, y) for x, y in p], fill=color)
    q = []
    q += bezier((50, 84), (34, 80), (30, 63), (39, 49))
    q += bezier((39, 49), (43, 61), (48, 63), (50, 51))
    q += bezier((50, 51), (54, 61), (63, 64), (66, 71))
    q += bezier((66, 71), (68, 81), (60, 85), (50, 84))
    d.polygon([pt(x, y) for x, y in q], fill=(0, 0, 0, 0))
    return _finish(im, size)


def icon_steps(size: int, color=CYAN) -> Image.Image:
    ss = 4
    im = _icon_canvas(size, ss)
    s = size * ss / 100.0

    def pt(x, y):
        return (x * s, y * s)

    def footprint(cx, cy, rot, scale=1.0):
        tmp = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.ellipse((pt(cx - 11 * scale, cy - 8 * scale), pt(cx + 11 * scale, cy + 26 * scale)), fill=color)
        for dx, dy, r in [(-11, -18, 4.5), (-4, -22, 4.2), (3, -21, 4.0), (9, -17, 3.6), (14, -11, 3.0)]:
            td.ellipse(
                (pt(cx + (dx - r) * scale, cy + (dy - r) * scale), pt(cx + (dx + r) * scale, cy + (dy + r) * scale)),
                fill=color,
            )
        return tmp.rotate(rot, resample=Image.BICUBIC, center=(cx * s, cy * s))

    im.alpha_composite(footprint(34, 52, -18, 1.0))
    im.alpha_composite(footprint(68, 40, 16, 0.92))
    return _finish(im, size)


def icon_heart(size: int, color=PINK) -> Image.Image:
    ss = 4
    im = _icon_canvas(size, ss)
    d = ImageDraw.Draw(im)
    s = size * ss / 100.0

    def pt(x, y):
        return (x * s, y * s)

    pts = []
    # classic heart curve
    for i in range(121):
        t = 2 * math.pi * i / 120
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append(pt(50 + x * 2.35, 47 - y * 2.35))
    d.polygon(pts, fill=color)
    # ECG notch (cut in background colour via transparent line)
    cut = Image.new("RGBA", im.size, (0, 0, 0, 0))
    cd = ImageDraw.Draw(cut)
    cd.line([pt(22, 50), pt(40, 50), pt(47, 36), pt(56, 64), pt(63, 50), pt(78, 50)], fill=color, width=int(6.5 * s), joint="curve")
    im.alpha_composite(cut)
    return _finish(im, size)


def icon_battery(size_w: int, size_h: int) -> Image.Image:
    ss = 4
    w, h = size_w * ss, size_h * ss
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bw, bh = int(w * 0.82), int(h * 0.78)
    y0 = (h - bh) // 2
    d.rounded_rectangle((1 * ss, y0, bw, y0 + bh), radius=int(2.4 * ss), outline=WHITE, width=int(1.6 * ss))
    d.rounded_rectangle((bw + 1 * ss, y0 + int(bh * 0.30), bw + int(3.2 * ss), y0 + int(bh * 0.70)), radius=int(1 * ss), fill=WHITE)
    pad = int(2.2 * ss)
    d.rounded_rectangle((1 * ss + pad, y0 + pad, 1 * ss + pad + int((bw - 2 * pad) * 0.68), y0 + bh - pad), radius=int(1.2 * ss), fill=CYAN_BRIGHT)
    return im.resize((size_w, size_h), Image.LANCZOS)


def icon_sun(size: int, color=CORAL) -> Image.Image:
    ss = 4
    im = _icon_canvas(size, ss)
    d = ImageDraw.Draw(im)
    s = size * ss / 100.0

    def pt(x, y):
        return (x * s, y * s)

    d.ellipse((pt(34, 34), pt(66, 66)), fill=color)
    for i in range(8):
        a = i * math.pi / 4
        r1, r2 = 27, 42
        d.line(
            [pt(50 + math.cos(a) * r1, 50 + math.sin(a) * r1), pt(50 + math.cos(a) * r2, 50 + math.sin(a) * r2)],
            fill=color,
            width=int(9 * s),
        )
    return _finish(im, size)


def icon_sparkle(size: int, color=CYAN) -> Image.Image:
    ss = 4
    im = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = size * ss / 2
    r = size * ss * 0.48
    r_in = r * 0.20
    pts = []
    for i in range(8):
        a = -math.pi / 2 + i * math.pi / 4
        rr = r if i % 2 == 0 else r_in
        pts.append((c + math.cos(a) * rr, c + math.sin(a) * rr))
    d.polygon(pts, fill=color)
    return im.resize((size, size), Image.LANCZOS)


def colorize(im: Image.Image, color) -> Image.Image:
    out = Image.new("RGBA", im.size, color)
    out.putalpha(im.getchannel("A"))
    return out


# --------------------------------------------------------------------------
# Glass / chamfer helpers
# --------------------------------------------------------------------------
def chamfer_poly(x0, y0, x1, y1, tl=0, tr=0, br=0, bl=0):
    pts = []
    # top edge
    pts.append((x0 + tl, y0))
    pts.append((x1 - tr, y0))
    if tr:
        pts.append((x1, y0 + tr))
    pts.append((x1, y1 - br))
    if br:
        pts.append((x1 - br, y1))
    pts.append((x0 + bl, y1))
    if bl:
        pts.append((x0, y1 - bl))
    pts.append((x0, y0 + tl))
    return pts


def add_shadow(canvas: Image.Image, poly, blur=9, dy=5, color=(2, 8, 22, 130)):
    ss = 2
    layer = Image.new("RGBA", (canvas.width * ss, canvas.height * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon([(x * ss, (y + dy) * ss) for x, y in poly], fill=color)
    layer = layer.resize(canvas.size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(layer)


def add_glass_panel(canvas: Image.Image, poly, top=(14, 28, 56, 182), bottom=(7, 14, 34, 196),
                    border_top=(170, 240, 255, 135), border_bottom=(120, 180, 255, 55),
                    border_w=1.25, accent=None):
    """Chamfered glass panel: vertical gradient clipped to polygon + gradient border."""
    ss = 4
    x0 = int(min(p[0] for p in poly))
    y0 = int(min(p[1] for p in poly))
    x1 = int(max(p[0] for p in poly)) + 1
    y1 = int(max(p[1] for p in poly)) + 1
    pw, ph = x1 - x0, y1 - y0

    mask = Image.new("L", (pw * ss, ph * ss), 0)
    ImageDraw.Draw(mask).polygon([((x - x0) * ss, (y - y0) * ss) for x, y in poly], fill=255)
    mask = mask.resize((pw, ph), Image.LANCZOS)

    grad = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    gp = grad.load()
    for yy in range(ph):
        t = yy / max(1, ph - 1)
        r = round(top[0] * (1 - t) + bottom[0] * t)
        g = round(top[1] * (1 - t) + bottom[1] * t)
        b = round(top[2] * (1 - t) + bottom[2] * t)
        a = round(top[3] * (1 - t) + bottom[3] * t)
        for xx in range(pw):
            gp[xx, yy] = (r, g, b, a)
    grad.putalpha(ImageChops.multiply(grad.getchannel("A"), mask))
    canvas.alpha_composite(grad, (x0, y0))

    # border: draw on 4x layer then downsample
    bmask = Image.new("L", (pw * ss, ph * ss), 0)
    bd = ImageDraw.Draw(bmask)
    bd.line([((x - x0) * ss, (y - y0) * ss) for x, y in poly] + [((poly[0][0] - x0) * ss, (poly[0][1] - y0) * ss)],
            fill=255, width=max(1, round(border_w * ss)), joint="curve")
    bmask = bmask.resize((pw, ph), Image.LANCZOS)

    border = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    bp = border.load()
    for yy in range(ph):
        t = yy / max(1, ph - 1)
        r = round(border_top[0] * (1 - t) + border_bottom[0] * t)
        g = round(border_top[1] * (1 - t) + border_bottom[1] * t)
        b = round(border_top[2] * (1 - t) + border_bottom[2] * t)
        a = round(border_top[3] * (1 - t) + border_bottom[3] * t)
        for xx in range(pw):
            bp[xx, yy] = (r, g, b, a)
    border.putalpha(ImageChops.multiply(border.getchannel("A"), bmask))
    canvas.alpha_composite(border, (x0, y0))

    if accent is not None:
        # short bright accent line along the top-left edge
        ac = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ad = ImageDraw.Draw(ac)
        ad.line(accent, fill=CYAN_BRIGHT, width=2)
        canvas.alpha_composite(ac)


def draw_gradient_polygon(canvas: Image.Image, poly, c0, c1, horizontal=True):
    ss = 4
    x0 = int(min(p[0] for p in poly))
    y0 = int(min(p[1] for p in poly))
    x1 = int(max(p[0] for p in poly)) + 1
    y1 = int(max(p[1] for p in poly)) + 1
    pw, ph = x1 - x0, y1 - y0
    mask = Image.new("L", (pw * ss, ph * ss), 0)
    ImageDraw.Draw(mask).polygon([((x - x0) * ss, (y - y0) * ss) for x, y in poly], fill=255)
    mask = mask.resize((pw, ph), Image.LANCZOS)
    grad = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    gp = grad.load()
    for yy in range(ph):
        for xx in range(pw):
            t = (xx / max(1, pw - 1)) if horizontal else (yy / max(1, ph - 1))
            gp[xx, yy] = tuple(round(c0[k] * (1 - t) + c1[k] * t) for k in range(4))
    grad.putalpha(ImageChops.multiply(grad.getchannel("A"), mask))
    canvas.alpha_composite(grad, (x0, y0))


def draw_text_spaced(draw: ImageDraw.ImageDraw, xy, text: str, fnt, fill, spacing=0.0):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + spacing


def text_spaced_width(draw: ImageDraw.ImageDraw, text: str, fnt, spacing=0.0) -> float:
    return sum(draw.textlength(ch, font=fnt) for ch in text) + spacing * max(0, len(text) - 1)


# --------------------------------------------------------------------------
# Background composition
# --------------------------------------------------------------------------
def compose_background(art_path: Path, font_dir: Path) -> Image.Image:
    raw = Image.open(art_path).convert("RGB")
    base = crop_cover(raw, W, H)
    # gentle modern anime color grade: a touch more saturation/contrast + airy bloom
    base = ImageEnhance.Color(base).enhance(1.06)
    base = ImageEnhance.Contrast(base).enhance(1.025)
    bloom = base.filter(ImageFilter.GaussianBlur(7))
    base = Image.blend(base, ImageChops.screen(base, bloom), 0.055).convert("RGBA")

    # subtle bottom navy gradient so the dock blends into the art (does not hide Shiroko)
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gp = grad.load()
    for y in range(H):
        if y < 300:
            continue
        t = (y - 300) / (H - 300)
        a = int(118 * (t ** 1.6))
        for x in range(W):
            gp[x, y] = (5, 12, 30, a)
    base.alpha_composite(grad)

    # tiny diagonal HUD tick marks at the far left edge (middle)
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    for i, (yy, ln, alpha) in enumerate([(150, 14, 190), (157, 8, 130), (164, 5, 90)]):
        dd.line([(12, yy), (12 + ln, yy)], fill=(103, 232, 249, alpha), width=2)
    base.alpha_composite(deco)

    # ---- SPORT button (top-left) ----
    sport_poly = [(20, 16), (112, 16), (102, 60), (10, 60)]
    add_shadow(base, sport_poly, blur=7, dy=4, color=(4, 12, 32, 150))
    draw_gradient_polygon(base, sport_poly, (34, 211, 238, 255), (59, 130, 246, 255), horizontal=True)
    # inner top highlight + crisp white border
    hl = Image.new("RGBA", (W * 4, H * 4), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.line([(21 * 4, 17.5 * 4), (110 * 4, 17.5 * 4)], fill=(255, 255, 255, 120), width=2 * 4)
    hd.line([(p[0] * 4, p[1] * 4) for p in sport_poly] + [(sport_poly[0][0] * 4, sport_poly[0][1] * 4)],
            fill=(255, 255, 255, 80), width=4, joint="curve")
    base.alpha_composite(hl.resize((W, H), Image.LANCZOS))
    ic_run = icon_running(24)
    base.alpha_composite(ic_run, (20, 26))
    d = ImageDraw.Draw(base)
    f_sport = font(font_dir, 19)
    d.text((49, 27), "运动", font=f_sport, fill=WHITE)
    # small chevron ">" on the right side
    ch = Image.new("RGBA", (W * 4, H * 4), (0, 0, 0, 0))
    cd = ImageDraw.Draw(ch)
    cd.line([(92 * 4, 32 * 4), (97 * 4, 38 * 4), (92 * 4, 44 * 4)], fill=(255, 255, 255, 235), width=int(2.6 * 4), joint="curve")
    base.alpha_composite(ch.resize((W, H), Image.LANCZOS))

    # ---- status pill (battery + weather) below sport ----
    pill_box = (10, 68, 138, 96)
    add_shadow(base, [(20, 68), (128, 68), (138, 78), (138, 86), (128, 96), (20, 96), (10, 86), (10, 78)], blur=5, dy=3, color=(4, 12, 32, 110))
    add_glass_panel(
        base,
        chamfer_poly(10, 68, 138, 96, tl=10, tr=10, br=10, bl=10),
        top=(16, 32, 62, 188), bottom=(8, 16, 38, 200),
        border_top=(190, 240, 255, 95), border_bottom=(120, 180, 255, 45), border_w=1.1,
    )
    base.alpha_composite(icon_battery(15, 10), (20, 77))
    base.alpha_composite(icon_sun(13), (84, 75))
    d = ImageDraw.Draw(base)
    d.line([(77, 75), (77, 89)], fill=(255, 255, 255, 55), width=1)
    # battery % and weather °C are live Lua labels (not baked here)

    # ---- clock card (top-right) ----
    clock_poly = chamfer_poly(150, 12, 330, 102, tr=12, bl=12)
    add_shadow(base, clock_poly, blur=9, dy=5, color=(3, 10, 28, 140))
    add_glass_panel(
        base, clock_poly,
        top=(13, 28, 58, 184), bottom=(6, 13, 32, 198),
        border_top=(170, 242, 255, 150), border_bottom=(120, 180, 255, 60), border_w=1.3,
        accent=[(162, 12), (232, 12)],
    )
    d = ImageDraw.Draw(base)
    f_micro = font(font_dir, 8)
    draw_text_spaced(d, (162, 17), "SHIROKO / ABYDOS", f_micro, CYAN, spacing=1.25)
    # small coral diamond at the right end of the micro row
    dd = ImageDraw.Draw(base)
    cx, cy = 316, 22
    dd.polygon([(cx, cy - 4), (cx + 4, cy), (cx, cy + 4), (cx - 4, cy)], fill=CORAL)

    # ---- settings button (bottom-left) ----
    add_shadow(base, [(33 + 23 * math.cos(a * math.pi / 12), 426 + 23 * math.sin(a * math.pi / 12)) for a in range(24)],
               blur=7, dy=4, color=(3, 10, 26, 140))
    add_glass_panel(
        base,
        [(33 + 23 * math.cos(a * math.pi / 24), 426 + 23 * math.sin(a * math.pi / 24)) for a in range(48)],
        top=(20, 40, 76, 218), bottom=(8, 16, 38, 228),
        border_top=(190, 245, 255, 155), border_bottom=(120, 180, 255, 70), border_w=1.3,
    )
    base.alpha_composite(icon_gear(23), (33 - 11, 426 - 12))
    # tiny cyan dot at bottom-right of the gear button
    dd = ImageDraw.Draw(base)
    dd.ellipse((49, 441, 54, 446), fill=CYAN_BRIGHT)

    # ---- activity dock (bottom-right) ----
    dock_poly = chamfer_poly(62, 382, 326, 470, tl=12, br=12)
    add_shadow(base, dock_poly, blur=10, dy=5, color=(2, 8, 22, 155))
    add_glass_panel(
        base, dock_poly,
        top=(12, 26, 54, 198), bottom=(5, 11, 28, 216),
        border_top=(170, 240, 255, 130), border_bottom=(110, 170, 255, 55), border_w=1.25,
        accent=[(74, 382), (132, 382)],
    )
    d = ImageDraw.Draw(base)
    # separators
    for sx in (150, 238):
        d.line([(sx, 396), (sx, 456)], fill=(255, 255, 255, 38), width=1)
    # accent coral tick at the dock top-right
    d.line([(296, 382), (318, 382)], fill=CORAL, width=2)

    # column header icons + micro labels
    base.alpha_composite(icon_steps(11), (76, 392))
    base.alpha_composite(icon_flame(11), (160, 392))
    base.alpha_composite(icon_heart(11), (248, 392))
    d = ImageDraw.Draw(base)
    f_label = font(font_dir, 9)
    draw_text_spaced(d, (90, 392), "STEPS", f_label, CYAN, spacing=1.05)
    draw_text_spaced(d, (174, 392), "KCAL", f_label, CORAL, spacing=1.05)
    draw_text_spaced(d, (262, 392), "BPM", f_label, PINK, spacing=1.05)

    # Chinese sub labels
    f_sub = font(font_dir, 10)
    d.text((76, 443), "步数", font=f_sub, fill=(190, 220, 248, 235))
    d.text((160, 443), "千卡", font=f_sub, fill=(190, 220, 248, 235))
    d.text((248, 443), "心率", font=f_sub, fill=(190, 220, 248, 235))

    # step goal track (Lua draws the live cyan fill on top)
    track = Image.new("RGBA", (W * 4, H * 4), (0, 0, 0, 0))
    td = ImageDraw.Draw(track)
    td.rounded_rectangle(
        (DOCK_STEP_TRACK_X * 4, DOCK_STEP_TRACK_Y * 4, (DOCK_STEP_TRACK_X + DOCK_STEP_TRACK_W) * 4, (DOCK_STEP_TRACK_Y + 4) * 4),
        radius=2 * 4, fill=(255, 255, 255, 48),
    )
    base.alpha_composite(track.resize((W, H), Image.LANCZOS))

    # sparkle stickers (modern anime accent) at safe empty spots
    base.alpha_composite(icon_sparkle(13, (103, 232, 249, 235)), (18, 110))
    base.alpha_composite(icon_sparkle(8, (255, 255, 255, 225)), (314, 168))
    dd = ImageDraw.Draw(base)
    dd.ellipse((312, 188, 317, 193), fill=CORAL)

    return base.convert("RGB")


def draw_glass_text_shadow(im: Image.Image, xy, text, fnt, fill, offset=(0, 2), blur=2.5, shadow_alpha=160):
    """Soft dark shadow behind preview text so it matches the glass-card readability."""
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((xy[0] + offset[0], xy[1] + offset[1]), text, font=fnt, fill=(2, 8, 22, shadow_alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    im.alpha_composite(layer)


def make_preview(bg: Image.Image, font_dir: Path, out_path: Path, sample=None):
    sample = sample or {
        "time": "16:42", "sec": ":50", "date": "12/28 SUN",
        "steps": "8654", "kcal": "328", "bpm": "72",
        "battery": "78%", "temp": "18°C", "pct": 100,
    }
    im = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(im)

    # status pill live labels (background leaves these slots empty)
    f_stat = font(font_dir, 12)
    d.text((39, 74), sample["battery"], font=f_stat, fill=WHITE)
    d.text((101, 74), sample["temp"], font=f_stat, fill=WHITE)

    # clock
    f_time = font(font_dir, 40)
    f_sec = font(font_dir, 17)
    f_date = font(font_dir, 13)
    t = sample["time"]
    tw = d.textlength(t, font=f_time)
    tx = CLOCK_RIGHT_TIME - tw
    draw_glass_text_shadow(im, (tx, CLOCK_TIME_Y), t, f_time, WHITE, blur=3)
    d = ImageDraw.Draw(im)
    d.text((tx, CLOCK_TIME_Y), t, font=f_time, fill=WHITE)
    d.text((CLOCK_SEC_X, CLOCK_SEC_Y), sample["sec"], font=f_sec, fill=CYAN)
    dt = sample["date"]
    dw = d.textlength(dt, font=f_date)
    d.text((CLOCK_RIGHT_DATE - dw, CLOCK_DATE_Y), dt, font=f_date, fill=SOFT)

    # dock values
    f_val = font(font_dir, 22)
    for x, val in zip(DOCK_COLS, (sample["steps"], sample["kcal"], sample["bpm"])):
        draw_glass_text_shadow(im, (x, DOCK_VALUE_Y), val, f_val, WHITE, blur=2)
        d = ImageDraw.Draw(im)
        d.text((x, DOCK_VALUE_Y), val, font=f_val, fill=WHITE)

    # steps progress fill (matches Lua Object)
    pct = max(0.0, min(100.0, float(sample.get("pct", 0))))
    fw = max(1, int(round(DOCK_STEP_TRACK_W * pct / 100.0)))
    bar = Image.new("RGBA", (W * 4, H * 4), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bar)
    bd.rounded_rectangle(
        (DOCK_STEP_TRACK_X * 4, DOCK_STEP_TRACK_Y * 4, (DOCK_STEP_TRACK_X + fw) * 4, (DOCK_STEP_TRACK_Y + 4) * 4),
        radius=2 * 4, fill=CYAN_BRIGHT,
    )
    im.alpha_composite(bar.resize((W, H), Image.LANCZOS))

    im.convert("RGB").save(out_path)


def make_diptych(p_black: Path, p_white: Path, out_path: Path, font_dir: Path):
    a = Image.open(p_black).convert("RGB")
    b = Image.open(p_white).convert("RGB")
    gap = 16
    pad = 16
    header = 48
    out = Image.new("RGB", (W * 2 + gap + pad * 2, H + pad * 2 + header), (8, 14, 30))
    out.paste(a, (pad, pad + header))
    out.paste(b, (pad + W + gap, pad + header))
    d = ImageDraw.Draw(out)
    f = font(font_dir, 17)
    for label, cx in (("黑袜", pad + W // 2), ("白袜", pad + W + gap + W // 2)):
        bb = d.textbbox((0, 0), label, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        d.text((cx - tw // 2 - bb[0], pad + (header - th) // 2 - bb[1]), label, font=f, fill=(235, 248, 255))
    out.save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--font-dir", type=Path, default=Path("/tmp/fonts"))
    args = ap.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    for key, label in (("black", "黑袜"), ("white", "白袜")):
        src = ASSETS / f"source_{key}.jpg"
        bg = compose_background(src, args.font_dir)
        bg_path = ASSETS / f"background_{key}.png"
        bg.save(bg_path)
        make_preview(bg, args.font_dir, ASSETS / f"preview_{key}.png")
        print("wrote", bg_path, ASSETS / f"preview_{key}.png")
    make_diptych(ASSETS / "preview_black.png", ASSETS / "preview_white.png", ASSETS / "preview.png", args.font_dir)
    print("wrote", ASSETS / "preview.png")

    # AOD preview is generated from the same deterministic code used by build_face.py
    import sys
    sys.path.insert(0, str(ROOT))
    import aod_design  # noqa: E402
    tpl = (ROOT / "base/n67_lua_face_template.bin").read_bytes()
    secs = aod_design.design_aod_sections(tpl)
    aod_im = aod_design.render_aod_preview(secs)
    aod_im.save(ASSETS / "preview_aod.png")
    stats = aod_design.aod_lit_stats(secs)
    print("wrote", ASSETS / "preview_aod.png", stats)


if __name__ == "__main__":
    main()
