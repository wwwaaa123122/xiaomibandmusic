#!/usr/bin/env python3
"""Minimal white AOD design for SHIROKO NEO (n67 / 336x480).

Per user feedback: AOD digits should be smaller and pure WHITE (much easier to
read outdoors than cyan), with only a date + weekday line added -- no halo,
wordmark, badge or decorative bars.

Layout (336x480):
  * compact solid-white 7-segment HH:MM, 38x64 digits, centered around y=208
    (hour widget at x=82, minute widget at x=176, stride 40, white colon)
  * one line below: MM/DD WWW (20x28 pixel date digits + 10x24 slash + 40x16
    weekday), centered around y=292, all white

All colours are already dimmed (max RGB channel 158 = 255 x 0.62) and the lit
pixel ratio is far below the 15% AOD burn-in budget.

Native AOD tables used:
  Sec[0] elements : static overlay (colon), hour, minute, month, slash, day, weekday
  Sec[2] images   : overlay 0x02000010 (336x480) + slash 0x02000011 (10x24)
  Sec[3] lists    : hour (10), minute (10), date (10), weekday (7)
  Sec[7] widgets  : 0x07000003 hour, 04 minute, 05 month, 06 day, 18 weekday
"""
from __future__ import annotations

import struct
from PIL import Image, ImageDraw

AOD_FACE_OFF = 0x148
AOD_DIM_FACTOR = 0.62
AOD_MAX_RGB = 158

WHITE = (158, 158, 158)   # 255 x 0.62, neutral white for outdoor AOD readability
BLACK = (0, 0, 0)

# Geometry
DIGIT_W, DIGIT_H = 38, 64
DATE_W, DATE_H = 20, 28
WEEKDAY_W, WEEKDAY_H = 40, 16
SLASH_W, SLASH_H = 10, 24

TIME_Y = 176
TIME_X = (82, 176)            # hour widget x, minute widget x (2 digits each, stride 40)
DATE_Y = 278
DATE_X = (93, 153)            # month widget x, day widget x (2 digits each, stride 22)
SLASH_POS = (139, 280)
WEEKDAY_POS = (203, 284)
OVERLAY_POS = (0, 0)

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

# 5x7 bitmap glyphs (digits + letters used by weekday)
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
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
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


# Solid white 7-segment digits (smaller, bolder than the old hollow cyan tubes)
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

# Segment endpoints in the 38x64 digit box (round-capped capsules, thickness 6)
SEG_GEOM = {
    "a": ((11, 5), (27, 5)),
    "g": ((11, 32), (27, 32)),
    "d": ((11, 59), (27, 59)),
    "f": ((6, 11), (6, 26)),
    "b": ((32, 11), (32, 26)),
    "e": ((6, 38), (6, 53)),
    "c": ((32, 38), (32, 53)),
}


def draw_solid_digit(digit: str, ss: int = 4) -> Image.Image:
    """Solid white rounded 7-segment digit on black (38x64)."""
    w, h = DIGIT_W, DIGIT_H
    im = Image.new("RGB", (w * ss, h * ss), BLACK)
    d = ImageDraw.Draw(im)
    if digit == "1":
        # centered '1' with a small flag and base
        geom = [((19, 10), (19, 56)), ((19, 10), (13, 16)), ((12, 59), (26, 59))]
    else:
        geom = [SEG_GEOM[s] for s in SEGMENTS[digit]]
    r = 3.0 * ss
    for (x0, y0), (x1, y1) in geom:
        x0, y0, x1, y1 = x0 * ss, y0 * ss, x1 * ss, y1 * ss
        d.line([(x0, y0), (x1, y1)], fill=WHITE, width=int(round(r * 2)))
        d.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), fill=WHITE)
        d.ellipse((x1 - r, y1 - r, x1 + r, y1 + r), fill=WHITE)
    return clamp_rgb(im.resize((w, h), Image.LANCZOS))


def make_digit_list(kind: str) -> bytes:
    if kind == "time":
        imgs = [draw_solid_digit(str(d)) for d in range(10)]
    elif kind == "date":
        imgs = []
        for d in range(10):
            im = Image.new("RGB", (DATE_W, DATE_H), BLACK)
            dr = ImageDraw.Draw(im)
            draw_bitmap_text(dr, 0, 0, str(d), 4, WHITE, spacing=0)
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
        draw_bitmap_text(dr, (WEEKDAY_W - tw) // 2, 1, text, 2, WHITE, spacing=2)
        imgs.append(im)
    return encode_list_rgb(imgs)


def make_slash_image() -> Image.Image:
    im = Image.new("RGB", (SLASH_W, SLASH_H), BLACK)
    dr = ImageDraw.Draw(im)
    dr.line([(8, 3), (2, 20)], fill=WHITE, width=2)
    return im


def make_static_overlay() -> Image.Image:
    """336x480 black overlay containing only the white time colon."""
    ss = 4
    im = Image.new("RGB", (336 * ss, 480 * ss), BLACK)
    d = ImageDraw.Draw(im)
    # two white rounded squares between HH and MM (time box y=176..240)
    for yy in (194, 218):
        x0, y0 = 163, yy
        d.rounded_rectangle((x0 * ss, y0 * ss, (x0 + 10) * ss, (y0 + 10) * ss), radius=int(2.2 * ss), fill=WHITE)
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
        (EID_DAY_WIDGET, DATE_X[1], DATE_Y),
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
def _decode_rle_stream(stream: bytes) -> bytes:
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
    assert len(out) == rawlen
    return bytes(out)


def _palette_to_rgb(raw: bytes, w: int, h: int) -> Image.Image:
    assert len(raw) == 1024 + w * h
    pal, idx = raw[:1024], raw[1024:]
    rgba = bytearray(w * h * 4)
    for i, pi in enumerate(idx):
        b, g, r, a = pal[pi * 4 : pi * 4 + 4]
        rgba[i * 4 : i * 4 + 4] = bytes((r, g, b, a))
    return Image.frombytes("RGBA", (w, h), bytes(rgba)).convert("RGB")


def _list_images(payload: bytes) -> list[Image.Image]:
    assert payload[0] == 0x10
    count = payload[1]
    w, h = struct.unpack_from("<HH", payload, 4)
    lens = struct.unpack_from(f"<{count}I", payload, 12)
    pos = 12 + 4 * count
    imgs = []
    for ln in lens:
        raw = _decode_rle_stream(payload[pos : pos + ln])
        pos += ln
        imgs.append(_palette_to_rgb(raw, w, h))
    assert pos == len(payload)
    return imgs


def _decode_410_rgb(blob: bytes) -> Image.Image:
    fmt, dims, ln = struct.unpack_from("<III", blob, 0)
    assert fmt == 0x410
    w, h = dims & 0xFFFF, dims >> 16
    raw = _decode_rle_stream(blob[12 : 12 + ln])
    return _palette_to_rgb(raw, w, h)


def render_aod_preview(sections: dict[int, list[tuple[int, int, bytes]]], hour="23", minute="50", month="12", day="28", weekday=0) -> Image.Image:
    """Composite a realistic AOD frame from designed sections (for docs / tests)."""
    canvas = Image.new("RGB", (336, 480), BLACK)
    sec0 = {eid: (x, y) for eid, x, y in [struct.unpack_from("<Ihh", p, 0) for _e, _r, p in sections[0]]}
    sec2 = {eid: payload for eid, _r, payload in sections[2]}
    sec3 = {eid: payload for eid, _r, payload in sections[3]}

    def paste(payload, pos):
        canvas.paste(_decode_410_rgb(payload), pos)

    paste(sec2[EID_OVERLAY_IMAGE], sec0[EID_OVERLAY_IMAGE])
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
        max_rgb = max(max_rgb, max(max(px) for px in im.getdata()))
    for _eid, _r, payload in sections[3]:
        for im in _list_images(payload):
            max_rgb = max(max_rgb, max(max(px) for px in im.getdata()))
    frame = render_aod_preview(sections)
    lit = sum(1 for px in frame.getdata() if max(px) > 8)
    return {"max_rgb": max_rgb, "lit_pixels": lit, "lit_ratio": lit / (336 * 480)}
