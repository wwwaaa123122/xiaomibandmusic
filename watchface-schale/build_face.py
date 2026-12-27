#!/usr/bin/env python3
"""Build the SCHALE white-cat multi-style Lua watchface for Band 9 Pro (n67).

Container: official n67 3.1.190 Lua template (extended layout, 0xa0-byte face
records, 0x58 face header + 0x48 name/type block).  The output contains four
native faces in the order the stock watchface manager expects:

  Face[0]  黑袜 normal   (Lua + bg_black.bin, taps)
  Face[1]  黑袜 AOD      (native AOD, name type byte 0x01)
  Face[2]  白袜 normal   (Lua + bg_white.bin, taps)
  Face[3]  白袜 AOD      (native AOD, name type byte 0x01)

Feature bits 0x1E = 0x06 (multi-style switcher + AOD).  The AOD marker is the
low 2 bits of the byte at face_offset + 0x9c (name block + 0x44): 0 = normal,
1 = AOD.  The stock parser reads it in binary_parse_get_theme_info().

Both style Lua scripts are stored as _lua/theme1/theme1.lua and
_lua/theme2/theme2.lua and reference bg.bin in their own SCRIPT_PATH dir.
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
NAME_TEXT_MAX = 0x40
NAME_TYPE_OFF = 0x44
FACE_TYPE_NORMAL = 0
FACE_TYPE_AOD = 1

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

AOD_MODES = ["teal", "teal", "gold", "gold", "gold", "teal"]
# Match the AOD first frame to the main first frame (see brightness-fade repo):
# START_OPA = 255 * (1 - 0.62) = 97.
AOD_DIM_FACTOR = 0.62


def align4(n: int) -> int:
    return (n + 3) & ~3


def app_code(name: str) -> bytes:
    return struct.pack("<HH", 1, APPS[name] + 1) + b"\x00" * 4


def quantize_256(im: Image.Image) -> tuple[bytes, bytes, tuple[int, int]]:
    rgb = im.convert("RGB")
    w, h = rgb.size
    q = rgb.quantize(colors=256, method=Image.FASTOCTREE, dither=Image.FLOYDSTEINBERG)
    pal = list(q.getpalette()[: 256 * 3]) + [0] * (256 * 3 - len(q.getpalette()[: 256 * 3]))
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
    """LVGL v9 binary image (magic 0x19), used only for the Vela emulator."""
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
    """n67 native 0x00000410 block: RLE-compressed I8 indexed image."""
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


def decode_rle_stream(stream: bytes) -> tuple[int, bytes]:
    magic, hdr = struct.unpack_from("<II", stream, 0)
    if magic != 0x5AA521E0:
        raise ValueError("bad RLE stream magic")
    blksize, rawlen = hdr & 0xF, hdr >> 4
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
        else:
            h2 = 0.105
            s2 = min(1.0, max(s, 0.62))
            v2 = min(1.0, v * 1.08)
        rr, gg, bb = colorsys.hsv_to_rgb(h2, s2, v2)
        out[i * 4 + 0] = int(round(bb * 255))
        out[i * 4 + 1] = int(round(gg * 255))
        out[i * 4 + 2] = int(round(rr * 255))
    return bytes(out)


def dim_palette_bgra(pal: bytes, factor: float) -> bytes:
    """Scale RGB of a BGRA palette by factor, keeping alpha untouched."""
    out = bytearray(pal)
    for i in range(256):
        out[i * 4 + 0] = max(0, min(255, round(out[i * 4 + 0] * factor)))
        out[i * 4 + 1] = max(0, min(255, round(out[i * 4 + 1] * factor)))
        out[i * 4 + 2] = max(0, min(255, round(out[i * 4 + 2] * factor)))
    return bytes(out)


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
        new_streams.append(b"\xe0\x21\xa5\x5a" + struct.pack("<I", 1 | (len(raw_new) << 4)) + comp)
    new_lens = [len(x) for x in new_streams]
    return (
        payload[:8]
        + struct.pack("<I", sum(new_lens))
        + struct.pack(f"<{count}I", *new_lens)
        + b"".join(new_streams)
    )


def make_name_block(name: str, face_type: int) -> bytes:
    """0x48-byte n67 face name block with AOD type bits at +0x44."""
    nb = name.encode("utf-8")
    if len(nb) > NAME_TEXT_MAX:
        raise ValueError(f"style name too long ({len(nb)} > {NAME_TEXT_MAX} bytes)")
    if face_type not in (FACE_TYPE_NORMAL, FACE_TYPE_AOD):
        raise ValueError("face_type must be 0 (normal) or 1 (AOD)")
    blk = bytearray(NAME_SIZE)
    blk[: len(nb)] = nb
    blk[NAME_TYPE_OFF] = face_type & 0x03
    return bytes(blk)


def load_preview(png: Path, size=(230, 328)) -> Image.Image:
    return Image.open(png).convert("RGBA").resize(size, Image.LANCZOS)


def build(template_path: Path, lua_path: Path,
          bg_black: Path, bg_white: Path,
          preview_black: Path, preview_white: Path,
          out_bin: Path, face_id: str, title: str,
          style_names: tuple[str, str] = ("黑袜", "白袜"),
          emu_dir: Path | None = None, emu_image_format: str = "v9") -> dict:
    tpl = template_path.read_bytes()
    if len(tpl) < 0x3D0 or struct.unpack_from("<I", tpl, 0)[0] != MAGIC:
        raise ValueError("not a 5A A5 34 12 watchface template")
    if tpl[0x16] != 1:
        raise ValueError("expected n67 extended layout template (0x16 == 1)")
    raw_id = face_id.encode("ascii")
    if not face_id.isdigit() or len(raw_id) not in (9, 12):
        raise ValueError("face_id must be 9 or 12 decimal digits")
    title_b = title.encode("utf-8")[:63]

    # --- template native AOD face (face 1 @0x148) payloads ---
    aod_face = 0x148
    aod_sections: dict[int, list[tuple[int, int, bytes]]] = {}
    for s in range(10):
        cnt, off = struct.unpack_from("<II", tpl, aod_face + 8 + s * 8)
        rows = []
        for j in range(cnt):
            eid, res, po, ps = struct.unpack_from("<4I", tpl, off + j * 16)
            rows.append((eid, res, bytes(tpl[po : po + ps])))
        aod_sections[s] = rows
    if len(aod_sections[3]) != len(AOD_MODES):
        raise ValueError("unexpected AOD image-list count")
    aod_sections[3] = [
        (eid, res, recolor_aod_list_payload(payload, AOD_MODES[i]))
        for i, (eid, res, payload) in enumerate(aod_sections[3])
    ]

    # --- header + 4 face records (normal, AOD, normal, AOD) ---
    out = bytearray(tpl[:0xA8])
    face_offsets = [0xA8, 0x148, 0x1E8, 0x288]
    for i in range(4):
        src = 0xA8 if i % 2 == 0 else 0x148
        out += tpl[src : src + FACE_HEADER]
        out += b"\x00" * NAME_SIZE
    face0, face1, face2, face3 = face_offsets

    def append_blob(blob: bytes) -> int:
        nonlocal out
        while len(out) & 3:
            out.append(0)
        off = len(out)
        out.extend(blob)
        return off

    # --- Sec[5] files: both Luas + both backgrounds ---
    lua = lua_path.read_bytes()
    bg_imgs = [Image.open(bg_black).convert("RGBA"), Image.open(bg_white).convert("RGBA")]
    for im in bg_imgs:
        if im.size != (336, 480):
            raise ValueError(f"background must be 336x480, got {im.size}")
    bg_v8 = [encode_lvgl_v8_i8(im) for im in bg_imgs]
    files = [
        ("_lua/theme1/theme1.lua", lua),
        ("_lua/theme1/bg.bin", bg_v8[0]),
        ("_lua/theme2/theme2.lua", lua),
        ("_lua/theme2/bg.bin", bg_v8[1]),
    ]
    file_rows = []
    for idx, (name, payload) in enumerate(files):
        blk = make_sec5_payload(name, payload)
        off = append_blob(blk)
        file_rows.append((0x05000000 | idx, 0, off, len(blk)))

    # --- Sec[2] transparent tap sprites (one per tap, shared by both styles) ---
    sec2_rows = []
    sprite_ids = []
    for idx, (tname, app, x, y, w, h) in enumerate(TAPS):
        blk = encode_n67_rle_indexed(Image.new("RGBA", (w, h), (0, 0, 0, 0)), transparent=True)
        off = append_blob(blk)
        img_id = 0x02000000 | len(sec2_rows)
        sprite_ids.append(img_id)
        sec2_rows.append((img_id, 0, off, len(blk)))

    # --- Sec[9] native tap actions (shared by both normal faces) ---
    sec9_rows = []
    for idx, (tname, app, x, y, w, h) in enumerate(TAPS):
        name40 = tname.encode("ascii")[:39].ljust(40, b"\x00")
        # n67 native action widget uses the two u16 fields as (height, width) for its
        # hit rectangle: writing (h, w) makes the effective tap area the designed (w, h).
        payload = name40 + app_code(app) + struct.pack("<IHH", sprite_ids[idx], h, w)
        off = append_blob(payload)
        sec9_rows.append((0x09000000 | idx, 0, off, 56))

    # --- Sec[0] per normal face: its own Lua container + shared tap targets ---
    def make_sec0(lua_idx: int):
        rows = []
        elements = [(0x05000000 | lua_idx, 0, 0)] + [
            (0x09000000 | idx, x, y) for idx, (_, _, x, y, _, _) in enumerate(TAPS)
        ]
        for idx, (target, x, y) in enumerate(elements):
            payload = struct.pack("<IhhII", target, x, y, 0, 0)
            off = append_blob(payload)
            rows.append((idx, 0, off, 16))
        return rows

    sec0_a = make_sec0(0)  # theme1.lua (EID 0x05000000)
    sec0_b = make_sec0(2)  # theme2.lua (EID 0x05000002)

    # --- AOD payload copies (shared by both AOD faces) ---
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

    # --- tables ---
    t_sec0_a = (len(sec0_a), append_table(sec0_a))
    t_sec0_b = (len(sec0_b), append_table(sec0_b))
    t_sec2 = (len(sec2_rows), append_table(sec2_rows))
    t_sec9 = (len(sec9_rows), append_table(sec9_rows))
    # Mimic the official template: each style's Sec[5] holds its own Lua + both bg bins.
    t_sec5_a = (3, append_table([file_rows[0], file_rows[1], file_rows[3]]))
    t_sec5_b = (3, append_table([file_rows[1], file_rows[2], file_rows[3]]))
    t_aod = {s: (len(aod_rows[s]), append_table(aod_rows[s])) for s in (0, 2, 3, 7)}
    empty_off = align4(len(out))

    # --- main header ---
    out[0x1C] = 4
    out[0x1E] = 0x06
    out[0x28:0x68] = b"\x00" * 64
    out[0x28 : 0x28 + len(raw_id)] = raw_id
    out[0x68:0xA8] = b"\x00" * 64
    out[0x68 : 0x68 + len(title_b)] = title_b

    def patch_face(fo: int, sections: dict, name: str, face_type: int, preview_off: int):
        for s in range(10):
            cnt, off = sections.get(s, (0, empty_off))
            struct.pack_into("<II", out, fo + 8 + s * 8, cnt, off)
        struct.pack_into("<I", out, fo + 4, preview_off)
        out[fo + FACE_HEADER : fo + FACE_HEADER + NAME_SIZE] = make_name_block(name, face_type)

    # previews are appended after tables; patch offsets after computing
    patch_face(face0, {0: t_sec0_a, 2: t_sec2, 5: t_sec5_a, 9: t_sec9}, style_names[0], FACE_TYPE_NORMAL, 0)
    patch_face(face1, {s: t_aod[s] for s in (0, 2, 3, 7)}, style_names[0], FACE_TYPE_AOD, 0)
    patch_face(face2, {0: t_sec0_b, 2: t_sec2, 5: t_sec5_b, 9: t_sec9}, style_names[1], FACE_TYPE_NORMAL, 0)
    patch_face(face3, {s: t_aod[s] for s in (0, 2, 3, 7)}, style_names[1], FACE_TYPE_AOD, 0)

    # --- previews: one per normal style (230x328 native RLE) ---
    preview_imgs = [load_preview(preview_black), load_preview(preview_white)]
    preview_offs = []
    for pim in preview_imgs:
        while len(out) & 3:
            out.append(0)
        preview_offs.append(len(out))
        out.extend(encode_n67_rle_indexed(pim))
    struct.pack_into("<I", out, 0x20, preview_offs[0])
    struct.pack_into("<I", out, face0 + 4, preview_offs[0])
    struct.pack_into("<I", out, face2 + 4, preview_offs[1])

    out_bin.parent.mkdir(parents=True, exist_ok=True)
    out_bin.write_bytes(bytes(out))

    # --- emulator deployment files (Vela emulator uses LVGL v9) ---
    if emu_dir is not None:
        for theme, im in (("theme1", bg_imgs[0]), ("theme2", bg_imgs[1])):
            lua_dir = emu_dir / "_lua" / theme
            lua_dir.mkdir(parents=True, exist_ok=True)
            emu_bg = encode_lvgl_v9_argb8888(im) if emu_image_format == "v9" else bg_v8[0 if theme == "theme1" else 1]
            (lua_dir / f"{theme}.lua").write_bytes(lua)
            (lua_dir / "bg.bin").write_bytes(emu_bg)
        (emu_dir / "resource.bin").write_bytes(bytes(out))
        (emu_dir / "preview.bin").write_bytes(encode_lvgl_v9_argb8888(preview_imgs[0]))

    return {
        "face_id": face_id,
        "title": title,
        "style_names": list(style_names),
        "face_count": 4,
        "feature": 0x06,
        "lua_bytes": len(lua),
        "bg_black_bytes": len(bg_v8[0]),
        "bg_white_bytes": len(bg_v8[1]),
        "tap_codes": {name: app_code(app).hex() for name, app, *_ in TAPS},
        "preview_offsets": preview_offs,
        "out": str(out_bin),
        "out_size": len(out),
        "out_sha256": hashlib.sha256(bytes(out)).hexdigest(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", type=Path, default=ROOT / "base/n67_lua_face_template.bin")
    ap.add_argument("--lua", type=Path, default=ROOT / "watchface.lua")
    ap.add_argument("--bg-black", type=Path, default=ROOT / "assets/background_black.png")
    ap.add_argument("--bg-white", type=Path, default=ROOT / "assets/background_white.png")
    ap.add_argument("--preview-black", type=Path, default=ROOT / "assets/preview_black.png")
    ap.add_argument("--preview-white", type=Path, default=ROOT / "assets/preview_white.png")
    ap.add_argument("--out", type=Path, default=REPO / "dist/vela_schale.bin")
    ap.add_argument("--face-id", default="990000002")
    ap.add_argument("--title", default="白子")
    ap.add_argument("--style-a", default="黑袜")
    ap.add_argument("--style-b", default="白袜")
    ap.add_argument("--emu-dir", type=Path, default=None)
    ap.add_argument("--emu-image-format", choices=["v9", "v8"], default="v9")
    args = ap.parse_args()
    info = build(args.template, args.lua, args.bg_black, args.bg_white,
                 args.preview_black, args.preview_white, args.out,
                 args.face_id, args.title, (args.style_a, args.style_b),
                 args.emu_dir, args.emu_image_format)
    for k, v in info.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
