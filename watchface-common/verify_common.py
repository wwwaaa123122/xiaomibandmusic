#!/usr/bin/env python3
"""Shared structural/static verifier helpers for the n67 Lua watchfaces."""
from __future__ import annotations

import struct

MAGIC = 0x1234A55A
SCREEN_W = 336
SCREEN_H = 480

# xiaomi-lua-watchface: AMOLED AOD lit pixels should stay well below ~15-20%.
AOD_LIT_MAX = 0.15
AOD_MAX_RGB_MIN = 150
AOD_MAX_RGB_MAX = 165

# Lua lines that must be present after the timer/AOD/calorie safety fixes.
LUA_REQUIRED = (
    "pageOnResume",
    "pageOnPause",
    "ScreenStateChangedCB",
    "timeSecond",
    "healthStepCount",
    "healthCalorie",
    "healthCalorieValue",
    "bg.bin",
    "START_OPA = 97",
    "FRAMES = 13",
    "PERIOD = 15",
    "MIN_OPA = 1",
    "park_veil",
    "arm_veil",
    "pause_fallback()",
    "resume_fallback()",
)
LUA_FORBIDDEN = (
    "duration = 150",
    "open_detail",
    "make_tap_area",
)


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


def read_sections(d: bytes, face_off: int) -> list[tuple[int, int]]:
    return [struct.unpack_from("<II", d, face_off + 8 + s * 8) for s in range(10)]


def read_rows(d: bytes, off: int, cnt: int) -> list[tuple[int, int, int, int]]:
    return [struct.unpack_from("<4I", d, off + i * 16) for i in range(cnt)]


def read_sec5_files(d: bytes, sec5: tuple[int, int]) -> dict[int, tuple[str, bytes]]:
    cnt5, off5 = sec5
    out: dict[int, tuple[str, bytes]] = {}
    for i in range(cnt5):
        eid, _res, po, ps = struct.unpack_from("<4I", d, off5 + i * 16)
        packed = struct.unpack_from("<I", d, po)[0]
        nl, dl = packed >> 24, packed & 0xFFFFFF
        name = d[po + 20 : po + 20 + nl].decode()
        payload = d[po + 20 + nl : po + 20 + nl + dl]
        assert ps == 20 + nl + dl
        out[eid] = (name, payload)
    return out


def assert_even(label: str, w: int, h: int) -> None:
    assert w % 2 == 0 and h % 2 == 0, f"{label}: odd dimensions {w}x{h}"


def check_lua_static(lua: str) -> None:
    for needle in LUA_REQUIRED:
        assert needle in lua, needle
    for needle in LUA_FORBIDDEN:
        assert needle not in lua, needle
    # Only the single helper in `sub()` may call dataman.subscribe; any other
    # occurrence would risk nested subscriptions (bootloop).
    assert lua.count("dataman.subscribe") == 1, "unexpected extra dataman.subscribe"
    # refresh_time/refresh_date/refresh_stats must all ignore screen-off updates.
    assert lua.count("if not state.screenOn then return end") >= 3, "missing screenOn refresh guards"
    # screen-off paths must pause the fallback timer; wake path must resume it.
    assert "pause_fallback()" in lua and "resume_fallback()" in lua
    assert "state.year" not in lua and "state.month" not in lua, "dead year/month state"


def check_aod_face(
    d: bytes,
    secs: list[tuple[int, int]],
    *,
    label: str = "AOD",
) -> tuple[int, float]:
    """Verify redesigned AOD (HH:MM + MM/DD + weekday) and return (max RGB, lit ratio)."""
    assert secs[0][0] == 6, (label, "Sec[0] elements", secs[0][0])
    assert secs[2][0] == 1, (label, "Sec[2] slash sprite", secs[2][0])
    assert secs[3][0] == 4, (label, "Sec[3] image lists", secs[3][0])
    assert secs[7][0] == 5, (label, "Sec[7] widgets", secs[7][0])
    # Slash sprite is a 0x410 indexed image with even dimensions.
    _cnt2, off2 = secs[2]
    _eid, _res, po2, ps2 = struct.unpack_from("<4I", d, off2)
    sw, sh = decode_410(d[po2 : po2 + ps2])
    assert (sw, sh) == (10, 24), (sw, sh)
    assert_even("AOD slash", sw, sh)
    cnt13, off13 = secs[3]
    expected_counts = [10, 10, 10, 7]  # hour, minute, date digits, weekday
    aod_max_rgb = 0
    total = 0
    lit = 0
    for i in range(cnt13):
        eid, res, po, ps = struct.unpack_from("<4I", d, off13 + i * 16)
        payload = d[po : po + ps]
        assert payload[0] == 0x10
        count = payload[1]
        assert count == expected_counts[i], (label, i, count)
        lw, lh = struct.unpack_from("<HH", payload, 4)
        assert_even(f"{label} list {i}", lw, lh)
        lens = struct.unpack_from(f"<{count}I", payload, 12)
        pos = 12 + 4 * count
        for ln in lens:
            rawlen, raw = decode_rle(payload[pos : pos + ln])
            pos += ln
            assert rawlen == 1024 + lw * lh
            pal = raw[:1024]
            bright = bytearray(256)
            for k in range(256):
                b, g, r, a = pal[k * 4 : k * 4 + 4]
                if a:
                    mx = max(r, g, b)
                    bright[k] = mx
                    aod_max_rgb = max(aod_max_rgb, mx)
            for p in raw[1024:]:
                total += 1
                if bright[p] > 8:
                    lit += 1
        assert pos == len(payload)
    ratio = lit / total if total else 0.0
    assert AOD_MAX_RGB_MIN <= aod_max_rgb <= AOD_MAX_RGB_MAX, aod_max_rgb
    assert ratio <= AOD_LIT_MAX, f"{label} AOD lit ratio {ratio:.2%} > {AOD_LIT_MAX:.0%}"
    return aod_max_rgb, ratio
