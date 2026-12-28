#!/usr/bin/env python3
"""Generate SHIROKO NEO watchface backgrounds and preview assets.

Design v2 (after user feedback):
  * NO rectangular glass cards / frames / dock boxes.  The illustration stays
    clean; text and icons float directly on the art with feathered dark scrims
    for legibility.
  * All icons / metrics are arranged VERTICALLY in a slim rail on the left edge
    (over the SCALE building / railing, never over Shiroko's face or body):
        sport (icon only, circular cyan->blue button, no text)
        battery + weather rows
        STEPS + live progress bar
        KCAL
        BPM
        settings gear (icon only, bottom-left)
  * Top-right: floating micro wordmark, big white HH:MM, cyan :SS and
    MM/DD WWW date, right-aligned, with a soft feathered corner scrim (no box).

The two user-supplied Shiroko illustrations (black / white tights) remain the
full-bleed background.  Sample numbers are drawn only into preview_*.png;
on-device values are live Lua labels.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H = 336, 480
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

# Palette
NAVY = (8, 15, 34, 255)
WHITE = (255, 255, 255, 255)
CYAN = (103, 232, 249, 255)        # #67E8F9
CYAN_BRIGHT = (34, 211, 238, 255)  # #22D3EE
BLUE = (59, 130, 246, 255)         # #3B82F6
CORAL = (255, 138, 122, 255)       # #FF8A7A
PINK = (255, 154, 194, 255)        # #FF9AC2
SOFT = (216, 236, 255, 255)
LABEL = (214, 234, 252, 235)

# Layout constants shared with watchface.lua / build_face.py / verify_face.py
CLOCK_RIGHT_TIME = 294
CLOCK_RIGHT_DATE = 326
CLOCK_SEC_X = 298
CLOCK_TIME_Y = 24
CLOCK_SEC_Y = 45
CLOCK_DATE_Y = 76
CLOCK_MICRO_Y = 11

RAIL_VALUE_X = 8
STEPS_VALUE_Y = 151
KCAL_VALUE_Y = 213
BPM_VALUE_Y = 275
STEPS_HEADER_Y = 137
KCAL_HEADER_Y = 199
BPM_HEADER_Y = 261
DOCK_STEP_TRACK_X = 8
DOCK_STEP_TRACK_Y = 181
DOCK_STEP_TRACK_W = 54
DOCK_STEP_TRACK_H = 3
DOCK_COLS = (RAIL_VALUE_X, RAIL_VALUE_X, RAIL_VALUE_X)
DOCK_VALUE_YS = (STEPS_VALUE_Y, KCAL_VALUE_Y, BPM_VALUE_Y)

SPORT_CENTER = (36, 36)
SPORT_RADIUS = 22
GEAR_CENTER = (36, 438)
BATTERY_ICON_POS = (11, 77)
BATTERY_LABEL_POS = (33, 75)
WEATHER_ICON_POS = (12, 101)
WEATHER_LABEL_POS = (33, 100)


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
# Vector icons (4x supersampled)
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
    for i in range(121):
        t = 2 * math.pi * i / 120
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append(pt(50 + x * 2.35, 47 - y * 2.35))
    d.polygon(pts, fill=color)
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


def add_icon_shadow(canvas: Image.Image, icon: Image.Image, pos, blur=2.2, offset=(1, 2), alpha=170):
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sh.alpha_composite(colorize(icon, (2, 8, 22, alpha)), (pos[0] + offset[0], pos[1] + offset[1]))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))


def draw_text_spaced(draw: ImageDraw.ImageDraw, xy, text: str, fnt, fill, spacing=0.0):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + spacing


def text_spaced_width(draw: ImageDraw.ImageDraw, text: str, fnt, spacing=0.0) -> float:
    return sum(draw.textlength(ch, font=fnt) for ch in text) + spacing * max(0, len(text) - 1)


def draw_circle_gradient(canvas: Image.Image, cx: int, cy: int, r: int, c0, c1):
    ss = 4
    d = 2 * r + 2
    mask = Image.new("L", (d * ss, d * ss), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse((ss, ss, (d - 1) * ss, (d - 1) * ss), fill=255)
    mask = mask.resize((d, d), Image.LANCZOS)
    grad = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    gp = grad.load()
    for yy in range(d):
        for xx in range(d):
            t = (xx + yy) / (2 * (d - 1))
            gp[xx, yy] = tuple(round(c0[k] * (1 - t) + c1[k] * t) for k in range(4))
    grad.putalpha(ImageChops.multiply(grad.getchannel("A"), mask))
    canvas.alpha_composite(grad, (cx - r - 1, cy - r - 1))


# --------------------------------------------------------------------------
# Background composition
# --------------------------------------------------------------------------
def compose_background(art_path: Path, font_dir: Path) -> Image.Image:
    raw = Image.open(art_path).convert("RGB")
    base = crop_cover(raw, W, H)
    # gentle modern anime color grade: crisp illustration, slightly more vivid sky
    base = ImageEnhance.Color(base).enhance(1.07)
    base = ImageEnhance.Contrast(base).enhance(1.03)
    bloom = base.filter(ImageFilter.GaussianBlur(7))
    base = Image.blend(base, ImageChops.screen(base, bloom), 0.055).convert("RGBA")

    # ---- feathered scrims (NO boxes, no hard edges) for floating text legibility ----
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sp = scrim.load()
    for y in range(H):
        for x in range(W):
            a = 0
            # left edge rail scrim: strongest at x=0, fades out smoothly by x~88
            if x < 90:
                t = 1.0 - x / 90.0
                a = max(a, int(126 * (t ** 1.65)))
            # top-right corner scrim: soft ellipse behind the floating clock/date
            dx = (x - 332) / 205.0
            dy = (y - 22) / 124.0
            d2 = dx * dx + dy * dy
            if d2 < 1.0:
                a = max(a, int(168 * ((1.0 - d2) ** 1.35)))
            # tiny bottom-left scrim for the plain gear icon
            dx2 = (x - 32) / 72.0
            dy2 = (y - 440) / 58.0
            d3 = dx2 * dx2 + dy2 * dy2
            if d3 < 1.0:
                a = max(a, int(88 * ((1.0 - d3) ** 1.4)))
            if a > 0:
                sp[x, y] = (4, 10, 26, a)
    base.alpha_composite(scrim)

    # ---- SPORT: icon-only circular cyan->blue button (no text, no box) ----
    cx, cy = SPORT_CENTER
    r = SPORT_RADIUS
    # soft cyan outer glow + dark drop shadow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((cx - r - 5, cy - r - 5, cx + r + 5, cy + r + 5), fill=(34, 211, 238, 52))
    base.alpha_composite(glow.filter(ImageFilter.GaussianBlur(5)))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse((cx - r, cy - r + 4, cx + r, cy + r + 4), fill=(2, 8, 22, 135))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    # semi-transparent cyan->blue circle (illustration stays visible through it)
    draw_circle_gradient(base, cx, cy, r, (34, 211, 238, 132), (59, 130, 246, 100))
    # small top-left highlight arc for a clean glossy look
    hl = Image.new("RGBA", (W * 4, H * 4), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.arc([(cx - r + 3) * 4, (cy - r + 3) * 4, (cx + r - 3) * 4, (cy + r - 3) * 4], 205, 275, fill=(255, 255, 255, 150), width=2 * 4)
    base.alpha_composite(hl.resize((W, H), Image.LANCZOS))
    ic_run = icon_running(27)
    add_icon_shadow(base, ic_run, (cx - 13, cy - 13), blur=1.8, offset=(0, 1), alpha=120)
    base.alpha_composite(ic_run, (cx - 13, cy - 13))

    # ---- battery + weather rows (icon + live text, no pill) ----
    base.alpha_composite(icon_battery(16, 11), BATTERY_ICON_POS)
    base.alpha_composite(icon_sun(14), WEATHER_ICON_POS)

    # ---- vertical metric rail: icons + static Chinese labels ----
    d = ImageDraw.Draw(base)
    f_lbl = font(font_dir, 10)
    base.alpha_composite(icon_steps(14), (10, STEPS_HEADER_Y - 1))
    base.alpha_composite(icon_flame(14), (10, KCAL_HEADER_Y - 1))
    base.alpha_composite(icon_heart(14), (10, BPM_HEADER_Y - 1))
    d = ImageDraw.Draw(base)
    d.text((28, STEPS_HEADER_Y), "步数", font=f_lbl, fill=LABEL)
    d.text((28, KCAL_HEADER_Y), "千卡", font=f_lbl, fill=LABEL)
    d.text((28, BPM_HEADER_Y), "心率", font=f_lbl, fill=LABEL)

    # step-goal track (thin, no frame; Lua draws the live cyan fill on top)
    track = Image.new("RGBA", (W * 4, H * 4), (0, 0, 0, 0))
    td = ImageDraw.Draw(track)
    td.rounded_rectangle(
        (DOCK_STEP_TRACK_X * 4, DOCK_STEP_TRACK_Y * 4,
         (DOCK_STEP_TRACK_X + DOCK_STEP_TRACK_W) * 4, (DOCK_STEP_TRACK_Y + DOCK_STEP_TRACK_H) * 4),
        radius=int(1.5 * 4), fill=(255, 255, 255, 62),
    )
    base.alpha_composite(track.resize((W, H), Image.LANCZOS))

    # ---- settings gear: plain white icon with glow/shadow, no circle/box ----
    gcx, gcy = GEAR_CENTER
    ic_gear = icon_gear(27)
    gpos = (gcx - 13, gcy - 14)
    add_icon_shadow(base, ic_gear, gpos, blur=2.4, offset=(1, 2), alpha=190)
    base.alpha_composite(ic_gear, gpos)
    d = ImageDraw.Draw(base)
    d.ellipse((gcx + 14, gcy + 13, gcx + 18, gcy + 17), fill=CYAN_BRIGHT)

    # ---- top-right micro wordmark (static, no box) ----
    f_micro = font(font_dir, 8)
    micro = "SHIROKO / ABYDOS"
    mw = text_spaced_width(d, micro, f_micro, 1.25)
    # soft shadow behind micro text for sky legibility
    micro_right = CLOCK_RIGHT_DATE - 12
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    draw_text_spaced(sd, (micro_right - mw + 1, CLOCK_MICRO_Y + 1), micro, f_micro, (2, 8, 22, 190), spacing=1.25)
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(1.6)))
    d = ImageDraw.Draw(base)
    draw_text_spaced(d, (micro_right - mw, CLOCK_MICRO_Y), micro, f_micro, CYAN, spacing=1.25)
    # tiny coral diamond at the right end of the micro row
    cx2, cy2 = CLOCK_RIGHT_DATE - 4, CLOCK_MICRO_Y + 5
    d.polygon([(cx2, cy2 - 4), (cx2 + 4, cy2), (cx2, cy2 + 4), (cx2 - 4, cy2)], fill=CORAL)

    # ---- tiny sparkle stickers on the empty right edge (do not cover the character) ----
    base.alpha_composite(icon_sparkle(10, (103, 232, 249, 235)), (317, 208))
    d = ImageDraw.Draw(base)
    d.ellipse((316, 226, 321, 231), fill=CORAL)

    return base.convert("RGB")


def make_preview(bg: Image.Image, font_dir: Path, out_path: Path, sample=None):
    sample = sample or {
        "time": "16:42", "sec": ":50", "date": "12/28 SUN",
        "steps": "8654", "kcal": "328", "bpm": "72",
        "battery": "78%", "temp": "18°C", "pct": 100,
    }
    im = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(im)

    # battery + weather live labels (background leaves these slots empty)
    f_stat = font(font_dir, 12)
    d.text(BATTERY_LABEL_POS, sample["battery"], font=f_stat, fill=WHITE)
    d.text(WEATHER_LABEL_POS, sample["temp"], font=f_stat, fill=WHITE)

    # floating clock cluster (no box)
    f_time = font(font_dir, 40)
    f_sec = font(font_dir, 17)
    f_date = font(font_dir, 13)
    t = sample["time"]
    tw = d.textlength(t, font=f_time)
    tx = CLOCK_RIGHT_TIME - tw
    d.text((tx, CLOCK_TIME_Y), t, font=f_time, fill=WHITE)
    d.text((CLOCK_SEC_X, CLOCK_SEC_Y), sample["sec"], font=f_sec, fill=CYAN)
    dt = sample["date"]
    dw = d.textlength(dt, font=f_date)
    d.text((CLOCK_RIGHT_DATE - dw, CLOCK_DATE_Y), dt, font=f_date, fill=SOFT)

    # vertical rail values
    f_val = font(font_dir, 22)
    for y, val in zip(DOCK_VALUE_YS, (sample["steps"], sample["kcal"], sample["bpm"])):
        d.text((RAIL_VALUE_X, y), val, font=f_val, fill=WHITE)

    # step progress fill (matches Lua Object)
    pct = max(0.0, min(100.0, float(sample.get("pct", 0))))
    fw = max(1, int(round(DOCK_STEP_TRACK_W * pct / 100.0)))
    bar = Image.new("RGBA", (W * 4, H * 4), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bar)
    bd.rounded_rectangle(
        (DOCK_STEP_TRACK_X * 4, DOCK_STEP_TRACK_Y * 4,
         (DOCK_STEP_TRACK_X + fw) * 4, (DOCK_STEP_TRACK_Y + DOCK_STEP_TRACK_H) * 4),
        radius=int(1.5 * 4), fill=CYAN_BRIGHT,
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
    for key in ("black", "white"):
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
