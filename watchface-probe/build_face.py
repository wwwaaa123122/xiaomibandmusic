#!/usr/bin/env python3
"""
build_face.py — 把 probe.lua 打进 n67 (Band 9 Pro 3.1.190) 官方 Lua 表盘底包。

原理：
  - 底包来自官方 n67 3.1.190 full firmware 中 ID=120917345196 的 Lua 表盘 resource.bin。
  - 该表盘目录（0xd8 count / 0xdc offset）第 0 项为 `_lua/theme1/theme1.lua`。
  - 脚本把新的 Lua 内容按原格式追加到文件末尾，更新第 0 项的 offset/size，
    并写入新的 12 位表盘 ID（避免覆盖原表盘）。
  - 表盘二进制格式为 `5A A5 34 12`（与社区 vela-band-facekit 规范一致）。

用法：
  python3 watchface-probe/build_face.py
"""
from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path

MAGIC = 0x1234A55A
HEADER_SIZE = 0xA8
LUA_ENTRY_TYPE = 0x05000000


def align4(n: int) -> int:
    return (n + 3) & ~3


def parse_lua_entry(data: bytes) -> tuple[int, int, str, bytes]:
    """Return (dir_entry_offset, payload_offset, name, payload_data)."""
    count, dir_off = struct.unpack_from("<II", data, 0xD8)
    for i in range(count):
        entry_off = dir_off + i * 16
        element_id, _reserved, payload_off, payload_size = struct.unpack_from("<4I", data, entry_off)
        if (element_id & 0xFF000000) != LUA_ENTRY_TYPE:
            continue
        packed = struct.unpack_from("<I", data, payload_off)[0]
        name_len = packed >> 24
        data_len = packed & 0xFFFFFF
        name = data[payload_off + 20 : payload_off + 20 + name_len].decode("ascii", "strict")
        if not name.endswith(".lua"):
            continue
        payload = data[payload_off + 20 + name_len : payload_off + 20 + name_len + data_len]
        return entry_off, payload_off, name, payload
    raise ValueError("template has no Lua entry in Sec[5]")


def patch_native_sections(data: bytearray) -> None:
    """Keep only the Lua container in Sec[0]; hide native images/lists/widgets."""
    face_header = 0xA8
    # Sec[0]: keep only row 0 (target 0x05000000 = Lua container)
    struct.pack_into("<I", data, face_header + 8, 1)
    # Sec[2] images, Sec[3] image lists, Sec[7] native widget props: disable
    for sec in (2, 3, 7):
        struct.pack_into("<I", data, face_header + 8 + sec * 8, 0)


def patch_face_id(data: bytearray, face_id: str) -> None:
    if not face_id.isdigit() or len(face_id) != 12:
        raise ValueError("face_id must be exactly 12 decimal digits")
    raw = face_id.encode("ascii")
    data[0x28:0x68] = b"\x00" * 64
    data[0x28 : 0x28 + len(raw)] = raw


def build(template_path: Path, lua_path: Path, out_path: Path, face_id: str) -> dict:
    template = template_path.read_bytes()
    if len(template) < 0xE0 or struct.unpack_from("<I", template, 0)[0] != MAGIC:
        raise ValueError("not a 5A A5 34 12 watchface template")

    entry_off, old_payload_off, lua_name, old_lua = parse_lua_entry(template)
    script = lua_path.read_bytes()
    if len(script) >= 0x1000000:
        raise ValueError("Lua script too large")
    name_b = lua_name.encode("ascii")
    if len(name_b) >= 256:
        raise ValueError("Lua entry name too long")

    data = bytearray(template)
    patch_face_id(data, face_id)
    patch_native_sections(data)

    # Append new payload aligned to 4 bytes, update the existing directory entry.
    pad = (-len(data)) & 3
    data.extend(b"\x00" * pad)
    payload_off = len(data)
    packed = (len(name_b) << 24) | len(script)
    payload = struct.pack("<I", packed) + (b"\x00" * 16) + name_b + script
    data.extend(payload)
    struct.pack_into("<4I", data, entry_off, LUA_ENTRY_TYPE, 0, payload_off, len(payload))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(data))

    return {
        "template": str(template_path),
        "template_sha256": hashlib.sha256(template).hexdigest(),
        "lua_name": lua_name,
        "old_payload_off": old_payload_off,
        "old_lua_len": len(old_lua),
        "new_payload_off": payload_off,
        "new_payload_len": len(payload),
        "script_len": len(script),
        "face_id": face_id,
        "out": str(out_path),
        "out_size": len(data),
        "out_sha256": hashlib.sha256(bytes(data)).hexdigest(),
    }


def main() -> None:
    root = Path(__file__).resolve().parent
    repo = root.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", type=Path, default=root / "base/n67_lua_face_template.bin")
    ap.add_argument("--lua", type=Path, default=root / "probe.lua")
    ap.add_argument("--out", type=Path, default=repo / "dist/vela_lua_probe.bin")
    ap.add_argument("--face-id", default="120917399901")
    args = ap.parse_args()

    info = build(args.template, args.lua, args.out, args.face_id)
    for k, v in info.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
