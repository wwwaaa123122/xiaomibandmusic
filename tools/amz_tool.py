#!/usr/bin/env python3
"""
amz_tool.py - AMZ1 container encoder / decoder for Xiaomi Band 9 Pro music research.

The AMZ1 layout implemented here was reconstructed from AzkiDeck 26.12.20
(com.azuma.azkideck) decompilation (w91.java / w8.java / p93.java).  It is an
independent Python implementation for interoperability research and for the
Vela Music prototype.

AMZ1 (512-byte header, little-endian):
  0x000  char[4]   "AMZ1"
  0x004  u16       version = 1
  0x006  u16       header_size = 512
  0x008  u32       audio payload bytes
  0x00c  u32       frame count (SBC: frames; Opus: duration in SBC frames)
  0x010  u32       sample rate = 44100
  0x014  u16       SBC frame bytes (bitpool*2+12) / Opus max packet bytes
  0x016  u8        bitpool (20/28/38/44/53)
  0x017  u8        channels = 2
  0x018  u8[32]    SHA-256 of audio payload
  0x038  u16       title byte length
  0x03a  u16       artist byte length
  0x03c  u32       CRC-32 of header with bytes 60..63 zeroed
  0x040  char[192] title (UTF-8, zero padded)
  0x100  char[192] artist (UTF-8, zero padded)
  0x1c0..0x200     zero for SBC; Opus fields at 0x1f0 (see below)

Opus mode (version 2 in the type field at 0x04? No: version stays 1, header
0x04 is 1; the *codec* is distinguished by 0x1f0 == 1):
  0x1f0  u8  = 1
  0x1f2  u16 max packet bytes
  0x1f4  u32 packet count
  0x1f8  u16 pre-skip
  0x1fa  u16 960
  0x1fc  u32 0

Audio payload follows at 0x200.  The SBC payload is raw SBC frames encoded as
44.1 kHz / stereo (dual channel) / 8 blocks / 8 subbands / loudness / bitpool,
which makes every frame exactly `bitpool*2+12` bytes.

Optional trailing blocks:
  AZS1 (signed songs): 64-byte header + 16 bytes SHA-256 prefix per 64 KiB
       chunk + 256-byte license signature.
  AMF1 (cover/lyrics): 80-byte header + AMV1 media blob (cover + lyric lines).
"""
from __future__ import annotations

import argparse
import binascii
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HEADER_SIZE = 512
CODEC_SBC = 1
CODEC_OPUS = 2
BITPOOLS = (20, 28, 38, 44, 53)
DEFAULT_PALETTE = (15879067, 15680111, 8869608)  # from p93.java


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True, **kw)


def _need(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise SystemExit(f"required tool not found in PATH: {tool}")
    return path


def _clean_text(s: str, *, required: bool = False) -> bytes:
    s = " ".join(str(s).replace("\x00", "").split())
    b = s.encode("utf-8")
    if len(b) > 192:
        raise ValueError(f"text too long after UTF-8 encoding ({len(b)} > 192): {s!r}")
    if required and not b:
        raise ValueError("title must not be empty")
    return b


def _crc32(data: bytes) -> int:
    return binascii.crc32(data) & 0xFFFFFFFF


def _palette_bytes() -> bytes:
    out = bytearray()
    for v in DEFAULT_PALETTE:
        out += bytes(((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF))
    return bytes(out)


# --------------------------------------------------------------------------- #
# SBC encoding
# --------------------------------------------------------------------------- #
def encode_sbc_frames(src: str, bitpool: int = 38) -> bytes:
    """Decode any audio file with ffmpeg to 44.1k stereo, then encode SBC.

    Uses `sbcenc -B 8 -s 8 -d -b <bitpool>` (dual channel).  The resulting
    frames are exactly `bitpool*2 + 12` bytes long, matching AMZ1's SBC mode.
    """
    if bitpool not in BITPOOLS:
        raise ValueError(f"unsupported bitpool {bitpool}, expected one of {BITPOOLS}")
    _need("ffmpeg")
    _need("sbcenc")
    ffmpeg = shutil.which("ffmpeg")
    sbcenc = shutil.which("sbcenc")
    with tempfile.TemporaryDirectory(prefix="amz-") as td:
        au = os.path.join(td, "in.au")
        _run([
            ffmpeg, "-v", "error", "-y", "-i", src,
            "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16be", "-f", "au", au,
        ])
        res = _run([sbcenc, "-B", "8", "-s", "8", "-d", "-b", str(bitpool), au])
    data = res.stdout
    frame_len = bitpool * 2 + 12
    if not data or len(data) % frame_len != 0:
        raise RuntimeError(
            f"SBC encoder returned {len(data)} bytes, not a multiple of frame size {frame_len}"
        )
    # Validate SBC sync byte on every frame.
    for off in range(0, len(data), frame_len):
        if data[off] != 0x9C:
            raise RuntimeError(f"invalid SBC sync at frame offset {off}: 0x{data[off]:02x}")
    return data


# --------------------------------------------------------------------------- #
# AMZ build
# --------------------------------------------------------------------------- #
def build_amz(
    audio: bytes,
    *,
    codec: int = CODEC_SBC,
    bitpool: int = 38,
    title: str = "Untitled",
    artist: str = "",
    sframes: int | None = None,
    max_audio_bytes: int = 16 * 1024 * 1024,
) -> tuple[bytes, bytes]:
    """Return (header, payload_start) where header is exactly 512 bytes."""
    if codec != CODEC_SBC:
        raise NotImplementedError("only SBC payload assembly is implemented in this tool")
    frame_len = bitpool * 2 + 12
    if len(audio) == 0 or len(audio) % frame_len != 0:
        raise ValueError("SBC payload must be a non-empty multiple of the frame size")
    if len(audio) > max_audio_bytes:
        raise ValueError("audio payload exceeds 16 MiB")
    frames = len(audio) // frame_len
    title_b = _clean_text(title, required=True)
    artist_b = _clean_text(artist)

    hdr = bytearray(HEADER_SIZE)
    hdr[0:4] = b"AMZ1"
    struct.pack_into("<HH", hdr, 4, 1, HEADER_SIZE)
    struct.pack_into("<II", hdr, 8, len(audio), frames)
    struct.pack_into("<IHBB", hdr, 16, 44100, frame_len, bitpool, 2)
    hdr[24:56] = hashlib.sha256(audio).digest()
    struct.pack_into("<HH", hdr, 56, len(title_b), len(artist_b))
    hdr[64:64 + len(title_b)] = title_b
    hdr[256:256 + len(artist_b)] = artist_b
    # 60..64 is kept zero while computing the CRC.
    struct.pack_into("<I", hdr, 60, _crc32(bytes(hdr)))
    return bytes(hdr), audio


def build_media_blob(
    cover_path: str | None = None,
    lyrics_lines: list[str] | None = None,
    size: int = 176,
) -> bytes:
    """Build an AMV1 media blob (RGB565 cover + fixed 200-byte lyric lines)."""
    lines = [ln for ln in (lyrics_lines or []) if ln is not None]
    cover = b""
    if cover_path:
        from PIL import Image  # optional dependency, only needed for cover art

        im = Image.open(cover_path).convert("RGB")
        im = im.resize((size, size), Image.LANCZOS)
        buf = bytearray()
        for r, g, b in im.getdata():
            rgb565 = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
            buf += struct.pack("<H", rgb565)
        cover = bytes(buf)
        if len(cover) != size * size * 2:
            raise RuntimeError("unexpected RGB565 cover length")
    if len(lines) > 65535:
        raise ValueError("too many lyric lines")
    flags = (3 if cover else 0) | (4 if lines else 0)
    hdr = bytearray(32)
    hdr[0:4] = b"AMV1"
    struct.pack_into("<HH", hdr, 4, 1, flags)
    struct.pack_into("<I", hdr, 8, len(cover))
    struct.pack_into("<HHHH", hdr, 12, size if cover else 0, size if cover else 0,
                     len(lines), 200)
    hdr[20:29] = _palette_bytes()
    body = bytearray()
    body += hdr
    body += cover
    for ln in lines:
        raw = ln.encode("utf-8")[:199]
        body += raw + b"\x00" * (200 - len(raw))
    return bytes(body)


def append_media_blob(amz: bytes, media_blob: bytes) -> bytes:
    """Append an 80-byte AMF1 header + AMV1 blob after the 512-byte header audio."""
    if len(amz) < HEADER_SIZE:
        raise ValueError("AMZ too short")
    hdr = bytearray(80)
    hdr[0:4] = b"AMF1"
    struct.pack_into("<HHII", hdr, 4, 1, 80, len(media_blob), 0)
    hdr[16:48] = hashlib.sha256(amz[:HEADER_SIZE]).digest()
    hdr[48:80] = hashlib.sha256(media_blob).digest()
    return amz + bytes(hdr) + media_blob


# --------------------------------------------------------------------------- #
# AMZ parse
# --------------------------------------------------------------------------- #
def parse_amz(data: bytes) -> dict:
    if len(data) < HEADER_SIZE:
        raise ValueError("file shorter than AMZ header")
    hdr = data[:HEADER_SIZE]
    if hdr[0:4] != b"AMZ1":
        raise ValueError(f"bad magic {hdr[0:4]!r}")
    ver, hsize = struct.unpack_from("<HH", hdr, 4)
    if ver != 1 or hsize != 512:
        raise ValueError(f"unsupported AMZ version/header size: {ver}/{hsize}")
    audio_len, frames = struct.unpack_from("<II", hdr, 8)
    rate, frame_len, bitpool, channels = struct.unpack_from("<IHBB", hdr, 16)
    sha = hdr[24:56]
    tlen, alen = struct.unpack_from("<HH", hdr, 56)
    crc_stored = struct.unpack_from("<I", hdr, 60)[0]
    title = hdr[64:64 + tlen].decode("utf-8", "replace")
    artist = hdr[256:256 + alen].decode("utf-8", "replace")

    zeroed = bytearray(hdr)
    zeroed[60:64] = b"\x00\x00\x00\x00"
    crc_calc = _crc32(bytes(zeroed))

    audio_start = HEADER_SIZE
    audio_end = audio_start + audio_len
    if len(data) < audio_end:
        raise ValueError("file truncated before end of audio payload")
    audio = data[audio_start:audio_end]
    sha_ok = hashlib.sha256(audio).digest() == sha

    codec = "sbc"
    opus = None
    if hdr[0x1F0] == 1:
        codec = "opus"
        max_pkt, pkt_count, preskip, samples = struct.unpack_from("<HIHH", hdr, 0x1F2)
        opus = {"max_packet_bytes": max_pkt, "packet_count": pkt_count,
                "preskip": preskip, "samples_per_packet": samples}

    # optional AZS1 trailer
    off = audio_end
    signed = False
    if off + 64 <= len(data) and data[off:off + 4] == b"AZS1":
        signed = True
        chunks = struct.unpack_from("<I", data, off + 12)[0]
        trailer_end = off + 64 + chunks * 16 + 256
        if trailer_end > len(data):
            raise ValueError("AZS1 trailer truncated")
        off = trailer_end
    # optional AMF1 media block
    media = None
    if off + 80 <= len(data) and data[off:off + 4] == b"AMF1":
        mlen = struct.unpack_from("<I", data, off + 8)[0]
        blob = data[off + 80:off + 80 + mlen]
        media = {"magic": "AMF1", "blob_len": mlen, "blob_magic": blob[:4].decode("latin1")}
        off = off + 80 + mlen
    trailing = len(data) - off

    return {
        "file_bytes": len(data),
        "version": ver,
        "header_size": hsize,
        "codec": codec,
        "audio_bytes": audio_len,
        "frame_count": frames,
        "frame_bytes": frame_len,
        "sample_rate": rate,
        "bitpool": bitpool,
        "channels": channels,
        "duration_s": round(frames * (8 * 8) / rate, 3) if codec == "sbc" else None,
        "title": title,
        "artist": artist,
        "sha256_ok": sha_ok,
        "crc32_ok": crc_stored == crc_calc,
        "crc32": f"{crc_stored:08x}",
        "signed": signed,
        "media": media,
        "trailing_bytes": trailing,
        "opus": opus,
    }


def decode_amz_to_wav(data: bytes, out_wav: str) -> None:
    info = parse_amz(data)
    if info["codec"] != "sbc":
        raise NotImplementedError("only SBC extraction is implemented")
    audio = data[HEADER_SIZE:HEADER_SIZE + info["audio_bytes"]]
    _need("ffmpeg")
    ffmpeg = shutil.which("ffmpeg")
    # ffmpeg can demux raw SBC frames with `-f sbc` (sample rate/channels are
    # carried in each SBC frame header; the hint options help older builds).
    with tempfile.TemporaryDirectory(prefix="amz-dec-") as td:
        sbc_in = os.path.join(td, "in.sbc")
        Path(sbc_in).write_bytes(audio)
        _run([
            ffmpeg, "-v", "error", "-y", "-f", "sbc", "-i", sbc_in, out_wav,
        ])


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AMZ1 container tool (reverse-engineered from AzkiDeck)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("encode", help="encode an audio file to AMZ1")
    e.add_argument("input", help="input audio (mp3/flac/wav/ogg/m4a...)")
    e.add_argument("output", help="output .amz")
    e.add_argument("--bitpool", type=int, default=38, choices=BITPOOLS)
    e.add_argument("--title", default=None)
    e.add_argument("--artist", default="")
    e.add_argument("--cover", default=None, help="optional cover image (needs Pillow)")
    e.add_argument("--lyrics", default=None, help="optional lyric text file")
    e.add_argument("--json", action="store_true")

    p = sub.add_parser("parse", help="parse and verify an AMZ1 file")
    p.add_argument("input")

    d = sub.add_parser("decode", help="decode SBC AMZ1 back to WAV")
    d.add_argument("input")
    d.add_argument("output")

    args = ap.parse_args(argv)
    if args.cmd == "encode":
        title = args.title
        if title is None:
            title = Path(args.input).stem
        sbc = encode_sbc_frames(args.input, args.bitpool)
        hdr, audio = build_amz(sbc, bitpool=args.bitpool, title=title, artist=args.artist)
        amz = hdr + audio
        if args.cover or args.lyrics:
            lines = []
            if args.lyrics:
                lines = Path(args.lyrics).read_text(encoding="utf-8").splitlines()
            blob = build_media_blob(args.cover, lines)
            amz = append_media_blob(amz, blob)
        Path(args.output).write_bytes(amz)
        info = parse_amz(amz)
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print(f"wrote {args.output}: {len(amz)} bytes, bitpool={args.bitpool}, "
                  f"frames={info['frame_count']}, duration={info['duration_s']}s")
        return 0
    if args.cmd == "parse":
        info = parse_amz(Path(args.input).read_bytes())
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0 if info["sha256_ok"] and info["crc32_ok"] else 2
    if args.cmd == "decode":
        decode_amz_to_wav(Path(args.input).read_bytes(), args.output)
        print(f"wrote {args.output}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
