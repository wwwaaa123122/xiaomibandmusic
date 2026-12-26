#!/usr/bin/env python3
"""Structural verifier for the SCHALE white-cat multi-style n67 watchface."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

MAGIC = 0x1234A55A
EXPECTED_ID = "120917399903"
EXPECTED_TITLE = "白猫"
EXPECTED_STYLES = [("黑袜", 0), ("黑袜", 1), ("白袜", 0), ("白袜", 1)]
EXPECTED_TAPS = [
    ("tap_sport", "0100f31000000000", 4, 6, 102, 56),
    ("tap_alarm_date", "0100831200000000", 150, 6, 178, 34),
    ("tap_alarm_time", "0100831200000000", 144, 40, 116, 70),
    ("tap_timer", "0100631200000000", 262, 40, 72, 70),
    ("tap_settings", "0100631100000000", 4, 420, 102, 54),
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


def rects_overlap(a, b) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def main(path: Path) -> None:
    # native tap zones: inside 336x480 and mutually non-overlapping
    for name, _code, x, y, w, h in EXPECTED_TAPS:
        assert 0 <= x and 0 <= y and x + w <= 336 and y + h <= 480, (name, x, y, w, h)
    for i in range(len(EXPECTED_TAPS)):
        for j in range(i + 1, len(EXPECTED_TAPS)):
            a = EXPECTED_TAPS[i]
            b = EXPECTED_TAPS[j]
            assert not rects_overlap(a[2:], b[2:]), (a[0], b[0])
    # Lua steps/calories tap zones: inside screen, non-overlapping with each other/native taps
    lua_buttons = {"cal_btn": (216, 388, 114, 42), "steps_btn": (216, 431, 114, 42)}
    for name, r in lua_buttons.items():
        assert 0 <= r[0] and 0 <= r[1] and r[0] + r[2] <= 336 and r[1] + r[3] <= 480, (name, r)
        for tname, _c, x, y, w, h in EXPECTED_TAPS:
            assert not rects_overlap(r, (x, y, w, h)), (name, tname)
    assert not rects_overlap(lua_buttons["cal_btn"], lua_buttons["steps_btn"])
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

    face_base = 0xA8
    faces = [face_base + i * 0xA0 for i in range(4)]
    prevs = [struct.unpack_from("<I", d, fo + 4)[0] for fo in faces]
    assert prevs[0] == prv and prevs[1] == 0 and prevs[3] == 0
    assert prevs[2] not in (0, prv)
    pw2, ph2 = decode_410(d[prevs[2]:])
    assert (pw2, ph2) == (230, 328)
    assert d[prv : prv + 400] != d[prevs[2] : prevs[2] + 400]

    for i, fo in enumerate(faces):
        assert struct.unpack_from("<I", d, fo)[0] == 0x80000000
        name_blk = d[fo + 0x58 : fo + 0xA0]
        assert len(name_blk) == 0x48
        text = name_blk[:0x40].split(b"\0", 1)[0].decode("utf-8")
        assert text == EXPECTED_STYLES[i][0], (i, text)
        assert name_blk[0x44] == EXPECTED_STYLES[i][1], (i, name_blk[0x44])
        assert name_blk[0x45:0x48] == b"\0\0\0"

    def secs(fo):
        return [struct.unpack_from("<II", d, fo + 8 + s * 8) for s in range(10)]

    s0, s1, s2, s3 = [secs(fo) for fo in faces]

    # --- normal faces 0 and 2: Sec[0]/Sec[2]/Sec[5]/Sec[9] ---
    assert s0[2] == s2[2] and s0[9] == s2[9], "shared sprite/tap tables expected"
    # Sec[2] sprites: one unique transparent sprite per tap
    cnt2, off2 = s0[2]
    assert cnt2 == len(EXPECTED_TAPS)
    sprites = {}
    for i in range(cnt2):
        eid, res, po, ps = struct.unpack_from("<4I", d, off2 + i * 16)
        assert eid == (0x02000000 | i)
        sprites[eid] = decode_410(d[po : po + ps])

    # Sec[9] taps: app codes + sprite IDs + sizes
    cnt9, off9 = s0[9]
    assert cnt9 == len(EXPECTED_TAPS)
    taps = []
    for i, (name, code, x, y, w, h) in enumerate(EXPECTED_TAPS):
        eid, res, po, ps = struct.unpack_from("<4I", d, off9 + i * 16)
        assert eid == (0x09000000 | i) and ps == 56
        raw = d[po : po + 56]
        assert raw[:40].split(b"\0", 1)[0].decode() == name
        assert raw[40:48].hex() == code, (name, raw[40:48].hex())
        img_id, tw, th = struct.unpack_from("<IHH", raw, 48)
        assert img_id == (0x02000000 | i), (name, hex(img_id))
        assert (tw, th) == (w, h) and sprites[img_id] == (w, h)
        taps.append((name, code, x, y, w, h))

    # Sec[0] per normal face: its own Lua container + shared tap elements
    for fi, fo in zip((0, 2), (faces[0], faces[2])):
        cnt0, off0 = secs(fo)[0]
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
    def read_files(fo):
        cnt5, off5 = secs(fo)[5]
        out = {}
        for i in range(cnt5):
            eid, res, po, ps = struct.unpack_from("<4I", d, off5 + i * 16)
            packed = struct.unpack_from("<I", d, po)[0]
            nl, dl = packed >> 24, packed & 0xFFFFFF
            name = d[po + 20 : po + 20 + nl].decode()
            payload = d[po + 20 + nl : po + 20 + nl + dl]
            assert ps == 20 + nl + dl
            out[eid] = (name, payload)
        return out

    files0 = read_files(faces[0])
    files2 = read_files(faces[2])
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
    for needle in ("pageOnResume", "pageOnPause", "ScreenStateChangedCB", "timeSecond",
                   "healthStepCount", "healthCalorie", "healthStepTarget", "healthCalorieTarget",
                   "healthStepProgress", "healthCalorieProgress", "bg.bin",
                   "START_OPA = 97", "FRAMES = 13", "PERIOD = 15", "MIN_OPA = 1",
                   "park_veil", "arm_veil", "open_detail", "close_detail", "onClicked",
                   "步数", "卡路里", "返回"):
        assert needle in lua, needle
    assert "duration = 150" not in lua, "old 150ms black fade still present"
    # steps/calories Lua tap areas must be large enough and non-overlapping
    assert "make_tap_area(216, 388, 114, 42" in lua
    assert "make_tap_area(216, 431, 114, 42" in lua
    bgs = [files0[0x05000001][1], files0[0x05000003][1]]
    for bg in bgs:
        hdr = struct.unpack_from("<I", bg, 0)[0]
        cf, w, h = hdr & 0x1F, (hdr >> 10) & 0x7FF, (hdr >> 21) & 0x7FF
        assert (cf, w, h) == (0x0A, 336, 480), (cf, w, h)
        assert len(bg) == 4 + 1024 + w * h
    assert bgs[0] != bgs[1], "two styles must have different backgrounds"

    # --- AOD faces 1 and 3 ---
    aod_max_rgb = 0
    for fi, fo in ((1, faces[1]), (3, faces[3])):
        sec = secs(fo)
        assert sec[5][0] == 0 and sec[9][0] == 0
        for s in (0, 2, 3, 7):
            assert sec[s][0] > 0, (fi, s)
        cnt13, off13 = sec[3]
        assert cnt13 == 6, (fi, cnt13)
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
                # AOD palette is dimmed to factor 0.62 (max RGB ~158) to match START_OPA=97
                pal = raw[:1024]
                mx = 0
                for k in range(0, 1024, 4):
                    b, g, r, a = pal[k : k + 4]
                    if a:
                        mx = max(mx, r, g, b)
                assert mx <= 165, (fi, i, mx)
                aod_max_rgb = max(aod_max_rgb, mx)
            assert pos == len(payload)
    # both AOD faces share the same native AOD tables
    assert s1[0] == s3[0] and s1[2] == s3[2] and s1[3] == s3[3] and s1[7] == s3[7]
    # brightest AOD digits are 255 * 0.62 = 158 after dimming (paired with START_OPA=97)
    assert 150 <= aod_max_rgb <= 165, aod_max_rgb

    print("OK", path.name, len(d), "bytes")
    print("face_id", fid, "title", title, "styles", [(n, f"type{t}") for n, t in EXPECTED_STYLES])
    print("previews", f"{pw}x{ph}", "+", f"{pw2}x{ph2}", "lua", len(lua.encode()), "bytes",
          "bg", len(bgs[0]), "x2", "AOD lists", 6)
    print("taps", [(n, c) for n, c, *_ in EXPECTED_TAPS])


if __name__ == "__main__":
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "dist/vela_schale.bin"
    main(p)
