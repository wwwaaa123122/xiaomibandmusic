#!/usr/bin/env python3
"""Structural verifier for the built Firefly n67 watchface."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

MAGIC = 0x1234A55A
EXPECTED_TAPS = [
    ("tap_sport", "0100f31000000000", 8, 12, 88, 44),
    ("tap_alarm_date", "0100831200000000", 156, 10, 168, 32),
    ("tap_alarm_time", "0100831200000000", 156, 40, 104, 64),
    ("tap_timer", "0100631200000000", 262, 40, 66, 64),
    ("tap_settings", "0100631100000000", 8, 424, 88, 44),
]


def decode_rle(stream: bytes) -> tuple[int, bytes]:
    magic, hdr = struct.unpack_from("<II", stream, 0)
    assert magic == 0x5AA521E0, hex(magic)
    blksize, rawlen = hdr & 0xF, hdr >> 4
    assert blksize == 1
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
            out.extend(stream[pos : pos + 1] * ctrl)
            pos += 1
    assert len(out) == rawlen, (len(out), rawlen)
    return rawlen, bytes(out)


def decode_410(blob: bytes) -> tuple[int, int]:
    fmt, dims, ln = struct.unpack_from("<III", blob, 0)
    assert fmt == 0x410, hex(fmt)
    w, h = dims & 0xFFFF, dims >> 16
    rawlen, raw = decode_rle(blob[12 : 12 + ln])
    assert rawlen == 1024 + w * h, (rawlen, 1024 + w * h)
    return w, h


def main(path: Path) -> None:
    d = path.read_bytes()
    assert struct.unpack_from("<I", d, 0)[0] == MAGIC
    assert d[0x16] == 1
    assert d[0x1C] == 2
    assert d[0x1E] == 0x06
    fid = d[0x28:0x68].split(b"\0", 1)[0].decode()
    title = d[0x68:0xA8].split(b"\0", 1)[0].decode("utf-8")
    assert fid == "120917399902", fid
    assert title == "流萤", title

    # preview
    prv = struct.unpack_from("<I", d, 0x20)[0]
    pw, ph = decode_410(d[prv:])
    assert (pw, ph) == (230, 328), (pw, ph)

    face0 = 0xA8
    assert struct.unpack_from("<I", d, face0 + 4)[0] == prv
    secs = [struct.unpack_from("<II", d, face0 + 8 + s * 8) for s in range(10)]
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
    cnt5, off5 = secs[5]
    assert cnt5 == 2
    files = {}
    for i in range(cnt5):
        eid, res, po, ps = struct.unpack_from("<4I", d, off5 + i * 16)
        packed = struct.unpack_from("<I", d, po)[0]
        nl, dl = packed >> 24, packed & 0xFFFFFF
        name = d[po + 20 : po + 20 + nl].decode()
        files[name] = d[po + 20 + nl : po + 20 + nl + dl]
        assert eid == (0x05000000 | i)
        assert ps == 20 + nl + dl
    assert "_lua/theme1/theme1.lua" in files and "_lua/theme1/bg.bin" in files
    lua = files["_lua/theme1/theme1.lua"].decode("utf-8")
    for needle in ("pageOnResume", "ScreenStateChangedCB", "timeSecond", "healthStepCount", "healthCalorie"):
        assert needle in lua, needle
    bg = files["_lua/theme1/bg.bin"]
    hdr = struct.unpack_from("<I", bg, 0)[0]
    cf, w, h = hdr & 0x1F, (hdr >> 10) & 0x7FF, (hdr >> 21) & 0x7FF
    assert (cf, w, h) == (0x0A, 336, 480), (cf, w, h)
    assert len(bg) == 4 + 1024 + w * h

    # Sec[2] hit sprites
    cnt2, off2 = secs[2]
    sprites = {}
    for i in range(cnt2):
        eid, res, po, ps = struct.unpack_from("<4I", d, off2 + i * 16)
        assert eid == (0x02000000 | i)
        sw, sh = decode_410(d[po : po + ps])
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
        img_id, tw, th = struct.unpack_from("<IHH", raw, 48)
        assert img_id == (0x02000000 | i), (name, hex(img_id))
        assert (tw, th) == (w, h) and sprites[img_id] == (w, h)
        assert rows0[i + 1][:3] == (eid, x, y), (name, rows0[i + 1])

    # AOD face
    face1 = 0x148
    assert struct.unpack_from("<I", d, face1 + 4)[0] == 0
    secs1 = [struct.unpack_from("<II", d, face1 + 8 + s * 8) for s in range(10)]
    assert secs1[5][0] == 0
    for s in (0, 2, 3, 7):
        assert secs1[s][0] > 0, s
    cnt13, off13 = secs1[3]
    assert cnt13 == 6
    for i in range(cnt13):
        eid, res, po, ps = struct.unpack_from("<4I", d, off13 + i * 16)
        payload = d[po : po + ps]
        assert payload[0] == 0x10
        count = payload[1]
        lw, lh = struct.unpack_from("<HH", payload, 4)
        lens = struct.unpack_from(f"<{count}I", payload, 12)
        pos = 12 + 4 * count
        for ln in lens:
            rawlen, raw = decode_rle(payload[pos : pos + ln])
            pos += ln
            assert rawlen == 1024 + lw * lh
        assert pos == len(payload)

    print("OK", path.name, len(d), "bytes")
    print("face_id", fid, "title", title, "preview", f"{pw}x{ph}")
    print("lua", len(lua.encode()), "bytes, bg", len(bg), "bytes, AOD lists", cnt13)
    print("taps", [(n, c) for n, c, *_ in EXPECTED_TAPS])


if __name__ == "__main__":
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "dist/vela_firefly.bin"
    main(p)
