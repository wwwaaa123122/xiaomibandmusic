#!/usr/bin/env python3
"""Shared n67 AOD design: smaller outline HH:MM + MM/DD + English weekday.

Both watchfaces use the same redesigned AOD. The template's native AOD image
lists are decoded, recolored/dimmed, scaled and re-encoded as indexed RLE lists
(0x10) plus a 0x410 slash sprite. Weekday abbreviations use a tiny built-in
bitmap font so builds are deterministic without system fonts.
"""
from __future__ import annotations

import colorsys
import struct
from PIL import Image, ImageDraw

AOD_FACE_OFF = 0x148
AOD_DIM_FACTOR = 0.62
AOD_TIME_COLOR_MODE = "teal"
AOD_DATE_COLOR_MODE = "gold"
AOD_GOLD_RGB = (158, 124, 48)  # 255*0.62 gold, matches dimmed template date digits

# Layout on the 336x480 design canvas (all coordinates even-friendly).
HOUR_SIZE = (54, 314)
MINUTE_SIZE = (54, 270)
DATE_DIGIT_SIZE = (20, 32)
WEEKDAY_SIZE = (40, 16)
SLASH_SIZE = (10, 24)

HOUR_POS = (56, 24)
MINUTE_POS = (166, 67)
MONTH_POS = (90, 368)
SLASH_POS = (135, 372)
DAY_POS = (149, 368)
WEEKDAY_POS = (202, 376)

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
EID_SLASH_IMAGE = 0x02000003

# 5x7 bitmap glyphs for the letters used by SUN..SAT (deterministic, no font).
GLYPHS = {
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
}
WEEKDAYS = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")


def rle_compress_lvgl(data: bytes) -> bytes:
    """LVGL RLE with blksize=1 (repeat runs >=16, literal runs up to 127)."""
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


def decode_rle_stream(stream: bytes) -> tuple[int, bytes]:
    magic, hdr = struct.unpack_from("<II", stream, 0)
    if magic != 0x5AA521E0:
        raise ValueError("bad RLE stream magic")
    blksize = hdr & 0xF
    rawlen = hdr >> 4
    if blksize != 1:
        raise ValueError(f"unsupported RLE blksize {blksize}")
    out = bytearray()
    pos = 8
    while pos < len(stream):
        ctrl = stream[pos]
        pos += 1
        if ctrl & 0x80:
            cnt = ctrl & 0x7F
            out.extend(stream[pos : pos + cnt])
            pos += cnt
        else:
            cnt = ctrl
            out.extend(stream[pos : pos + 1] * cnt)
            pos += 1
    if len(out) != rawlen:
        raise ValueError(f"RLE length mismatch {len(out)} != {rawlen}")
    return rawlen, bytes(out)


def encode_stream(raw: bytes) -> bytes:
    return b"\xe0\x21\xa5\x5a" + struct.pack("<I", 1 | (len(raw) << 4)) + rle_compress_lvgl(raw)


def quantize_rgb_256(im: Image.Image) -> tuple[bytes, bytes, tuple[int, int]]:
    rgb = im.convert("RGB")
    w, h = rgb.size
    q = rgb.quantize(colors=256, method=Image.FASTOCTREE, dither=Image.Dither.NONE)
    pal = list(q.getpalette()[: 256 * 3])
    pal += [0] * (256 * 3 - len(pal))
    out_pal = bytearray()
    for i in range(256):
        r, g, b = pal[i * 3], pal[i * 3 + 1], pal[i * 3 + 2]
        out_pal += bytes((b, g, r, 255))
    return bytes(out_pal), q.tobytes(), (w, h)


def recolor_palette_bgra(pal: bytes, mode: str) -> bytes:
    out = bytearray(pal)
    for i in range(256):
        b, g, r, a = pal[i * 4 : i * 4 + 4]
        if a == 0:
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        if s < 0.12:
            continue
        if mode == "teal":
            h2 = 0.50 if v < 0.75 else 0.47
            s2 = min(1.0, max(s, 0.55))
            v2 = min(1.0, v * 1.08)
        else:  # gold
            h2 = 0.105
            s2 = min(1.0, max(s, 0.62))
            v2 = min(1.0, v * 1.08)
        rr, gg, bb = colorsys.hsv_to_rgb(h2, s2, v2)
        out[i * 4 + 0] = int(round(bb * 255))
        out[i * 4 + 1] = int(round(gg * 255))
        out[i * 4 + 2] = int(round(rr * 255))
    return bytes(out)


def dim_palette_bgra(pal: bytes, factor: float) -> bytes:
    out = bytearray(pal)
    for i in range(256):
        out[i * 4 + 0] = max(0, min(255, round(out[i * 4 + 0] * factor)))
        out[i * 4 + 1] = max(0, min(255, round(out[i * 4 + 1] * factor)))
        out[i * 4 + 2] = max(0, min(255, round(out[i * 4 + 2] * factor)))
    return bytes(out)


def decode_list_payload(payload: bytes) -> tuple[int, int, int, list[tuple[bytes, bytes]]]:
    if payload[0] != 0x10:
        raise ValueError("unexpected AOD image list format")
    count = payload[1]
    w, h = struct.unpack_from("<HH", payload, 4)
    lens = struct.unpack_from(f"<{count}I", payload, 12)
    pos = 12 + 4 * count
    images: list[tuple[bytes, bytes]] = []
    for ln in lens:
        stream = payload[pos : pos + ln]
        pos += ln
        _rawlen, raw = decode_rle_stream(stream)
        if len(raw) != 1024 + w * h:
            raise ValueError(f"AOD list raw length {len(raw)} != {1024 + w * h}")
        images.append((raw[:1024], raw[1024:]))
    if pos != len(payload):
        raise ValueError("trailing bytes in AOD list payload")
    return count, w, h, images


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


def indexed_to_rgba(pal: bytes, idx: bytes, w: int, h: int) -> Image.Image:
    out = bytearray(w * h * 4)
    for i, p in enumerate(idx):
        b, g, r, a = pal[p * 4 : p * 4 + 4]
        o = i * 4
        out[o : o + 4] = bytes((r, g, b, a))
    return Image.frombytes("RGBA", (w, h), bytes(out))


def composite_on_black(im: Image.Image) -> Image.Image:
    rgba = im.convert("RGBA")
    black = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
    return Image.alpha_composite(black, rgba).convert("RGB")


def scale_template_list(
    payload: bytes, target_w: int, target_h: int, mode: str, dim_factor: float
) -> bytes:
    _count, _w, _h, images = decode_list_payload(payload)
    out_imgs = []
    for pal, idx in images:
        pal2 = dim_palette_bgra(recolor_palette_bgra(pal, mode), dim_factor)
        rgba = indexed_to_rgba(pal2, idx, _w, _h)
        resized = rgba.resize((target_w, target_h), Image.Resampling.LANCZOS)
        out_imgs.append(composite_on_black(resized))
    return encode_list_rgb(out_imgs)


def make_weekday_list(width: int = WEEKDAY_SIZE[0], height: int = WEEKDAY_SIZE[1]) -> bytes:
    scale = 2
    glyph_w = 5 * scale
    gap = scale
    total_w = len(WEEKDAYS[0]) * glyph_w + (len(WEEKDAYS[0]) - 1) * gap
    x0 = (width - total_w) // 2
    y0 = (height - 7 * scale) // 2
    imgs = []
    for text in WEEKDAYS:
        im = Image.new("RGB", (width, height), (0, 0, 0))
        draw = ImageDraw.Draw(im)
        x = x0
        for ch in text:
            rows = GLYPHS[ch]
            for ry, row in enumerate(rows):
                for rx, bit in enumerate(row):
                    if bit == "1":
                        draw.rectangle(
                            [x + rx * scale, y0 + ry * scale, x + rx * scale + scale - 1, y0 + ry * scale + scale - 1],
                            fill=AOD_GOLD_RGB,
                        )
            x += glyph_w + gap
        imgs.append(im)
    return encode_list_rgb(imgs)


def make_slash_image(width: int = SLASH_SIZE[0], height: int = SLASH_SIZE[1]) -> Image.Image:
    im = Image.new("RGB", (width, height), (0, 0, 0))
    draw = ImageDraw.Draw(im)
    draw.line([(width - 3, 3), (2, height - 4)], fill=AOD_GOLD_RGB, width=2)
    return im


def encode_410_rgb(im: Image.Image) -> bytes:
    pal, idx, (w, h) = quantize_rgb_256(im)
    raw = pal + idx
    stream = encode_stream(raw)
    return struct.pack("<III", 0x00000410, w | (h << 16), len(stream)) + stream


def _elem_payload(target: int, x: int, y: int) -> bytes:
    return struct.pack("<IhhII", target, x, y, 0, 0)


def design_aod_sections(
    tpl: bytes, aod_face_off: int = AOD_FACE_OFF
) -> dict[int, list[tuple[int, int, bytes]]]:
    """Return designed AOD sections {0, 2, 3, 7} as (eid, res, payload) rows."""
    sections: dict[int, list[tuple[int, int, bytes]]] = {}
    for s in range(10):
        cnt, off = struct.unpack_from("<II", tpl, aod_face_off + 8 + s * 8)
        rows = []
        for j in range(cnt):
            eid, res, po, ps = struct.unpack_from("<4I", tpl, off + j * 16)
            rows.append((eid, res, bytes(tpl[po : po + ps])))
        sections[s] = rows

    lists = {row[0]: row[2] for row in sections[3]}
    widgets = {row[0]: row[2] for row in sections[7]}
    for eid in (EID_HOUR_WIDGET, EID_MINUTE_WIDGET, EID_MONTH_WIDGET, EID_DAY_WIDGET, EID_WEEKDAY_WIDGET):
        if eid not in widgets:
            raise ValueError(f"template missing AOD widget {hex(eid)}")
    for eid in (EID_HOUR_LIST, EID_MINUTE_LIST, EID_DATE_LIST):
        if eid not in lists:
            raise ValueError(f"template missing AOD list {hex(eid)}")

    hour_list = scale_template_list(lists[EID_HOUR_LIST], *HOUR_SIZE, AOD_TIME_COLOR_MODE, AOD_DIM_FACTOR)
    minute_list = scale_template_list(lists[EID_MINUTE_LIST], *MINUTE_SIZE, AOD_TIME_COLOR_MODE, AOD_DIM_FACTOR)
    date_list = scale_template_list(lists[EID_DATE_LIST], *DATE_DIGIT_SIZE, AOD_DATE_COLOR_MODE, AOD_DIM_FACTOR)
    weekday_list = make_weekday_list()
    slash_img = encode_410_rgb(make_slash_image())

    elements = [
        (EID_HOUR_WIDGET, *HOUR_POS),
        (EID_MINUTE_WIDGET, *MINUTE_POS),
        (EID_MONTH_WIDGET, *MONTH_POS),
        (EID_SLASH_IMAGE, *SLASH_POS),
        (EID_DAY_WIDGET, *DAY_POS),
        (EID_WEEKDAY_WIDGET, *WEEKDAY_POS),
    ]
    sec0 = [(idx, 0, _elem_payload(target, x, y)) for idx, (target, x, y) in enumerate(elements)]
    sec2 = [(EID_SLASH_IMAGE, 0, slash_img)]
    sec3 = [
        (EID_HOUR_LIST, 0, hour_list),
        (EID_MINUTE_LIST, 0, minute_list),
        (EID_DATE_LIST, 0, date_list),
        (EID_WEEKDAY_LIST, 0, weekday_list),
    ]
    sec7 = [
        (eid, 0, widgets[eid])
        for eid in (EID_HOUR_WIDGET, EID_MINUTE_WIDGET, EID_MONTH_WIDGET, EID_DAY_WIDGET, EID_WEEKDAY_WIDGET)
    ]
    return {0: sec0, 2: sec2, 3: sec3, 7: sec7}


def append_aod_to_data(data: bytearray, aod_face_off: int, sections: dict[int, list[tuple[int, int, bytes]]]) -> None:
    """Append designed AOD payloads/tables into a template-copied bin and patch face 1."""
    def append_blob(blob: bytes) -> int:
        while len(data) & 3:
            data.append(0)
        off = len(data)
        data.extend(blob)
        return off

    def append_table(rows) -> int:
        while len(data) & 3:
            data.append(0)
        off = len(data)
        for row in rows:
            data.extend(struct.pack("<4I", *row))
        return off

    for s in range(10):
        rows = sections.get(s, [])
        out_rows = []
        for eid, res, payload in rows:
            off = append_blob(payload)
            out_rows.append((eid, res, off, len(payload)))
        table_off = append_table(out_rows)
        struct.pack_into("<II", data, aod_face_off + 8 + s * 8, len(out_rows), table_off)
