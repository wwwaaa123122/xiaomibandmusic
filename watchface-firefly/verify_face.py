#!/usr/bin/env python3
"""Structural verifier for the built Firefly n67 watchface."""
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
    read_rows,
    read_sec5_files,
    read_sections,
    rects_overlap,
)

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
            a, b = EXPECTED_TAPS[i], EXPECTED_TAPS[j]
            assert not rects_overlap(a[2:], b[2:]), (a[0], b[0])
    d = path.read_bytes()
    assert struct.unpack_from("<I", d, 0)[0] == MAGIC
    assert d[0x16] == 1
    assert d[0x1C] == 2
    assert d[0x1E] == 0x06
    fid = d[0x28:0x68].split(b"\0", 1)[0].decode()
    title = d[0x68:0xA8].split(b"\0", 1)[0].decode("utf-8")
    assert fid == "990000001", fid
    assert title == "流萤", title

    # preview
    prv = struct.unpack_from("<I", d, 0x20)[0]
    pw, ph = decode_410(d[prv:])
    assert (pw, ph) == (230, 328), (pw, ph)
    assert_even("preview", pw, ph)

    face0 = 0xA8
    assert struct.unpack_from("<I", d, face0 + 4)[0] == prv
    secs = read_sections(d, face0)
    # Sec[0]
    cnt0, off0 = secs[0]
    assert cnt0 == len(EXPECTED_TAPS) + 1
    rows0 = []
    for i in range(cnt0):
        eid, res, po, ps = struct.unpack_from("<4I", d, off0 + i * 16)
        assert eid == i and ps == 16
        rows0.append(struct.unpack_from("<IhhII", d, po))
    assert rows0[0][:3] == (0x05000000, 0, 0)

    # Sec[5]
    files = read_sec5_files(d, secs[5])
    assert set(files) == {0x05000000, 0x05000001}, sorted(hex(x) for x in files)
    assert files[0x05000000][0] == "_lua/theme1/theme1.lua"
    assert files[0x05000001][0] == "_lua/theme1/bg.bin"
    lua = files[0x05000000][1].decode("utf-8")
    check_lua_static(lua)
    bg = files[0x05000001][1]
    hdr = struct.unpack_from("<I", bg, 0)[0]
    cf, w, h = hdr & 0x1F, (hdr >> 10) & 0x7FF, (hdr >> 21) & 0x7FF
    assert (cf, w, h) == (0x0A, 336, 480), (cf, w, h)
    assert_even("background", w, h)
    assert len(bg) == 4 + 1024 + w * h

    # Sec[2] hit sprites
    cnt2, off2 = secs[2]
    sprites = {}
    for i in range(cnt2):
        eid, res, po, ps = struct.unpack_from("<4I", d, off2 + i * 16)
        assert eid == (0x02000000 | i)
        sw, sh = decode_410(d[po : po + ps])
        assert_even(f"sprite {i}", sw, sh)
        sprites[eid] = (sw, sh)

    # Sec[9] taps
    cnt9, off9 = secs[9]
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
        assert rows0[i + 1][:3] == (eid, x, y), (name, rows0[i + 1])

    # AOD face: trimmed to hour/minute only, dimmed palette, low lit-pixel ratio
    face1 = 0x148
    assert struct.unpack_from("<I", d, face1 + 4)[0] == 0
    secs1 = read_sections(d, face1)
    assert secs1[5][0] == 0
    aod_max_rgb, aod_lit_ratio = check_aod_face(d, secs1, label="firefly AOD")

    print("OK", path.name, len(d), "bytes")
    print("face_id", fid, "title", title, "preview", f"{pw}x{ph}")
    print("lua", len(lua.encode()), "bytes, bg", len(bg), "bytes, AOD lists", secs1[3][0])
    print("taps", [(n, c) for n, c, *_ in EXPECTED_TAPS])
    print(f"AOD max RGB {aod_max_rgb}, lit {aod_lit_ratio:.2%}")


if __name__ == "__main__":
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "dist/vela_firefly.bin"
    main(p)
