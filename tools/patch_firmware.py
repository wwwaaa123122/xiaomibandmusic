#!/usr/bin/env python3
"""
patch_firmware.py — 从官方 n67 3.1.190 AP 镜像生成“蓝牙耳机页可跳转”修补镜像

修补内容（详见 docs/NATIVE_FIRMWARE_PATCH.md）：
  1. 0x3CA896: ldrh r0,[r7,#0xa] -> ldr r0,[r7,#8]
     路由解析器把完整 32 位 page id 放在 [r7+8]；原代码只取高 16 位 app id。
  2. 0x3CA8B4: 改为 B.W 0x0C080100（代码洞里的 trampoline）。
  3. 0x0C080100 处 trampoline：
        lsrs r3,r0,#16
        bne  page_id_path
        add.w r3,r4,#0x20
        bl   0x0C449BC4      ; 原 navigator（app id 路径）
        b.w  0x0C44A8BE
     page_id_path:
        add.w r3,r4,#0x20
        bl   0x0C49E274      ; goto_page_no_check_stacktop(page_id, r1, r2, r3)
        b.w  0x0C44A8BE
  4. 更新镜像自检 CRC：0x804 = CRC32(镜像，其中 0x000..0x003 按 ff ff ff ff，0x800..0x80B 按 0)
     0x800 = 0xDEADDEAD，0x808 = 镜像长度。
  5. 生成 flash 变体：0x000..0x003 = 1c ec 57 be（与 update_app 写入 /dev/flash_ap 的格式一致）；
     同时生成原厂 flash 变体，用于直接通过 lcproto 恢复原厂 AP。
"""
import argparse
import hashlib
import struct
import zlib
from pathlib import Path

BASE = 0x0C080000
TRAMP_ADDR = 0x0C080100
TRAMP_OFF = TRAMP_ADDR - BASE
PATCH_LDRH_OFF = 0x3CA896       # 0x0C44A896
PATCH_BW_OFF = 0x3CA8B4         # 0x0C44A8B4
PATCH_BW_ADDR = BASE + PATCH_BW_OFF
APP_ID_NAVIGATOR = 0x0C449BC4
GOTO_PAGE = 0x0C49E274
NAV_RETURN = 0x0C44A8BE
IMAGE_SIZE = 0x76A438


def enc_bl(addr, target):
    off = target - (addr + 4)
    assert off % 2 == 0
    S = (off >> 24) & 1
    I1 = (off >> 23) & 1
    I2 = (off >> 22) & 1
    imm10 = (off >> 12) & 0x3FF
    imm11 = (off >> 1) & 0x7FF
    J1 = (~I1 ^ S) & 1
    J2 = (~I2 ^ S) & 1
    hw1 = 0xF000 | (S << 10) | imm10
    hw2 = 0xD000 | (J1 << 13) | (J2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def enc_bw(addr, target):
    off = target - (addr + 4)
    assert off % 2 == 0
    S = (off >> 24) & 1
    I1 = (off >> 23) & 1
    I2 = (off >> 22) & 1
    imm10 = (off >> 12) & 0x3FF
    imm11 = (off >> 1) & 0x7FF
    J1 = (~I1 ^ S) & 1
    J2 = (~I2 ^ S) & 1
    hw1 = 0xF000 | (S << 10) | imm10
    hw2 = 0x9000 | (J1 << 13) | (J2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def enc_bcond(addr, target, cond):
    off = target - (addr + 4)
    assert off % 2 == 0 and -256 <= off <= 254, off
    return struct.pack("<H", 0xD000 | (cond << 8) | ((off >> 1) & 0xFF))


def build_trampoline():
    t = bytearray()
    # lsrs r3, r0, #16
    t += struct.pack("<H", 0x0C03)
    bne_off = len(t)
    t += b"\x00\x00"  # bne direct_page
    # app-id path
    t += bytes.fromhex("04f12003")  # add.w r3, r4, #0x20
    t += enc_bl(TRAMP_ADDR + len(t), APP_ID_NAVIGATOR)
    t += enc_bw(TRAMP_ADDR + len(t), NAV_RETURN)
    direct_off = len(t)
    # page-id path
    t += bytes.fromhex("04f12003")  # add.w r3, r4, #0x20
    t += enc_bl(TRAMP_ADDR + len(t), GOTO_PAGE)
    t += enc_bw(TRAMP_ADDR + len(t), NAV_RETURN)
    t[bne_off:bne_off + 2] = enc_bcond(TRAMP_ADDR + bne_off, TRAMP_ADDR + direct_off, 1)  # BNE
    return bytes(t)


def bootloader_crc(image: bytes) -> int:
    buf = bytearray(image)
    buf[0:4] = b"\xff\xff\xff\xff"  # 引导程序固定按 0xFFFFFFFF 计算前 4 字节
    buf[0x800:0x80C] = b"\x00" * 12
    return zlib.crc32(bytes(buf)) & 0xFFFFFFFF


def to_flash_image(source_image: bytes) -> bytes:
    """模拟 update_app 写入 /dev/flash_ap 时的首 4 字节 magic（1c ec 57 be）。"""
    if len(source_image) < 0x810:
        raise ValueError("image too small")
    d = bytearray(source_image)
    d[0:4] = bytes.fromhex("1cec57be")
    return bytes(d)


def patch(stock: bytes, flash_magic: bool = True) -> bytes:
    if len(stock) != IMAGE_SIZE:
        raise ValueError(f"unexpected stock image size: {len(stock):#x}, expected {IMAGE_SIZE:#x}")
    if stock[0x800:0x804] != struct.pack("<I", 0xDEADDEAD):
        raise ValueError("stock image missing 0xDEADDEAD header magic")
    if stock[PATCH_LDRH_OFF:PATCH_LDRH_OFF + 2] != bytes.fromhex("7889"):
        raise ValueError("unexpected bytes at ldrh patch site")
    if stock[PATCH_BW_OFF:PATCH_BW_OFF + 4] != bytes.fromhex("d3f81880"):
        raise ValueError("unexpected bytes at B.W patch site")
    if any(b != 0 for b in stock[TRAMP_OFF:TRAMP_OFF + 32]):
        raise ValueError("code cave at 0x100 is not empty")

    d = bytearray(stock)
    # 1) ldr r0,[r7,#8]
    d[PATCH_LDRH_OFF:PATCH_LDRH_OFF + 2] = bytes.fromhex("b868")
    # 2) B.W trampoline
    d[PATCH_BW_OFF:PATCH_BW_OFF + 4] = enc_bw(PATCH_BW_ADDR, TRAMP_ADDR)
    # 3) trampoline
    tramp = build_trampoline()
    d[TRAMP_OFF:TRAMP_OFF + len(tramp)] = tramp
    # 4) self-check header
    struct.pack_into("<I", d, 0x800, 0xDEADDEAD)
    struct.pack_into("<I", d, 0x808, len(d))
    crc = bootloader_crc(bytes(d))
    struct.pack_into("<I", d, 0x804, crc)
    # 5) magic at offset 0
    d[0:4] = bytes.fromhex("1cec57be") if flash_magic else b"\xff\xff\xff\xff"
    # verify stored CRC against bootloader formula
    assert bootloader_crc(bytes(d)) == crc
    return bytes(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock", default="firmware/vela_ap_3.1.190_stock.bin")
    ap.add_argument("--out-flash", default="firmware/vela_ap_3.1.190_btfix_flash.bin")
    ap.add_argument("--out-src", default="firmware/vela_ap_3.1.190_btfix_src.bin")
    ap.add_argument("--out-stock-flash", default="firmware/vela_ap_3.1.190_stock_flash.bin")
    args = ap.parse_args()
    stock = Path(args.stock).read_bytes()
    flash = patch(stock, flash_magic=True)
    src = patch(stock, flash_magic=False)
    stock_flash = to_flash_image(stock)
    Path(args.out_flash).write_bytes(flash)
    Path(args.out_src).write_bytes(src)
    Path(args.out_stock_flash).write_bytes(stock_flash)
    for name, data in [
        ("stock", stock),
        ("stock_flash", stock_flash),
        ("btfix_src", src),
        ("btfix_flash", flash),
    ]:
        print(
            f"{name:12s} size={len(data)} sha256={hashlib.sha256(data).hexdigest()} "
            f"crc=0x{struct.unpack_from('<I', data, 0x804)[0]:08x} "
            f"magic0=0x{struct.unpack_from('<I', data, 0)[0]:08x}"
        )


if __name__ == "__main__":
    main()
