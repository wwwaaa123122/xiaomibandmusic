#!/usr/bin/env python3
"""
flash_ap.py — 通过 BLE lcproto 服务把修补后的 AP 镜像写入小米手环 9 Pro (n67) /dev/flash_ap

依赖：
    pip install bleak

用法：
    python3 tools/flash_ap.py --image firmware/vela_ap_3.1.190_btfix_flash.bin
    python3 tools/flash_ap.py --address AA:BB:CC:DD:EE:FF --yes
    python3 tools/flash_ap.py --self-test        # 不连蓝牙，用 mock 设备验证协议和镜像

注意：高风险操作。仅适用于 n67 3.1.190，刷写前请确认镜像、备份数据并接受风险。
"""
import argparse
import asyncio
import struct
import sys
import time
import zlib
from pathlib import Path

SERVICE_UUID = "1b7e8251-2877-41c3-b46e-cf057c562023"
CHAR_UUID = "8ac32d3f-5cb9-4d44-bec2-ee689169f626"
CHUNK_DATA_SIZE = 4480
CHUNK_TOKEN = "4484"


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def validate_image(data: bytes):
    if len(data) < 0x810:
        return False, "镜像太小"
    magic = struct.unpack_from("<I", data, 0x800)[0]
    stored = struct.unpack_from("<I", data, 0x804)[0]
    size = struct.unpack_from("<I", data, 0x808)[0]
    buf = bytearray(data)
    buf[0:4] = b"\xff\xff\xff\xff"
    buf[0x800:0x80C] = b"\x00" * 12
    calc = crc32(bytes(buf))
    ok = magic == 0xDEADDEAD and size == len(data) and stored == calc
    magic0 = struct.unpack_from("<I", data, 0)[0]
    return ok, {
        "magic": magic,
        "stored_crc": stored,
        "calc_crc": calc,
        "size": size,
        "magic0": magic0,
        "is_flash_magic": magic0 == 0xBE57EC1C,
        "is_source_magic": magic0 == 0xFFFFFFFF,
    }


def parse_notification(data: bytes):
    """Return ('export', size) / ('status', code) / ('other', text) / None."""
    if not data:
        return None
    if data[0] == 0x40 and len(data) >= 5:
        size = int.from_bytes(data[1:5], "big")
        return ("export", size)
    i = 0
    while i + 5 <= len(data) and data[i] == 0x40:
        i += 5
    text = data[i:].decode("latin1", "replace")
    for j in range(0, max(0, len(text) - 2)):
        if text[j : j + 3].isdigit():
            return ("status", text[j : j + 3])
    return ("other", text)


class ProtocolError(RuntimeError):
    pass


class Flasher:
    def __init__(self, transport, log=print, timeout=20.0, chunk_size=CHUNK_DATA_SIZE):
        self.t = transport
        self.log = log
        self.timeout = timeout
        self.chunk_size = chunk_size

    async def send_command(self, cmd: str):
        await self.t.write(cmd.encode("ascii"))

    async def wait_event(self, predicate, timeout):
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            ev = await self.t.next_event(remaining)
            if ev is None:
                return None
            if predicate(ev):
                return ev

    async def probe_path(self, path: str, timeout=3.0):
        await self.send_command("061" + path)
        ev = await self.wait_event(
            lambda e: e[0] == "export" or (e[0] == "status" and e[1] in ("331", "340")),
            timeout,
        )
        if ev is None:
            return False, "timeout"
        if ev[0] == "export":
            return True, ev[1]
        return False, "status " + ev[1]

    async def flash(self, image: bytes, path="/dev/flash_ap", on_progress=None):
        ok, info = validate_image(image)
        if not ok:
            raise ProtocolError(f"镜像自检失败: {info}")
        self.log(
            f"镜像校验通过: size={len(image)} crc=0x{info['stored_crc']:08x} "
            f"magic0=0x{info['magic0']:08x}"
        )

        # AT 握手（忽略超时）
        await self.send_command("00AT^START")
        ev = await self.wait_event(lambda e: e[0] in ("other", "status"), 1.2)
        if ev and ev[0] == "other":
            self.log("AT 握手: " + ev[1].strip())
        await asyncio.sleep(0.1)

        self.log(f"探测 {path} ...")
        ok, val = await self.probe_path(path)
        if not ok:
            raise ProtocolError(
                f"无法访问 {path} ({val})。设备可能不在急救/工厂模式，或未开放 lcproto。"
            )
        self.log(f"路径可用，返回大小字段: {val}")

        size = len(image)
        cmd = f"33{CHUNK_TOKEN},{path},{size}"
        self.log("发送写入请求: " + cmd)
        await self.send_command(cmd)
        ev = await self.wait_event(
            lambda e: e[0] == "status" and e[1] in ("330", "331", "310", "340"), 5.0
        )
        if ev is None:
            raise ProtocolError("设备未响应写入请求（等待 330 超时）")
        if ev[1] in ("331", "340"):
            raise ProtocolError(f"设备拒绝打开 {path}（状态 {ev[1]}）")
        self.log(f"设备已打开文件（状态 {ev[1]}），开始发送 {size} 字节...")

        offset = 0
        chunk_idx = 0
        completed = False
        last_ack = None
        while offset < size:
            end = min(offset + self.chunk_size, size)
            data = image[offset:end]
            packet = data + struct.pack("<I", crc32(data))
            acked = False
            for attempt in range(1, 4):
                await self.t.write(packet)
                ev = await self.wait_event(
                    lambda e: e[0] == "status"
                    and e[1] in ("310", "311", "320", "321", "340"),
                    self.timeout,
                )
                if ev is None:
                    raise ProtocolError(f"等待块 {chunk_idx} 确认超时（offset={offset}）")
                code = ev[1]
                if code == "311":
                    self.log(f"块 {chunk_idx} CRC 错（311），重发 {attempt}/3")
                    continue
                if code == "321":
                    raise ProtocolError(f"设备报告大小错误（321），offset={offset}")
                if code == "340":
                    if end >= size:
                        completed = True
                        acked = True
                        last_ack = code
                        break
                    raise ProtocolError(f"设备报告写入错误（340），offset={offset}")
                if code == "320":
                    completed = True
                    acked = True
                    last_ack = code
                    break
                acked = True
                last_ack = code
                break
            if not acked:
                raise ProtocolError(f"块 {chunk_idx} 连续 3 次 CRC 失败 (offset={offset})")
            offset = end
            chunk_idx += 1
            if on_progress:
                on_progress(offset, size)
            if completed:
                break
            await asyncio.sleep(0.001)

        if not completed:
            ev = await self.wait_event(
                lambda e: e[0] == "status" and e[1] in ("320", "340"), 3.0
            )
            if ev:
                completed = True
                last_ack = ev[1]
        self.log(
            f"发送结束: offset={offset}/{size} chunks={chunk_idx} "
            f"completed={completed} last={last_ack}"
        )

        self.log("发送重启命令 00AT^REBOOT")
        try:
            await self.send_command("00AT^REBOOT")
        except Exception as e:  # noqa: BLE001
            self.log(f"重启命令发送异常: {e}")
        await asyncio.sleep(0.5)
        return {
            "ok": True,
            "bytes_sent": offset,
            "chunks": chunk_idx,
            "completed": completed,
            "last_ack": last_ack,
        }


class MockTransport:
    """Self-test mock device; does not use Bluetooth."""

    def __init__(self):
        self.events = asyncio.Queue()
        self.state = "idle"
        self.cmd = b""
        self.buf = bytearray()
        self.file_size = 0
        self.written = 0

    async def write(self, data: bytes):
        if self.state == "receiving":
            self.buf.extend(data)
            while True:
                remaining = self.file_size - self.written
                expect = min(4484, remaining + 4)
                if len(self.buf) < expect:
                    break
                chunk = bytes(self.buf[:expect])
                del self.buf[:expect]
                payload, crc = chunk[:-4], struct.unpack("<I", chunk[-4:])[0]
                if crc32(payload) != crc:
                    await self.events.put(("status", "311"))
                    continue
                self.written += len(payload)
                await self.events.put(("status", "310"))
                if self.written >= self.file_size:
                    self.state = "idle"
                    await self.events.put(("status", "320"))
            return
        self.cmd += data
        s = self.cmd.decode("latin1", "replace")
        if s.startswith("00AT^START"):
            self.cmd = b""
            await self.events.put(("other", "START=OK\r\n"))
        elif s.startswith("00AT^REBOOT"):
            self.cmd = b""
            await self.events.put(("other", "REBOOT\r\n"))
        elif s.startswith("061"):
            if "/dev/flash_ap" in s:
                self.cmd = b""
                await self.events.put(("export", 0x770000))
        elif s.startswith("33"):
            if ",/dev/flash_ap," not in s:
                return
            parts = s.split(",")
            if len(parts) < 3 or not parts[2].isdigit():
                return
            self.cmd = b""
            self.state = "receiving"
            self.file_size = int(parts[2])
            self.written = 0
            self.buf.clear()
            await self.events.put(("status", "330"))

    async def next_event(self, timeout):
        try:
            return await asyncio.wait_for(self.events.get(), timeout)
        except asyncio.TimeoutError:
            return None


class BleakTransport:
    def __init__(self, client, write_chunk=180):
        self.client = client
        self.write_chunk = write_chunk
        self.events = asyncio.Queue()

    def _on_notify(self, _sender, data: bytearray):
        ev = parse_notification(bytes(data))
        if ev:
            self.events.put_nowait(ev)

    async def start(self):
        service = await self.client.get_service(SERVICE_UUID)
        self.char = service.get_characteristic(CHAR_UUID)
        await self.client.start_notify(self.char, self._on_notify)

    async def write(self, data: bytes):
        off = 0
        chunk = self.write_chunk
        while off < len(data):
            end = min(off + chunk, len(data))
            piece = data[off:end]
            try:
                await self.client.write_gatt_char(self.char, piece, response=False)
                off = end
            except Exception:
                if chunk > 20:
                    chunk = 20
                    self.write_chunk = 20
                    print(f"[lcproto] BLE 写分片自动降到 20 字节")
                    continue
                raise
            if (off & 0x3FF) < chunk:
                await asyncio.sleep(0.001)

    async def next_event(self, timeout):
        try:
            return await asyncio.wait_for(self.events.get(), timeout)
        except asyncio.TimeoutError:
            return None


async def find_device(address, name, timeout=8.0):
    from bleak import BleakScanner

    print(f"扫描 BLE 设备（{timeout:.0f}s）...")
    try:
        devices = await BleakScanner.discover(timeout=timeout, service_uuids=[SERVICE_UUID])
    except Exception:  # 某些 bleak/BlueZ 版本不支持按 service_uuids 过滤
        devices = []
    if not devices:
        devices = await BleakScanner.discover(timeout=timeout)
    for d in devices:
        print(f"  {d.address}  {d.name or ''}")
    if address:
        for d in devices:
            if d.address.upper() == address.upper():
                return d
        raise ProtocolError(f"未找到地址 {address}")
    if name:
        for d in devices:
            if d.name and name.lower() in d.name.lower():
                return d
        raise ProtocolError(f"未找到名称包含 {name} 的设备")
    candidates = [d for d in devices if d.name and ("Band" in d.name or "Xiaomi" in d.name or "FAC" in d.name.upper())]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise ProtocolError("未找到小米手环；请确认蓝牙已开、手环在附近，或用 --address 指定")
    raise ProtocolError("找到多个候选设备，请用 --address 指定：" + ", ".join(f"{d.address}({d.name})" for d in candidates))


async def run_ble(args):
    image = Path(args.image).read_bytes()
    ok, info = validate_image(image)
    if not ok:
        raise ProtocolError(f"镜像自检失败: {info}")
    print(
        f"镜像: {args.image}  size={len(image)}  crc=0x{info['stored_crc']:08x}  "
        f"magic0=0x{info['magic0']:08x}"
    )
    if not info["is_flash_magic"] and not args.allow_non_flash_magic:
        raise ProtocolError(
            "该镜像 0x000 magic 不是 1cec57be（flash 变体）。直接写 /dev/flash_ap 请使用 "
            "vela_ap_3.1.190_btfix_flash.bin 或 vela_ap_3.1.190_stock_flash.bin；"
            "如确要继续请加 --allow-non-flash-magic"
        )
    if not args.yes:
        print("警告：将写入 /dev/flash_ap 并重启手环。仅适用于 n67 3.1.190。")
        if input("输入 YES 继续: ").strip() != "YES":
            print("已取消")
            return 1
    try:
        from bleak import BleakClient
    except ImportError as e:
        raise ProtocolError("缺少 bleak，请先执行: pip install bleak") from e
    dev = await find_device(args.address, args.name)
    print(f"连接 {dev.address} ({dev.name or ''}) ...")
    async with BleakClient(dev, timeout=20.0) as client:
        transport = BleakTransport(client, write_chunk=args.write_chunk)
        await transport.start()
        flasher = Flasher(transport, timeout=args.timeout)

        def progress(off, total):
            pct = int(off * 100 / total)
            print(f"  进度 {pct}% ({off}/{total})", end="\r", flush=True)

        if args.dry_run:
            await flasher.send_command("00AT^START")
            await flasher.wait_event(lambda e: e[0] in ("other", "status"), 1.2)
            ok, val = await flasher.probe_path(args.path)
            print(f"\n探测 {args.path}: {'OK size=' + str(val) if ok else '失败 ' + str(val)}")
            return 0 if ok else 2

        res = await flasher.flash(image, path=args.path, on_progress=progress)
        print()
        print("结果:", res)
    return 0


async def run_self_test(args):
    image = Path(args.image).read_bytes()
    transport = MockTransport()
    flasher = Flasher(transport, timeout=5.0)
    res = await flasher.flash(image)
    print("self-test result:", res)
    return 0 if res.get("ok") and res.get("completed") else 1


def main():
    ap = argparse.ArgumentParser(description="Flash patched AP image via Xiaomi lcproto BLE service")
    ap.add_argument("--image", default="firmware/vela_ap_3.1.190_btfix_flash.bin")
    ap.add_argument("--address", help="手环 BLE 地址")
    ap.add_argument("--name", help="设备名包含的字符串")
    ap.add_argument("--path", default="/dev/flash_ap")
    ap.add_argument("--write-chunk", type=int, default=180)
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--dry-run", action="store_true", help="只探测路径，不写入")
    ap.add_argument("--allow-non-flash-magic", action="store_true", help="允许写入 0x000 不是 1cec57be 的镜像（危险）")
    ap.add_argument("--self-test", action="store_true", help="用 mock 设备验证协议（不需要蓝牙）")
    ap.add_argument("--yes", action="store_true", help="跳过确认")
    args = ap.parse_args()
    try:
        if args.self_test:
            rc = asyncio.run(run_self_test(args))
        else:
            rc = asyncio.run(run_ble(args))
    except ProtocolError as e:
        print("错误:", e, file=sys.stderr)
        rc = 1
    except KeyboardInterrupt:
        print("\n已中断")
        rc = 130
    sys.exit(rc)


if __name__ == "__main__":
    main()
