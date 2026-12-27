#!/usr/bin/env python3
"""Build the Firefly (流萤) Lua watchface for Xiaomi Smart Band 9 Pro (n67).

The base container is the official n67 3.1.190 Lua watchface template
(336x480, extended layout with 0xa0-byte face records).  We keep its native
AOD block as the always-on display and replace the main face with:
  - our Lua UI (watchface.lua)
  - a full-screen Firefly background converted to LVGL v8 ARGB8888 .bin
  - native Sec[9] tap zones for alarm / timer / sports / settings
  - a preview tail + emulator deployment files
"""
from __future__ import annotations

import argparse
import colorsys
import hashlib
import struct
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
MAGIC = 0x1234A55A
FACE_STRIDE = 0xA0
FACE_HEADER = 0x58
NAME_SIZE = 0x48

# Vela app dispatch codes: u16 type=1, u16 (app_enum + 1), then 4 zero bytes.
# app_enum values are the community-measured Vela app codes.
APPS = {
    "sport": 0x10F2,
    "settings": 0x1162,
    "timer": 0x1262,
    "alarm": 0x1282,
    "activities": 0x1132,
}

# name, app, x, y, w, h  (absolute screen coordinates, 336x480 design)
# Generous tap zones, still tight around the visuals and mutually non-overlapping.
TAPS = [
    ("tap_sport", "sport", 2, 2, 118, 70),
    ("tap_alarm_time", "alarm", 132, 2, 128, 82),
    ("tap_timer", "timer", 260, 2, 76, 82),
    ("tap_alarm_date", "alarm", 200, 84, 136, 40),
    ("tap_settings", "settings", 2, 412, 112, 66),
    ("tap_calories", "activities", 200, 376, 134, 52),
    ("tap_steps", "activities", 200, 428, 134, 52),
]

# AOD first-frame brightness must match the main first frame: START_OPA=97.
AOD_DIM_FACTOR = 0.62


def align4(n: int) -> int:
    return (n + 3) & ~3


def app_code(name: str) -> bytes:
    val = APPS[name] + 1
    return struct.pack("<HH", 1, val) + b"\x00" * 4


def quantize_256(im: Image.Image) -> tuple[bytes, bytes, tuple[int, int]]:
    """Return (palette_bgra_1024, indices, (w,h)) quantized to 256 colors."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    q = rgb.quantize(colors=256, method=Image.FASTOCTREE, dither=Image.FLOYDSTEINBERG)
    pal = q.getpalette()[: 256 * 3]
    pal = list(pal) + [0] * (256 * 3 - len(pal))
    out_pal = bytearray()
    for i in range(256):
        r, g, b = pal[i * 3], pal[i * 3 + 1], pal[i * 3 + 2]
        out_pal += bytes((b, g, r, 255))
    return bytes(out_pal), q.tobytes(), (w, h)


def encode_lvgl_v8_i8(im: Image.Image) -> bytes:
    """LVGL v8 indexed I8 image (cf=0x0A): 4-byte header + BGRA palette + indices."""
    pal, idx, (w, h) = quantize_256(im)
    if w > 0x7FF or h > 0x7FF:
        raise ValueError("image too large for LVGL v8 header")
    header = 0x0A | ((w & 0x7FF) << 10) | ((h & 0x7FF) << 21)
    return struct.pack("<I", header) + pal + idx


def encode_lvgl_v9_argb8888(im: Image.Image) -> bytes:
    """LVGL v9 binary image (magic 0x19), used only for emulator test/preview."""
    rgba = im.convert("RGBA")
    w, h = rgba.size
    stride = w * 4
    header = bytes((0x19, 0x10)) + struct.pack("<HHHHH", 0, w, h, stride, 0)
    raw = rgba.tobytes()
    out = bytearray(header)
    for i in range(0, len(raw), 4):
        r, g, b, a = raw[i], raw[i + 1], raw[i + 2], raw[i + 3]
        out += bytes((b, g, r, a))
    return bytes(out)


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


def encode_n67_rle_indexed(im: Image.Image, transparent: bool = False) -> bytes:
    """n67 native 0x00000410 block: RLE-compressed I8 indexed image.

    Layout: <III fmt=0x410, w|(h<<16), stream_len> + RLE stream
    RLE stream: magic 0x5AA521E0 + u32(1 | raw_len<<4) + LVGL RLE data
    Raw data: 1024-byte BGRA palette + w*h 8-bit indices.
    """
    if transparent:
        w, h = im.size
        pal = b"\x00" * 1024
        idx = b"\x00" * (w * h)
    else:
        pal, idx, (w, h) = quantize_256(im)
    raw = pal + idx
    stream = b"\xe0\x21\xa5\x5a" + struct.pack("<I", 1 | (len(raw) << 4)) + rle_compress_lvgl(raw)
    return struct.pack("<III", 0x00000410, w | (h << 16), len(stream)) + stream


def make_sec5_payload(name: str, data: bytes) -> bytes:
    name_b = name.encode("ascii")
    if len(name_b) >= 256 or len(data) >= 0xFFFFFF:
        raise ValueError("Sec[5] asset too large")
    return struct.pack("<I", (len(name_b) << 24) | len(data)) + (b"\x00" * 16) + name_b + data



def recolor_palette_bgra(pal: bytes, mode: str) -> bytes:
    """Recolor a 256-entry BGRA palette toward Firefly teal/gold while keeping alpha."""
    out = bytearray(pal)
    for i in range(256):
        b, g, r, a = pal[i * 4 : i * 4 + 4]
        if a == 0:
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        if s < 0.12:
            # keep neutral white/gray highlights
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


def dim_palette_bgra(pal: bytes, factor: float) -> bytes:
    """Scale RGB of a BGRA palette by factor, keeping alpha untouched."""
    out = bytearray(pal)
    for i in range(256):
        out[i * 4 + 0] = max(0, min(255, round(out[i * 4 + 0] * factor)))
        out[i * 4 + 1] = max(0, min(255, round(out[i * 4 + 1] * factor)))
        out[i * 4 + 2] = max(0, min(255, round(out[i * 4 + 2] * factor)))
    return bytes(out)


def recolor_aod_lists(data: bytearray, aod_face_off: int = 0x148) -> None:
    """Recolor the template's native AOD digit sprites to Firefly teal/gold."""
    cnt3, off3 = struct.unpack_from("<II", data, aod_face_off + 8 + 3 * 8)
    modes = ["teal", "teal", "gold", "gold", "gold", "teal"]
    for row in range(cnt3):
        row_off = off3 + row * 16
        eid, res, po, ps = struct.unpack_from("<4I", data, row_off)
        payload = bytes(data[po : po + ps])
        if payload[0] != 0x10:
            raise ValueError("unexpected AOD image list format")
        count = payload[1]
        w, h = struct.unpack_from("<HH", payload, 4)
        lens = list(struct.unpack_from(f"<{count}I", payload, 12))
        pos = 12 + 4 * count
        new_streams = []
        for ln in lens:
            stream = payload[pos : pos + ln]
            pos += ln
            _rawlen, raw = decode_rle_stream(stream)
            if len(raw) != 1024 + w * h:
                raise ValueError(f"AOD list {row}: raw length {len(raw)} != {1024 + w * h}")
            pal = recolor_palette_bgra(raw[:1024], modes[row % len(modes)])
            pal = dim_palette_bgra(pal, AOD_DIM_FACTOR)
            raw_new = pal + raw[1024:]
            comp = rle_compress_lvgl(raw_new)
            new_streams.append(
                b"\xe0\x21\xa5\x5a"
                + struct.pack("<I", 1 | (len(raw_new) << 4))
                + comp
            )
        new_lens = [len(x) for x in new_streams]
        new_payload = (
            payload[:8]
            + struct.pack("<I", sum(new_lens))
            + struct.pack(f"<{count}I", *new_lens)
            + b"".join(new_streams)
        )
        while len(data) & 3:
            data.append(0)
        new_off = len(data)
        data.extend(new_payload)
        struct.pack_into("<4I", data, row_off, eid, res, new_off, len(new_payload))


def recolor_aod_list_payload(payload: bytes, mode: str) -> bytes:
    if payload[0] != 0x10:
        raise ValueError("unexpected AOD image list format")
    count = payload[1]
    w, h = struct.unpack_from("<HH", payload, 4)
    lens = list(struct.unpack_from(f"<{count}I", payload, 12))
    pos = 12 + 4 * count
    new_streams = []
    for ln in lens:
        stream = payload[pos : pos + ln]
        pos += ln
        _rawlen, raw = decode_rle_stream(stream)
        if len(raw) != 1024 + w * h:
            raise ValueError(f"AOD list raw length {len(raw)} != {1024 + w * h}")
        pal = recolor_palette_bgra(raw[:1024], mode)
        pal = dim_palette_bgra(pal, AOD_DIM_FACTOR)
        raw_new = pal + raw[1024:]
        comp = rle_compress_lvgl(raw_new)
        new_streams.append(
            b"\xe0\x21\xa5\x5a" + struct.pack("<I", 1 | (len(raw_new) << 4)) + comp
        )
    new_lens = [len(x) for x in new_streams]
    return (
        payload[:8]
        + struct.pack("<I", sum(new_lens))
        + struct.pack(f"<{count}I", *new_lens)
        + b"".join(new_streams)
    )


def build_minimal(template_path: Path, lua_path: Path, bg_png: Path, preview_png: Path,
                  out_bin: Path, face_id: str, title: str, emu_dir: Path | None,
                  emu_image_format: str = "v9") -> dict:
    tpl = template_path.read_bytes()
    if len(tpl) < 0x3D0 or struct.unpack_from("<I", tpl, 0)[0] != MAGIC:
        raise ValueError("not a 5A A5 34 12 watchface template")
    if tpl[0x16] != 1:
        raise ValueError("expected n67 extended layout template (0x16 == 1)")
    raw_id = face_id.encode("ascii")
    if not face_id.isdigit() or len(raw_id) not in (9, 12):
        raise ValueError("face_id must be 9 or 12 decimal digits")
    title_b = title.encode("utf-8")[:63]

    # collect template AOD (face 1 @0x148) payloads
    aod_face = 0x148
    aod_sections: dict[int, list[tuple[int, int, bytes]]] = {}
    for s in range(10):
        cnt, off = struct.unpack_from("<II", tpl, aod_face + 8 + s * 8)
        rows = []
        for j in range(cnt):
            eid, res, po, ps = struct.unpack_from("<4I", tpl, off + j * 16)
            rows.append((eid, res, bytes(tpl[po : po + ps])))
        aod_sections[s] = rows
    modes = ["teal", "teal", "gold", "gold", "gold", "teal"]
    if len(aod_sections[3]) != len(modes):
        raise ValueError("unexpected AOD image-list count")
    aod_sections[3] = [
        (eid, res, recolor_aod_list_payload(payload, modes[i]))
        for i, (eid, res, payload) in enumerate(aod_sections[3])
    ]

    out = bytearray(tpl[:0xA8])
    out += tpl[0xA8 : 0xA8 + FACE_HEADER]
    out += title_b.ljust(NAME_SIZE, b"\x00")[:NAME_SIZE]
    out += tpl[0x148 : 0x148 + FACE_HEADER]
    out += title_b.ljust(NAME_SIZE, b"\x00")[:NAME_SIZE]
    face0 = 0xA8
    face1 = 0x148

    def append_blob(blob: bytes) -> int:
        nonlocal out
        while len(out) & 3:
            out.append(0)
        off = len(out)
        out.extend(blob)
        return off

    bg_im = Image.open(bg_png).convert("RGBA")
    bg_v8 = encode_lvgl_v8_i8(bg_im)
    files = [
        ("_lua/theme1/theme1.lua", lua_path.read_bytes()),
        ("_lua/theme1/bg.bin", bg_v8),
    ]
    sec5_rows = []
    for idx, (name, payload) in enumerate(files):
        blk = make_sec5_payload(name, payload)
        off = append_blob(blk)
        sec5_rows.append((0x05000000 | idx, 0, off, len(blk)))

    sec2_rows = []
    sprite_ids = []
    for idx, (tname, app, x, y, w, h) in enumerate(TAPS):
        blk = encode_n67_rle_indexed(Image.new("RGBA", (w, h), (0, 0, 0, 0)), transparent=True)
        off = append_blob(blk)
        img_id = 0x02000000 | len(sec2_rows)
        sprite_ids.append(img_id)
        sec2_rows.append((img_id, 0, off, len(blk)))

    sec9_rows = []
    for idx, (tname, app, x, y, w, h) in enumerate(TAPS):
        name40 = tname.encode("ascii")[:39].ljust(40, b"\x00")
        # n67 native action widget uses the two u16 fields as (height, width) for its
        # hit rectangle: writing (h, w) makes the effective tap area the designed (w, h).
        payload = name40 + app_code(app) + struct.pack("<IHH", sprite_ids[idx], h, w)
        off = append_blob(payload)
        sec9_rows.append((0x09000000 | idx, 0, off, 56))

    sec0_rows = []
    elements = [(0x05000000, 0, 0)] + [
        (0x09000000 | idx, x, y) for idx, (_, _, x, y, _, _) in enumerate(TAPS)
    ]
    for idx, (target, x, y) in enumerate(elements):
        payload = struct.pack("<IhhII", target, x, y, 0, 0)
        off = append_blob(payload)
        sec0_rows.append((idx, 0, off, 16))

    # AOD payload copies
    aod_rows: dict[int, list[tuple[int, int, int, int]]] = {}
    for s in (0, 2, 3, 7):
        rows = []
        for eid, res, payload in aod_sections[s]:
            off = append_blob(payload)
            rows.append((eid, res, off, len(payload)))
        aod_rows[s] = rows

    def append_table(rows) -> int:
        nonlocal out
        while len(out) & 3:
            out.append(0)
        off = len(out)
        for row in rows:
            out.extend(struct.pack("<4I", *row))
        return off

    t_face0 = {
        0: (len(sec0_rows), append_table(sec0_rows)),
        2: (len(sec2_rows), append_table(sec2_rows)),
        5: (len(sec5_rows), append_table(sec5_rows)),
        9: (len(sec9_rows), append_table(sec9_rows)),
    }
    t_face1 = {}
    for s in (0, 2, 3, 7):
        t_face1[s] = (len(aod_rows[s]), append_table(aod_rows[s]))
    empty_off = align4(len(out))

    # main header
    out[0x1C] = 2
    out[0x1E] = 0x06
    out[0x28:0x68] = b"\x00" * 64
    out[0x28:0x28 + len(raw_id)] = raw_id
    out[0x68:0xA8] = b"\x00" * 64
    out[0x68:0x68 + len(title_b)] = title_b

    # face headers
    for s in range(10):
        cnt, off = t_face0.get(s, (0, empty_off))
        struct.pack_into("<II", out, face0 + 8 + s * 8, cnt, off)
        cnt, off = t_face1.get(s, (0, empty_off))
        struct.pack_into("<II", out, face1 + 8 + s * 8, cnt, off)

    # preview
    preview_off = align4(len(out))
    while len(out) < preview_off:
        out.append(0)
    preview_im = Image.open(preview_png).convert("RGBA")
    preview_230 = preview_im.resize((230, 328), Image.LANCZOS)
    preview_blk = encode_n67_rle_indexed(preview_230)
    out.extend(preview_blk)
    struct.pack_into("<I", out, 0x20, preview_off)
    struct.pack_into("<I", out, face0 + 4, preview_off)

    out_bin.parent.mkdir(parents=True, exist_ok=True)
    out_bin.write_bytes(bytes(out))
    if emu_dir is not None:
        lua_dir = emu_dir / "_lua" / "theme1"
        lua_dir.mkdir(parents=True, exist_ok=True)
        emu_bg = encode_lvgl_v9_argb8888(bg_im) if emu_image_format == "v9" else bg_v8
        (lua_dir / "theme1.lua").write_bytes(lua_path.read_bytes())
        (lua_dir / "bg.bin").write_bytes(emu_bg)
        (emu_dir / "resource.bin").write_bytes(bytes(out))
        (emu_dir / "preview.bin").write_bytes(encode_lvgl_v9_argb8888(preview_230))
    return {
        "layout": "minimal",
        "template_sha256": hashlib.sha256(tpl).hexdigest(),
        "face_id": face_id,
        "title": title,
        "lua_bytes": len(files[0][1]),
        "bg_bytes": len(files[1][1]),
        "tap_codes": {name: app_code(app).hex() for name, app, *_ in TAPS},
        "preview_offset": preview_off,
        "out": str(out_bin),
        "out_size": len(out),
        "out_sha256": hashlib.sha256(bytes(out)).hexdigest(),
    }


def build_full(template_path: Path, lua_path: Path, bg_png: Path, preview_png: Path,
               out_bin: Path, face_id: str, title: str, emu_dir: Path | None,
               emu_image_format: str = "v9") -> dict:
    tpl = template_path.read_bytes()
    if len(tpl) < 0x3D0 or struct.unpack_from("<I", tpl, 0)[0] != MAGIC:
        raise ValueError("not a 5A A5 34 12 watchface template")
    if tpl[0x16] != 1:
        raise ValueError("expected n67 extended layout template (0x16 == 1)")

    data = bytearray(tpl)

    # --- append Sec[5] files ---
    bg_im = Image.open(bg_png).convert("RGBA")
    bg_v8 = encode_lvgl_v8_i8(bg_im)
    files = [
        ("_lua/theme1/theme1.lua", lua_path.read_bytes()),
        ("_lua/theme1/bg.bin", bg_v8),
    ]
    sec5_rows = []
    file_locs = []
    for idx, (name, payload) in enumerate(files):
        if len(data) & 3:
            data.extend(b"\x00" * ((-len(data)) & 3))
        off = len(data)
        blk = make_sec5_payload(name, payload)
        data.extend(blk)
        file_locs.append((off, len(blk)))
        sec5_rows.append((0x05000000 | idx, 0, off, len(blk)))

    # --- append transparent Sec[2] hit sprites ---
    sec2_rows = []
    sprite_ids = []
    for idx, (tname, app, x, y, w, h) in enumerate(TAPS):
        if len(data) & 3:
            data.extend(b"\x00" * ((-len(data)) & 3))
        off = len(data)
        blk = encode_n67_rle_indexed(Image.new("RGBA", (w, h), (0, 0, 0, 0)), transparent=True)
        data.extend(blk)
        img_id = 0x02000000 | len(sec2_rows)
        sprite_ids.append(img_id)
        sec2_rows.append((img_id, 0, off, len(blk)))

    # --- append Sec[9] action payloads ---
    sec9_rows = []
    for idx, (tname, app, x, y, w, h) in enumerate(TAPS):
        if len(data) & 3:
            data.extend(b"\x00" * ((-len(data)) & 3))
        off = len(data)
        name40 = tname.encode("ascii")[:39].ljust(40, b"\x00")
        # n67 native action widget uses the two u16 fields as (height, width) for its
        # hit rectangle: writing (h, w) makes the effective tap area the designed (w, h).
        payload = name40 + app_code(app) + struct.pack("<IHH", sprite_ids[idx], h, w)
        assert len(payload) == 56
        data.extend(payload)
        sec9_rows.append((0x09000000 | idx, 0, off, 56))

    # --- append Sec[0] element payloads (Lua root + tap rows) ---
    sec0_rows = []
    elements = [(0x05000000, 0, 0)] + [
        (0x09000000 | idx, x, y) for idx, (_, _, x, y, _, _) in enumerate(TAPS)
    ]
    for idx, (target, x, y) in enumerate(elements):
        if len(data) & 3:
            data.extend(b"\x00" * ((-len(data)) & 3))
        off = len(data)
        data.extend(struct.pack("<IhhII", target, x, y, 0, 0))
        sec0_rows.append((idx, 0, off, 16))

    # --- append section tables ---
    def append_table(rows):
        nonlocal data
        if len(data) & 3:
            data.extend(b"\x00" * ((-len(data)) & 3))
        off = len(data)
        for row in rows:
            data.extend(struct.pack("<4I", *row))
        return off

    sec0_off = append_table(sec0_rows)
    sec2_off = append_table(sec2_rows)
    sec5_off = append_table(sec5_rows)
    sec9_off = append_table(sec9_rows)
    empty_off = align4(len(data))

    # --- patch header ---
    raw_id = face_id.encode("ascii")
    if not face_id.isdigit() or len(raw_id) not in (9, 12):
        raise ValueError("face_id must be 9 or 12 decimal digits")
    data[0x1C] = 2              # normal face + AOD face
    data[0x1E] = 0x06           # multi-style + AOD
    data[0x28:0x68] = b"\x00" * 64
    data[0x28:0x28 + len(raw_id)] = raw_id
    title_b = title.encode("utf-8")[:63]
    data[0x68:0xA8] = b"\x00" * 64
    data[0x68:0x68 + len(title_b)] = title_b

    # --- patch normal face header @0xa8 ---
    face0 = 0xA8
    struct.pack_into("<I", data, face0 + 0x00, 0x80000000)
    # preview pointer patched after appending preview block
    sections = {
        0: (len(sec0_rows), sec0_off),
        1: (0, empty_off),
        2: (len(sec2_rows), sec2_off),
        3: (0, empty_off),
        4: (0, empty_off),
        5: (len(sec5_rows), sec5_off),
        6: (0, empty_off),
        7: (0, empty_off),
        8: (0, empty_off),
        9: (len(sec9_rows), sec9_off),
    }
    for s in range(10):
        cnt, off = sections[s]
        struct.pack_into("<II", data, face0 + 8 + s * 8, cnt, off)
    # style name (0xa8 + 0x58)
    name_off = face0 + FACE_HEADER
    data[name_off:name_off + NAME_SIZE] = b"\x00" * NAME_SIZE
    data[name_off:name_off + len(title_b)] = title_b

    # AOD face header stays at 0x148 and keeps template's native sections;
    # only rename its style so it pairs with the normal style.
    face1 = 0x148
    aod_name_off = face1 + FACE_HEADER
    data[aod_name_off:aod_name_off + NAME_SIZE] = b"\x00" * NAME_SIZE
    data[aod_name_off:aod_name_off + len(title_b)] = title_b

    # --- recolor template AOD digits to Firefly palette ---
    recolor_aod_lists(data, face1)

    # --- append preview tail ---
    if len(data) & 3:
        data.extend(b"\x00" * ((-len(data)) & 3))
    preview_off = len(data)
    preview_im = Image.open(preview_png).convert("RGBA")
    preview_230 = preview_im.resize((230, 328), Image.LANCZOS)
    preview_blk = encode_n67_rle_indexed(preview_230)
    data.extend(preview_blk)
    struct.pack_into("<I", data, 0x20, preview_off)
    struct.pack_into("<I", data, face0 + 0x04, preview_off)

    out_bin.parent.mkdir(parents=True, exist_ok=True)
    out_bin.write_bytes(bytes(data))

    # --- emulator deployment files ---
    if emu_dir is not None:
        lua_dir = emu_dir / "_lua" / "theme1"
        lua_dir.mkdir(parents=True, exist_ok=True)
        emu_bg = encode_lvgl_v9_argb8888(bg_im) if emu_image_format == "v9" else bg_v8
        (lua_dir / "theme1.lua").write_bytes(lua_path.read_bytes())
        (lua_dir / "bg.bin").write_bytes(emu_bg)
        (emu_dir / "resource.bin").write_bytes(bytes(data))
        (emu_dir / "preview.bin").write_bytes(encode_lvgl_v9_argb8888(preview_230))

    return {
        "template_sha256": hashlib.sha256(tpl).hexdigest(),
        "face_id": face_id,
        "title": title,
        "lua_bytes": len(files[0][1]),
        "bg_bytes": len(files[1][1]),
        "tap_codes": {name: app_code(app).hex() for name, app, *_ in TAPS},
        "preview_offset": preview_off,
        "out": str(out_bin),
        "out_size": len(data),
        "out_sha256": hashlib.sha256(bytes(data)).hexdigest(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", type=Path, default=ROOT / "base/n67_lua_face_template.bin")
    ap.add_argument("--lua", type=Path, default=ROOT / "watchface.lua")
    ap.add_argument("--bg", type=Path, default=ROOT / "assets/background.png")
    ap.add_argument("--preview", type=Path, default=ROOT / "assets/preview.png")
    ap.add_argument("--out", type=Path, default=REPO / "dist/vela_firefly.bin")
    ap.add_argument("--face-id", default="990000001")
    ap.add_argument("--title", default="流萤")
    ap.add_argument("--emu-dir", type=Path, default=None)
    ap.add_argument("--emu-image-format", choices=["v9", "v8"], default="v9",
                    help="bg.bin format written into --emu-dir (emulator uses LVGL v9)")
    ap.add_argument("--layout", choices=["minimal", "full"], default="minimal")
    args = ap.parse_args()
    fn = build_minimal if args.layout == "minimal" else build_full
    info = fn(args.template, args.lua, args.bg, args.preview, args.out, args.face_id, args.title, args.emu_dir, args.emu_image_format)
    for k, v in info.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
