#!/usr/bin/env python3
"""Structural verifier for the SHIROKO NEO multi-style n67 watchface."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "watchface-common"))
sys.path.insert(0, str(ROOT))
from verify_common import (  # noqa: E402
    MAGIC,
    assert_even,
    decode_410,
    read_sec5_files,
    read_sections,
    rects_overlap,
)
import aod_design  # noqa: E402

EXPECTED_ID = "990000003"
EXPECTED_TITLE = "白子 NEO"
EXPECTED_STYLES = [("黑袜", 0), ("黑袜", 1), ("白袜", 0), ("白袜", 1)]
EXPECTED_TAPS = [
    ("tap_sport", "0100f31000000000", 2, 6, 116, 68),
    ("tap_alarm_time", "0100831200000000", 150, 12, 136, 62),
    ("tap_timer", "0100631200000000", 286, 12, 44, 62),
    ("tap_alarm_date", "0100831200000000", 150, 76, 180, 28),
    ("tap_settings", "0100631100000000", 0, 396, 72, 68),
    ("tap_steps", "0100331100000000", 72, 384, 78, 84),
    ("tap_kcal", "0100331100000000", 150, 384, 88, 84),
    ("tap_bpm", "0100331100000000", 238, 384, 88, 84),
]

LUA_REQUIRED = (
    "pageOnResume",
    "pageOnPause",
    "ScreenStateChangedCB",
    "timeHour",
    "timeMinute",
    "timeSecond",
    "dateMonth",
    "dateDay",
    "dateWeek",
    "healthStepCount",
    "healthStepProgress",
    "healthHeartRate",
    "healthCalorie",
    "healthCalorieValue",
    "systemStatusBattery",
    "systemStatusCharge",
    "weatherCurrentTemperature",
    "bg.bin",
    "START_OPA = 97",
    "FRAMES = 13",
    "PERIOD = 15",
    "MIN_OPA = 1",
    "park_veil",
    "arm_veil",
    "pause_fallback()",
    "resume_fallback()",
    "step_bar:set",
)
LUA_FORBIDDEN = (
    "duration = 150",
    "open_detail",
    "make_tap_area",
)


def check_lua(lua: str) -> None:
    for needle in LUA_REQUIRED:
        assert needle in lua, needle
    for needle in LUA_FORBIDDEN:
        assert needle not in lua, needle
    # Only the single helper in `sub()` may call dataman.subscribe.
    assert lua.count("dataman.subscribe") == 1, "unexpected extra dataman.subscribe"
    assert lua.count("if not state.screenOn then return end") >= 4, "missing screenOn refresh guards"
    assert "state.year" not in lua, "unused state.year"
    assert "state.month" in lua, "dateMonth state missing"


def check_aod(d: bytes, secs: list[tuple[int, int]], label: str) -> dict:
    # 7 Sec[0] elements: overlay + hour + minute + month + slash + day + weekday
    assert secs[0][0] == 7, (label, "Sec[0] elements", secs[0][0])
    # 2 Sec[2] images: full-screen overlay + slash
    assert secs[2][0] == 2, (label, "Sec[2] images", secs[2][0])
    assert secs[3][0] == 4, (label, "Sec[3] lists", secs[3][0])
    assert secs[7][0] == 5, (label, "Sec[7] widgets", secs[7][0])

    # extract rows
    sections: dict[int, list[tuple[int, int, bytes]]] = {}
    for s in (0, 2, 3, 7):
        cnt, off = secs[s]
        rows = []
        for i in range(cnt):
            eid, res, po, ps = struct.unpack_from("<4I", d, off + i * 16)
            rows.append((eid, res, bytes(d[po : po + ps])))
        sections[s] = rows

    # Sec[0] targets/positions
    elems = [struct.unpack_from("<Ihh", p, 0) for _e, _r, p in sections[0]]
    assert elems[0] == (aod_design.EID_OVERLAY_IMAGE, 0, 0), elems[0]
    assert elems[1] == (aod_design.EID_HOUR_WIDGET, 32, 142), elems[1]
    assert elems[2] == (aod_design.EID_MINUTE_WIDGET, 182, 142), elems[2]
    assert elems[3] == (aod_design.EID_MONTH_WIDGET, 84, 340), elems[3]
    assert elems[4] == (aod_design.EID_SLASH_IMAGE, 136, 343), elems[4]
    assert elems[5] == (aod_design.EID_DAY_WIDGET, 150, 340), elems[5]
    assert elems[6] == (aod_design.EID_WEEKDAY_WIDGET, 212, 347), elems[6]

    # Sec[2] image formats/dimensions
    img_by_eid = {eid: p for eid, _r, p in sections[2]}
    ov = img_by_eid[aod_design.EID_OVERLAY_IMAGE]
    ow, oh = decode_410(ov)
    assert (ow, oh) == (336, 480), (ow, oh)
    assert_even("AOD overlay", ow, oh)
    sw, sh = decode_410(img_by_eid[aod_design.EID_SLASH_IMAGE])
    assert (sw, sh) == (10, 24), (sw, sh)
    assert_even("AOD slash", sw, sh)

    # Sec[3] lists: counts + even dims + exact expected dims
    expected = [(10, 60, 104), (10, 60, 104), (10, 22, 30), (7, 42, 16)]
    for i, (eid, _r, payload) in enumerate(sections[3]):
        assert eid == (0x03000007 + i), (label, i, hex(eid))
        assert payload[0] == 0x10
        count = payload[1]
        w, h = struct.unpack_from("<HH", payload, 4)
        ec, ew, eh = expected[i]
        assert (count, w, h) == (ec, ew, eh), (label, i, count, w, h)
        assert_even(f"{label} list {i}", w, h)

    # Sec[7] widgets: exact IDs
    assert [eid for eid, _r, _p in sections[7]] == [
        0x07000003, 0x07000004, 0x07000005, 0x07000006, 0x07000018
    ], [hex(eid) for eid, _r, _p in sections[7]]

    stats = aod_design.aod_lit_stats(sections)
    assert 150 <= stats["max_rgb"] <= 165, stats
    assert stats["lit_ratio"] <= 0.15, stats
    assert stats["lit_pixels"] >= 5000, stats  # designed content, not an empty overlay
    return stats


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
    cnt2, off2 = s0[2]
    assert cnt2 == len(EXPECTED_TAPS)
    sprites = {}
    for i in range(cnt2):
        eid, res, po, ps = struct.unpack_from("<4I", d, off2 + i * 16)
        assert eid == (0x02000000 | i)
        sw, sh = decode_410(d[po : po + ps])
        assert_even(f"sprite {i}", sw, sh)
        sprites[eid] = (sw, sh)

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
        # n67 native action widget reads trailing u16 as (height, width); builder writes (h, w)
        assert (fw, fh) == (h, w), (name, fw, fh, w, h)
        assert sprites[img_id] == (w, h)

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
    check_lua(lua)
    bgs = [files0[0x05000001][1], files0[0x05000003][1]]
    for bg in bgs:
        hdr = struct.unpack_from("<I", bg, 0)[0]
        cf, w, h = hdr & 0x1F, (hdr >> 10) & 0x7FF, (hdr >> 21) & 0x7FF
        assert (cf, w, h) == (0x0A, 336, 480), (cf, w, h)
        assert_even("background", w, h)
        assert len(bg) == 4 + 1024 + w * h
    assert bgs[0] != bgs[1], "two styles must have different backgrounds"

    # --- AOD faces 1 and 3 share the same custom neon-halo tables ---
    assert s1[0] == s3[0] and s1[2] == s3[2] and s1[3] == s3[3] and s1[7] == s3[7]
    stats1 = check_aod(d, s1, "shirako AOD face 1")
    stats3 = check_aod(d, s3, "shirako AOD face 3")
    assert stats1 == stats3

    print("OK", path.name, len(d), "bytes")
    print("face_id", fid, "title", title, "styles", [(n, f"type{t}") for n, t in EXPECTED_STYLES])
    print("previews", f"{pw}x{ph}", "+", f"{pw2}x{ph2}", "lua", len(lua.encode()), "bytes",
          "bg", len(bgs[0]), "x2", "AOD lists", s1[3][0])
    print("taps", [(n, c) for n, c, *_ in EXPECTED_TAPS])
    print(f"AOD max RGB {stats1['max_rgb']}, lit {stats1['lit_ratio']:.2%} ({stats1['lit_pixels']} px)")


if __name__ == "__main__":
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "dist/vela_shirako.bin"
    main(p)
