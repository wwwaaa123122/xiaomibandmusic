#!/usr/bin/env python3
"""Custom AOD design for SHIROKO NEO (n67 / 336x480).

Concept: "night halo neon" -- a horizontal neon-tube 7-segment HH:MM framed by
Shiroko's broken halo ring, a SHIROKO / ABYDOS micro wordmark, and a chamfered
date badge (coral pixel digits + cyan weekday).  Everything is generated
deterministically with Pillow primitives (no external fonts), dimmed for AMOLED
and kept well below the AOD lit-pixel budget.

Native AOD tables used:
  Sec[0] elements : static full-screen overlay, hour, minute, month, slash, day, weekday
  Sec[2] images   : overlay 0x02000010 (336x480) + slash 0x02000011 (10x24)
  Sec[3] lists    : hour (10), minute (10), date (10), weekday (7)
  Sec[7] widgets  : 0x07000003 hour, 04 minute, 05 month, 06 day, 18 weekday
"""
from __future__ import annotations

import math
import struct
from PIL import Image, ImageDraw

AOD_FACE_OFF = 0x148
AOD_DIM_FACTOR = 0.62
AOD_MAX_RGB = 158

# Final dimmed colours (already multiplied by AOD_DIM_FACTOR, max channel 158)
CYAN = (43, 146, 158)       # neon tube time / halo
CYAN_SOFT = (28, 88, 98)    # wordmark
CYAN_DIM = (18, 56, 66)     # halo ring
CYAN_FAINT = (10, 34, 42)   # halo inner arcs / ticks
CORAL = (158, 86, 76)       # date digits / accent
PINK = (158, 96, 120)       # small bottom accent
BLUE_DIM = (52, 78, 100)    # ABYDOS micro text
BLACK = (0, 0, 0)

# Geometry
DIGIT_W, DIGIT_H = 60, 104
DATE_W, DATE_H = 22, 30
WEEKDAY_W, WEEKDAY_H = 42, 16
SLASH_W, SLASH_H = 10, 24

TIME_Y = 142
TIME_X = (32, 182)  # hour widget x, minute widget x (each renders 2 digits, stride 62)
DATE_Y = 340
DATE_X = (84, 110, 150, 176)  # month widget x, day widget x (each renders 2 digits, stride 24)
SLASH_POS = (136, 343)
WEEKDAY_POS = (212, 347)
OVERLAY_POS = (0, 0)
RING_CENTER = (168, 194)

# Template EIDs
EID_HOUR_WIDGET = 0x07000003
EID_MINUTE_WIDGET = 0x07000004
EID_MONTH_WIDGET = 0x07000005
EID_DAY_WIDGET = 0x07000006
EID_WEEKDAY_WIDGET = 0x07000018
EID_HOUR_LIST = 0x03000007
EID_MINUTE_LIST = 0x03000008
EID_DATE_LIST = 0x03000009
EID_WEEKDAY_LIST = 0x0300000A
EID_OVERLAY_IMAGE = 0x02000010
EID_SLASH_IMAGE = 0x02000011

WEEKDAYS = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")

# 5x7 bitmap glyphs (digits + letters used by weekday/wordmark)
GLYPHS = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    " ": ["00000"] * 7,
}


# --------------------------------------------------------------------------
# Encoding helpers (n67 RLE list / 0x410 image)
# --------------------------------------------------------------------------
def rle_compress_lvgl(data: bytes) -> bytes:
    out = bytearray()
    n = len(data)
    i = 0

    def run_len(pos: int) -> int:
        r = 1
        while pos + r < n and r < 127 and data[pos + r] == data[pos]:
            r += 1
        return r

    while i < n:
        r = run_len(i)
        if r >= 16:
            out.append(r)
            out.append(data[i])
            i += r
        else:
            start = i
            lit = 0
            while i < n and lit < 127:
                r = run_len(i)
                if r >= 16 and lit > 0:
                    break
                i += 1
                lit += 1
            out.append(0x80 | lit)
            out.extend(data[start : start + lit])
    return bytes(out)


def encode_stream(raw: bytes) -> bytes:
    return b"\xe0\x21\xa5\x5a" + struct.pack("<I", 1 | (len(raw) << 4)) + rle_compress_lvgl(raw)


def quantize_rgb_256(im: Image.Image) -> tuple[bytes, bytes, tuple[int, int]]:
    rgb = im.convert("RGB")
    w, h = rgb.size
    q = rgb.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    pal = list(q.getpalette()[: 256 * 3])
    pal += [0] * (256 * 3 - len(pal))
    out_pal = bytearray()
    for i in range(256):
        r, g, b = pal[i * 3], pal[i * 3 + 1], pal[i * 3 + 2]
        out_pal += bytes((b, g, r, 255))
    return bytes(out_pal), q.tobytes(), (w, h)


def encode_list_rgb(images: list[Image.Image]) -> bytes:
    if not images:
        raise ValueError("empty image list")
    w, h = images[0].size
    if any(im.size != (w, h) for im in images):
        raise ValueError("all images in a list must have the same size")
    streams = []
    for im in images:
        pal, idx, (iw, ih) = quantize_rgb_256(im)
        if (iw, ih) != (w, h):
            raise ValueError("unexpected size")
        streams.append(encode_stream(pal + idx))
    lens = [len(s) for s in streams]
    return (
        bytes((0x10, len(images), 4, 0))
        + struct.pack("<HH", w, h)
        + struct.pack("<I", sum(lens))
        + struct.pack(f"<{len(lens)}I", *lens)
        + b"".join(streams)
    )


def encode_410_rgb(im: Image.Image) -> bytes:
    pal, idx, (w, h) = quantize_rgb_256(im)
    raw = pal + idx
    stream = encode_stream(raw)
    return struct.pack("<III", 0x00000410, w | (h << 16), len(stream)) + stream


# --------------------------------------------------------------------------
# Drawing primitives
# --------------------------------------------------------------------------
def clamp_rgb(im: Image.Image, limit: int = AOD_MAX_RGB) -> Image.Image:
    """Clamp LANCZOS ringing so no AOD pixel exceeds the dimmed palette cap."""
    return im.point(lambda v: min(v, limit))


def draw_bitmap_text(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, scale: int, color, spacing: int | None = None):
    """Draw 5x7 bitmap text with top-left (x,y). spacing is in pixels between glyphs."""
    if spacing is None:
        spacing = scale
    cx = x
    for ch in text:
        rows = GLYPHS[ch]
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    draw.rectangle(
                        (cx + rx * scale, y + ry * scale, cx + (rx + 1) * scale - 1, y + (ry + 1) * scale - 1),
                        fill=color,
                    )
        cx += 5 * scale + spacing


def bitmap_text_width(text: str, scale: int, spacing: int | None = None) -> int:
    if spacing is None:
        spacing = scale
    return len(text) * 5 * scale + max(0, len(text) - 1) * spacing


# 7-segment neon-tube digits
SEGMENTS = {
    "0": "abcdef",
    "1": "bc",
    "2": "abged",
    "3": "abgcd",
    "4": "fgbc",
    "5": "afgcd",
    "6": "afgecd",
    "7": "abc",
    "8": "abcdefg",
    "9": "abfgcd",
}

# Segment endpoints in the 60x104 digit box (drawn as round-capped capsules)
SEG_GEOM = {
    "a": ((17, 9), (43, 9)),
    "g": ((17, 52), (43, 52)),
    "d": ((17, 95), (43, 95)),
    "f": ((10, 17), (10, 44)),
    "b": ((50, 17), (50, 44)),
    "e": ((10, 60), (10, 87)),
    "c": ((50, 60), (50, 87)),
}


def draw_neon_digit(digit: str, ss: int = 4) -> Image.Image:
    """Hollow neon-tube 7-segment digit on black (60x104)."""
    w, h = DIGIT_W, DIGIT_H
    im = Image.new("RGB", (w * ss, h * ss), BLACK)
    d = ImageDraw.Draw(im)
    if digit == "1":
        # Custom centered '1' with a flag + base so it sits balanced between neighbours.
        geom = [((21, 24), (30, 15)), ((30, 15), (30, 89)), ((20, 90), (40, 90))]
    else:
        geom = [SEG_GEOM[s] for s in SEGMENTS[digit]]
    outer_r = 5.8 * ss
    inner_r = 2.65 * ss
    for (x0, y0), (x1, y1) in geom:
        x0, y0, x1, y1 = x0 * ss, y0 * ss, x1 * ss, y1 * ss
        d.line([(x0, y0), (x1, y1)], fill=CYAN, width=int(round(outer_r * 2)))
        d.ellipse((x0 - outer_r, y0 - outer_r, x0 + outer_r, y0 + outer_r), fill=CYAN)
        d.ellipse((x1 - outer_r, y1 - outer_r, x1 + outer_r, y1 + outer_r), fill=CYAN)
    # carve hollow inner tube so adjacent segments merge into one neon outline
    for (x0, y0), (x1, y1) in geom:
        x0, y0, x1, y1 = x0 * ss, y0 * ss, x1 * ss, y1 * ss
        d.line([(x0, y0), (x1, y1)], fill=BLACK, width=int(round(inner_r * 2)))
        d.ellipse((x0 - inner_r, y0 - inner_r, x0 + inner_r, y0 + inner_r), fill=BLACK)
        d.ellipse((x1 - inner_r, y1 - inner_r, x1 + inner_r, y1 + inner_r), fill=BLACK)
    return clamp_rgb(im.resize((w, h), Image.LANCZOS))


def make_digit_list(kind: str) -> bytes:
    if kind == "time":
        imgs = [draw_neon_digit(str(d)) for d in range(10)]
    elif kind == "date":
        imgs = []
        for d in range(10):
            im = Image.new("RGB", (DATE_W, DATE_H), BLACK)
            dr = ImageDraw.Draw(im)
            draw_bitmap_text(dr, 1, 1, str(d), 4, CORAL, spacing=0)
            imgs.append(im)
    else:
        raise ValueError(kind)
    return encode_list_rgb(imgs)


def make_weekday_list() -> bytes:
    imgs = []
    for text in WEEKDAYS:
        im = Image.new("RGB", (WEEKDAY_W, WEEKDAY_H), BLACK)
        dr = ImageDraw.Draw(im)
        tw = bitmap_text_width(text, 2, 2)
        draw_bitmap_text(dr, (WEEKDAY_W - tw) // 2, 1, text, 2, CYAN, spacing=2)
        imgs.append(im)
    return encode_list_rgb(imgs)


def make_slash_image() -> Image.Image:
    im = Image.new("RGB", (SLASH_W, SLASH_H), BLACK)
    dr = ImageDraw.Draw(im)
    # small coral slash built from 2px blocks (crisp pixel look)
    for i in range(12):
        y = 3 + i * 1.5
        x = 7.5 - i * 0.5
        dr.rectangle((round(x), round(y), round(x) + 1, round(y) + 2), fill=CORAL)
    return im


def make_static_overlay() -> Image.Image:
    """336x480 full-screen AOD decoration (black background, no digits)."""
    ss = 4
    w, h = 336 * ss, 480 * ss
    im = Image.new("RGB", (w, h), BLACK)
    d = ImageDraw.Draw(im)

    def S(v):
        return int(round(v * ss))

    # ---- top micro wordmark: lines + SHIROKO + ABYDOS + coral diamonds ----
    f_word = "SHIROKO"
    fw = bitmap_text_width(f_word, 2, 3)
    wx = (336 - fw) // 2
    draw_bitmap_text(d, S(wx), S(56), f_word, 2 * ss, CYAN_SOFT, spacing=3 * ss)
    sub = "ABYDOS // 02"
    sw = bitmap_text_width(sub, 1, 2)
    draw_bitmap_text(d, S((336 - sw) // 2), S(80), sub, 1 * ss, BLUE_DIM, spacing=2 * ss)
    # flanking lines + ticks
    for x0, x1 in ((58, 108), (228, 278)):
        d.line([(S(x0), S(64)), (S(x1), S(64))], fill=CYAN_SOFT, width=S(1.2))
        d.line([(S(x1 if x0 < 168 else x0), S(60)), (S(x1 if x0 < 168 else x0), S(68))], fill=CYAN, width=S(1.6))
    # coral diamonds at both ends
    for cx, cy in ((48, 64), (288, 64)):
        r = 4
        d.polygon([(S(cx), S(cy - r)), (S(cx + r), S(cy)), (S(cx), S(cy + r)), (S(cx - r), S(cy))], fill=CORAL)

    # ---- Shiroko broken halo ring behind the time ----
    cx, cy = RING_CENTER
    # arcs: (radius, start_deg, end_deg, colour, width)
    arcs = [
        (100, 106, 254, CYAN_DIM, 2.0),   # outer left arc
        (100, -74, 74, CYAN_DIM, 2.0),    # outer right arc
        (74, 214, 326, CYAN_FAINT, 2.0),  # inner top arc
        (74, 34, 146, CYAN_FAINT, 2.0),   # inner bottom arc
        (112, 160, 200, CYAN_FAINT, 1.5), # outer top-left accent
        (112, -20, 20, CYAN_FAINT, 1.5),  # outer right accent
    ]
    for r, a0, a1, col, lw in arcs:
        d.arc([S(cx - r), S(cy - r), S(cx + r), S(cy + r)], start=a0, end=a1, fill=col, width=S(lw))
    # crosshair ticks left/right + small diamond nodes
    for dx in (-1, 1):
        d.line([(S(cx + dx * 100), S(cy)), (S(cx + dx * 114), S(cy))], fill=CYAN_DIM, width=S(2))
        nx, ny = cx + dx * 120, cy
        r = 3.5
        d.polygon([(S(nx), S(ny - r)), (S(nx + r), S(ny)), (S(nx), S(ny + r)), (S(nx - r), S(ny))], fill=CYAN)
    # top/bottom short ticks
    d.line([(S(cx), S(cy - 114)), (S(cx), S(cy - 106))], fill=CYAN_DIM, width=S(2))
    d.line([(S(cx), S(cy + 106)), (S(cx), S(cy + 116))], fill=CYAN_DIM, width=S(2))

    # ---- time colon (two hollow rounded squares, same neon language) ----
    for yy in (170, 208):
        x0, y0 = 163, yy
        d.rounded_rectangle((S(x0), S(y0), S(x0 + 10), S(y0 + 10)), radius=S(2.2), fill=CYAN)
        d.rounded_rectangle((S(x0 + 2.5), S(y0 + 2.5), S(x0 + 7.5), S(y0 + 7.5)), radius=S(1.0), fill=BLACK)

    # ---- date badge (chamfered outline) ----
    bx0, by0, bx1, by1 = 68, 332, 268, 372
    cut = 9
    poly = [
        (S(bx0 + cut), S(by0)), (S(bx1), S(by0)), (S(bx1), S(by1 - cut)),
        (S(bx1 - cut), S(by1)), (S(bx0), S(by1)), (S(bx0), S(by0 + cut)),
    ]
    d.line(poly + [poly[0]], fill=(30, 92, 104), width=S(1.6), joint="curve")
    # coral accent segment on the left edge + small cyan tick on top-right
    d.line([(S(bx0), S(by0 + cut + 1)), (S(bx0), S(by1 - 10))], fill=CORAL, width=S(2.4))
    d.line([(S(bx1 - 26), S(by0)), (S(bx1 - 6), S(by0))], fill=CYAN, width=S(2.0))

    # ---- bottom micro accent: three short bars + tiny AOD label ----
    y = 394
    bars = [(142, 12, CYAN), (158, 6, CORAL), (168, 4, PINK), (176, 18, CYAN_DIM)]
    for x0, ln, col in bars:
        d.rounded_rectangle((S(x0), S(y), S(x0 + ln), S(y + 2)), radius=S(1), fill=col)
    label = "AOD"
    lw = bitmap_text_width(label, 1, 2)
    draw_bitmap_text(d, S((336 - lw) // 2), S(404), label, 1 * ss, (40, 76, 92), spacing=2 * ss)

    return clamp_rgb(im.resize((336, 480), Image.LANCZOS))


# --------------------------------------------------------------------------
# Section assembly
# --------------------------------------------------------------------------
def _elem_payload(target: int, x: int, y: int) -> bytes:
    return struct.pack("<IhhII", target, x, y, 0, 0)


def design_aod_sections(tpl: bytes, aod_face_off: int = AOD_FACE_OFF) -> dict[int, list[tuple[int, int, bytes]]]:
    """Return designed AOD sections {0, 2, 3, 7} as (eid, res, payload) rows."""
    sections: dict[int, list[tuple[int, int, bytes]]] = {}
    for s in range(10):
        cnt, off = struct.unpack_from("<II", tpl, aod_face_off + 8 + s * 8)
        rows = []
        for j in range(cnt):
            eid, res, po, ps = struct.unpack_from("<4I", tpl, off + j * 16)
            rows.append((eid, res, bytes(tpl[po : po + ps])))
        sections[s] = rows

    widgets = {row[0]: row[2] for row in sections[7]}
    for eid in (EID_HOUR_WIDGET, EID_MINUTE_WIDGET, EID_MONTH_WIDGET, EID_DAY_WIDGET, EID_WEEKDAY_WIDGET):
        if eid not in widgets:
            raise ValueError(f"template missing AOD widget {hex(eid)}")

    time_list = make_digit_list("time")
    date_list = make_digit_list("date")
    weekday_list = make_weekday_list()
    overlay = encode_410_rgb(make_static_overlay())
    slash_img = encode_410_rgb(make_slash_image())

    elements = [
        (EID_OVERLAY_IMAGE, *OVERLAY_POS),
        (EID_HOUR_WIDGET, TIME_X[0], TIME_Y),
        (EID_MINUTE_WIDGET, TIME_X[1], TIME_Y),
        (EID_MONTH_WIDGET, DATE_X[0], DATE_Y),
        (EID_SLASH_IMAGE, *SLASH_POS),
        (EID_DAY_WIDGET, DATE_X[2], DATE_Y),
        (EID_WEEKDAY_WIDGET, *WEEKDAY_POS),
    ]
    sec0 = [(idx, 0, _elem_payload(target, x, y)) for idx, (target, x, y) in enumerate(elements)]
    sec2 = [
        (EID_OVERLAY_IMAGE, 0, overlay),
        (EID_SLASH_IMAGE, 0, slash_img),
    ]
    sec3 = [
        (EID_HOUR_LIST, 0, time_list),
        (EID_MINUTE_LIST, 0, time_list),
        (EID_DATE_LIST, 0, date_list),
        (EID_WEEKDAY_LIST, 0, weekday_list),
    ]
    sec7 = [
        (eid, 0, widgets[eid])
        for eid in (EID_HOUR_WIDGET, EID_MINUTE_WIDGET, EID_MONTH_WIDGET, EID_DAY_WIDGET, EID_WEEKDAY_WIDGET)
    ]
    return {0: sec0, 2: sec2, 3: sec3, 7: sec7}


# --------------------------------------------------------------------------
# Preview / analysis
# --------------------------------------------------------------------------
def _list_images(payload: bytes) -> list[Image.Image]:
    assert payload[0] == 0x10
    count = payload[1]
    w, h = struct.unpack_from("<HH", payload, 4)
    lens = struct.unpack_from(f"<{count}I", payload, 12)
    pos = 12 + 4 * count
    imgs = []
    for ln in lens:
        stream = payload[pos : pos + ln]
        pos += ln
        magic, hdr = struct.unpack_from("<II", stream, 0)
        assert magic == 0x5AA521E0
        blksize, rawlen = hdr & 0xF, hdr >> 4
        assert blksize == 1
        out = bytearray()
        p = 8
        while p < len(stream):
            ctrl = stream[p]
            p += 1
            if ctrl & 0x80:
                n = ctrl & 0x7F
                out.extend(stream[p : p + n])
                p += n
            else:
                out.extend(stream[p : p + 1] * ctrl)
                p += 1
        assert len(out) == rawlen == 1024 + w * h
        pal, idx = out[:1024], out[1024:]
        rgba = bytearray(w * h * 4)
        for i, pi in enumerate(idx):
            b, g, r, a = pal[pi * 4 : pi * 4 + 4]
            rgba[i * 4 : i * 4 + 4] = bytes((r, g, b, a))
        imgs.append(Image.frombytes("RGBA", (w, h), bytes(rgba)).convert("RGB"))
    assert pos == len(payload)
    return imgs


def _decode_410_rgb(blob: bytes) -> Image.Image:
    fmt, dims, ln = struct.unpack_from("<III", blob, 0)
    assert fmt == 0x410
    w, h = dims & 0xFFFF, dims >> 16
    stream = blob[12 : 12 + ln]
    magic, hdr = struct.unpack_from("<II", stream, 0)
    assert magic == 0x5AA521E0
    rawlen = hdr >> 4
    out = bytearray()
    p = 8
    while p < len(stream):
        ctrl = stream[p]
        p += 1
        if ctrl & 0x80:
            n = ctrl & 0x7F
            out.extend(stream[p : p + n])
            p += n
        else:
            out.extend(stream[p : p + 1] * ctrl)
            p += 1
    assert len(out) == rawlen == 1024 + w * h
    pal, idx = out[:1024], out[1024:]
    rgba = bytearray(w * h * 4)
    for i, pi in enumerate(idx):
        b, g, r, a = pal[pi * 4 : pi * 4 + 4]
        rgba[i * 4 : i * 4 + 4] = bytes((r, g, b, a))
    return Image.frombytes("RGBA", (w, h), bytes(rgba)).convert("RGB")


def render_aod_preview(sections: dict[int, list[tuple[int, int, bytes]]], hour="23", minute="50", month="12", day="28", weekday=0) -> Image.Image:
    """Composite a realistic AOD frame from designed sections (for docs / tests)."""
    canvas = Image.new("RGB", (336, 480), BLACK)
    sec0 = {eid: (x, y) for eid, x, y in [struct.unpack_from("<Ihh", p, 0) for _e, _r, p in sections[0]]}
    sec2 = {eid: payload for eid, _r, payload in sections[2]}
    sec3 = {eid: payload for eid, _r, payload in sections[3]}

    def paste(payload, pos):
        im = _decode_410_rgb(payload)
        canvas.paste(im, pos)

    # static overlay first
    paste(sec2[EID_OVERLAY_IMAGE], sec0[EID_OVERLAY_IMAGE])
    # time digits
    hd = _list_images(sec3[EID_HOUR_LIST])
    md = _list_images(sec3[EID_MINUTE_LIST])
    dd = _list_images(sec3[EID_DATE_LIST])
    wd = _list_images(sec3[EID_WEEKDAY_LIST])
    paste(sec2[EID_SLASH_IMAGE], sec0[EID_SLASH_IMAGE])
    # each 2-digit widget draws tens at x and ones at x + digit_width + 2
    x, y = sec0[EID_HOUR_WIDGET]
    canvas.paste(hd[int(hour[0])], (x, y))
    canvas.paste(hd[int(hour[1])], (x + DIGIT_W + 2, y))
    x, y = sec0[EID_MINUTE_WIDGET]
    canvas.paste(md[int(minute[0])], (x, y))
    canvas.paste(md[int(minute[1])], (x + DIGIT_W + 2, y))
    x, y = sec0[EID_MONTH_WIDGET]
    canvas.paste(dd[int(month[0])], (x, y))
    canvas.paste(dd[int(month[1])], (x + DATE_W + 2, y))
    x, y = sec0[EID_DAY_WIDGET]
    canvas.paste(dd[int(day[0])], (x, y))
    canvas.paste(dd[int(day[1])], (x + DATE_W + 2, y))
    x, y = sec0[EID_WEEKDAY_WIDGET]
    canvas.paste(wd[weekday % 7], (x, y))
    return canvas


def aod_lit_stats(sections: dict[int, list[tuple[int, int, bytes]]]) -> dict:
    """Return max RGB channel and actual lit-pixel ratio of a representative frame."""
    max_rgb = 0
    for _eid, _r, payload in sections[2]:
        im = _decode_410_rgb(payload)
        px = im.load()
        for yy in range(im.height):
            for xx in range(im.width):
                max_rgb = max(max_rgb, *px[xx, yy])
    for _eid, _r, payload in sections[3]:
        for im in _list_images(payload):
            px = im.load()
            for yy in range(im.height):
                for xx in range(im.width):
                    max_rgb = max(max_rgb, *px[xx, yy])
    frame = render_aod_preview(sections)
    px = frame.load()
    lit = 0
    for yy in range(480):
        for xx in range(336):
            if max(px[xx, yy]) > 8:
                lit += 1
    return {"max_rgb": max_rgb, "lit_pixels": lit, "lit_ratio": lit / (336 * 480)}
