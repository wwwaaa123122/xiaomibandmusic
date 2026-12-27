#!/usr/bin/env python3
"""Structural verifier for the SCHALE white-cat multi-style n67 watchface."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "watchface-common"))
from verify_common import (  # noqa: E402
    MAGIC,
    assert_even,
    check_aod_face,
    check_lua_static,
    decode_410,
    read_sec5_files,
    read_sections,
    rects_overlap,
)

EXPECTED_ID = "990000002"
EXPECTED_TITLE = "白子"
EXPECTED_STYLES = [("黑袜", 0), ("黑袜", 1), ("白袜", 0), ("白袜", 1)]
EXPECTED_TAPS = [
    ("tap_sport", "0100f31000000000", 2, 2, 118, 70),
    ("tap_alarm_time", "0100831200000000", 132, 2, 128, 82),
    ("tap_timer", "0100631200000000", 260, 2, 76, 82),
    ("tap_alarm_date", "0100831200000000", 200, 84, 136, 40),
    ("tap_settings", "0100631100000000", 2, 412, 112, 66),
    ("tap_calories", "0100331100000000", 200, 376, 134, 52),
    ("tap_steps", "0100331100000000", 200, 428, 134, 52),
]


def main(path: Path) -> None:
    # native tap zones: inside 336x480 and mutually non-overlapping
    for name, _code, x, y, w, h in EXPECTED_TAPS:
        assert 0 <= x and 0 <= y and x + w <= 336 and y + h <= 480, (name, x, y, w, h)
    for i in range(len(EXPECTED_TAPS)):
        for j in range(i + 1, len(EXPECTED_TAPS)):
            a = EXPECTED_TAPS[i]
            b = EXPECTED_TAPS[j]
            assert not rects_overlap(a[2:], b[2:]), (a[0], b[0])
    d = path.read_bytes()
    assert struct.unpack_from("<I", d, 0)[0] == MAGIC
    assert d[0x16] == 1
    assert d[0x1C] == 4, d[0x1C]
    assert d[0x1E] == 0x06, hex(d[0x1E])
    fid = d[0x28:0x68].split(b"\0", 1)[0].decode()
    title = d[0x68:0xA8].split(b"\0", 1)[0].decode("utf-8")
    assert fid == EXPECTED_ID, fid
    assert title == EXPECTED_TITLE, title

    # header preview + two per-style previews
    prv = struct.unpack_from("<I", d, 0x20)[0]
    pw, ph = decode_410(d[prv:])
    assert (pw, ph) == (230, 328), (pw, ph)
    assert_even("preview", pw, ph)

    face_base = 0xA8
    faces = [face_base + i * 0xA0 for i in range(4)]
    prevs = [struct.unpack_from("<I", d, fo + 4)[0] for fo in faces]
    assert prevs[0] == prv and prevs[1] == 0 and prevs[3] == 0
    assert prevs[2] not in (0, prv)
    pw2, ph2 = decode_410(d[prevs[2]:])
    assert (pw2, ph2) == (230, 328)
    assert_even("preview2", pw2, ph2)
    assert d[prv : prv + 400] != d[prevs[2] : prevs[2] + 400]

    for i, fo in enumerate(faces):
        assert struct.unpack_from("<I", d, fo)[0] == 0x80000000
        name_blk = d[fo + 0x58 : fo + 0xA0]
        assert len(name_blk) == 0x48
        text = name_blk[:0x40].split(b"\0", 1)[0].decode("utf-8")
        assert text == EXPECTED_STYLES[i][0], (i, text)
        assert name_blk[0x44] == EXPECTED_STYLES[i][1], (i, name_blk[0x44])
        assert name_blk[0x45:0x48] == b"\0\0\0"

    s0, s1, s2, s3 = [read_sections(d, fo) for fo in faces]

    # --- normal faces 0 and 2: Sec[0]/Sec[2]/Sec[5]/Sec[9] ---
    assert s0[2] == s2[2] and s0[9] == s2[9], "shared sprite/tap tables expected"
    # Sec[2] sprites: one unique transparent sprite per tap
    cnt2, off2 = s0[2]
    assert cnt2 == len(EXPECTED_TAPS)
    sprites = {}
    for i in range(cnt2):
        eid, res, po, ps = struct.unpack_from("<4I", d, off2 + i * 16)
        assert eid == (0x02000000 | i)
        sw, sh = decode_410(d[po : po + ps])
        assert_even(f"sprite {i}", sw, sh)
        sprites[eid] = (sw, sh)

    # Sec[9] taps: app codes + sprite IDs + sizes
    cnt9, off9 = s0[9]
    assert cnt9 == len(EXPECTED_TAPS)
    for i, (name, code, x, y, w, h) in enumerate(EXPECTED_TAPS):
        eid, res, po, ps = struct.unpack_from("<4I", d, off9 + i * 16)
        assert eid == (0x09000000 | i) and ps == 56
        raw = d[po : po + 56]
        assert raw[:40].split(b"\0", 1)[0].decode() == name
        assert raw[40:48].hex() == code, (name, raw[40:48].hex())
        img_id, fw, fh = struct.unpack_from("<IHH", raw, 48)
        assert img_id == (0x02000000 | i), (name, hex(img_id))
        # n67 native action widget reads the two u16 fields as (height, width) for its hit
        # rect; the builder writes (h, w) so the effective tap area equals the designed (w, h).
        assert (fw, fh) == (h, w), (name, fw, fh, w, h)
        assert sprites[img_id] == (w, h)

    # Sec[0] per normal face: its own Lua container + shared tap elements
    for fi, fo in zip((0, 2), (faces[0], faces[2])):
        cnt0, off0 = read_sections(d, fo)[0]
        assert cnt0 == len(EXPECTED_TAPS) + 1
        rows = []
        for i in range(cnt0):
            eid, res, po, ps = struct.unpack_from("<4I", d, off0 + i * 16)
            assert eid == i and ps == 16
            rows.append(struct.unpack_from("<IhhII", d, po))
        assert rows[0] == (0x05000000 | (0 if fi == 0 else 2), 0, 0, 0, 0), (fi, rows[0])
        for i, (name, code, x, y, w, h) in enumerate(EXPECTED_TAPS):
            assert rows[i + 1][:3] == (0x09000000 | i, x, y), (fi, name, rows[i + 1])

    # Sec[5] files (global EIDs): 0 theme1.lua, 1 theme1/bg.bin, 2 theme2.lua, 3 theme2/bg.bin
    files0 = read_sec5_files(d, s0[5])
    files2 = read_sec5_files(d, s2[5])
    assert set(files0) == {0x05000000, 0x05000001, 0x05000003}, sorted(hex(x) for x in files0)
    assert set(files2) == {0x05000001, 0x05000002, 0x05000003}, sorted(hex(x) for x in files2)
    assert files0[0x05000000][0] == "_lua/theme1/theme1.lua"
    assert files0[0x05000001][0] == "_lua/theme1/bg.bin"
    assert files2[0x05000002][0] == "_lua/theme2/theme2.lua"
    assert files2[0x05000003][0] == "_lua/theme2/bg.bin"
    assert files0[0x05000000][1] == files2[0x05000002][1], "both styles should share Lua"
    assert files0[0x05000001][1] == files2[0x05000001][1]
    assert files0[0x05000003][1] == files2[0x05000003][1]
    lua = files0[0x05000000][1].decode("utf-8")
    check_lua_static(lua)
    bgs = [files0[0x05000001][1], files0[0x05000003][1]]
    for bg in bgs:
        hdr = struct.unpack_from("<I", bg, 0)[0]
        cf, w, h = hdr & 0x1F, (hdr >> 10) & 0x7FF, (hdr >> 21) & 0x7FF
        assert (cf, w, h) == (0x0A, 336, 480), (cf, w, h)
        assert_even("background", w, h)
        assert len(bg) == 4 + 1024 + w * h
    assert bgs[0] != bgs[1], "two styles must have different backgrounds"

    # --- AOD faces 1 and 3: hour/minute only, dimmed palette, low lit-pixel ratio ---
    aod_stats = []
    for fi, fo in ((1, faces[1]), (3, faces[3])):
        sec = read_sections(d, fo)
        assert sec[5][0] == 0 and sec[9][0] == 0
        aod_stats.append(check_aod_face(d, sec, label=f"schale AOD face {fi}"))
    # both AOD faces share the same native AOD tables
    assert s1[0] == s3[0] and s1[2] == s3[2] and s1[3] == s3[3] and s1[7] == s3[7]
    aod_max_rgb = max(m for m, _ in aod_stats)
    aod_lit_ratio = max(r for _, r in aod_stats)

    print("OK", path.name, len(d), "bytes")
    print("face_id", fid, "title", title, "styles", [(n, f"type{t}") for n, t in EXPECTED_STYLES])
    print("previews", f"{pw}x{ph}", "+", f"{pw2}x{ph2}", "lua", len(lua.encode()), "bytes",
          "bg", len(bgs[0]), "x2", "AOD lists", s1[3][0])
    print("taps", [(n, c) for n, c, *_ in EXPECTED_TAPS])
    print(f"AOD max RGB {aod_max_rgb}, lit {aod_lit_ratio:.2%}")


if __name__ == "__main__":
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "dist/vela_schale.bin"
    main(p)
