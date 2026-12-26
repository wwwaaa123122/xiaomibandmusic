/*
 * lcproto.js — 小米手环 lcproto（1B7E8251-... / 8AC32D3F-...）文件写入协议工具
 *
 * 协议来自 n67 3.1.190 固件逆向 + AzkiDeck 急救流程：
 *   1. "00AT^START"                     -> AT 通道握手（可选）
 *   2. "061<path>"                      -> 以只读方式打开文件（用于探测路径；返回 0x40+4字节大小）
 *   3. "33<token>,<path>,<size>"        -> 以写方式打开文件，等待 "330"（失败 "331"）
 *   4. 分块发送 data + CRC32(LE,4)      -> 每块最多 4480 字节数据 + 4 字节 CRC
 *                                          设备回 "310"（成功）/ "311"（CRC 错，可重发）
 *   5. 全部发完                         -> 设备回 "320"（完成）/ "321"（大小错）
 *   6. "00AT^REBOOT"                    -> 重启
 *
 * 注意：这是低层协议工具，不包含任何 BLE 连接代码；可在浏览器或 Node 中使用。
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.LCProto = factory();
  }
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var SERVICE_UUID = '1b7e8251-2877-41c3-b46e-cf057c562023';
  var CHAR_UUID = '8ac32d3f-5cb9-4d44-bec2-ee689169f626';
  var CHUNK_DATA_SIZE = 4480;
  var CHUNK_TOKEN = '4484';
  var CRC_TABLE = (function () {
    var table = new Uint32Array(256);
    for (var n = 0; n < 256; n++) {
      var c = n;
      for (var k = 0; k < 8; k++) {
        c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
      }
      table[n] = c >>> 0;
    }
    return table;
  }());

  function crc32(bytes) {
    var c = 0xFFFFFFFF;
    for (var i = 0; i < bytes.length; i++) {
      c = CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
    }
    return (c ^ 0xFFFFFFFF) >>> 0;
  }

  function asciiBytes(str) {
    var out = new Uint8Array(str.length);
    for (var i = 0; i < str.length; i++) out[i] = str.charCodeAt(i) & 0xFF;
    return out;
  }

  function bytesToAscii(bytes) {
    var s = '';
    for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
    return s;
  }

  function concatBytes(a, b) {
    var out = new Uint8Array(a.length + b.length);
    out.set(a, 0);
    out.set(b, a.length);
    return out;
  }

  function u32le(v) {
    return new Uint8Array([v & 0xFF, (v >>> 8) & 0xFF, (v >>> 16) & 0xFF, (v >>> 24) & 0xFF]);
  }

  function readU32le(bytes, off) {
    return (bytes[off] | (bytes[off + 1] << 8) | (bytes[off + 2] << 16) | (bytes[off + 3] << 24)) >>> 0;
  }

  /**
   * 校验镜像的自检头：
   *   +0x800 magic 0xDEADDEAD
   *   +0x804 CRC32（覆盖镜像时 0x000..0x003 视为 ff ff ff ff，0x800..0x80B 视为 0）
   *   +0x808 size（必须等于文件长度）
   * 返回 {ok, magic, storedCrc, calcCrc, size, isFlashMagic}
   */
  function validateImage(bytes) {
    if (bytes.length < 0x810) return { ok: false, reason: 'too small' };
    var magic = readU32le(bytes, 0x800);
    var storedCrc = readU32le(bytes, 0x804);
    var size = readU32le(bytes, 0x808);
    var crcInput = new Uint8Array(bytes.length);
    crcInput.set(bytes, 0);
    // 自检 CRC：前 4 字节固定按 0xFFFFFFFF 计算（固件引导程序不读取实际 magic）
    crcInput[0] = 0xFF; crcInput[1] = 0xFF; crcInput[2] = 0xFF; crcInput[3] = 0xFF;
    for (var i = 0x800; i < 0x80C; i++) crcInput[i] = 0;
    var calcCrc = crc32(crcInput);
    var magic0 = readU32le(bytes, 0);
    return {
      ok: magic === 0xDEADDEAD && size === bytes.length && storedCrc === calcCrc,
      magic: magic,
      storedCrc: storedCrc,
      calcCrc: calcCrc,
      size: size,
      isFlashMagic: magic0 === 0xBE57EC1C,
      isSourceMagic: magic0 === 0xFFFFFFFF
    };
  }

  /**
   * 构造一个 4480 字节数据 + 4 字节 CRC32 的协议块。
   */
  function makeChunk(data) {
    var crc = crc32(data);
    return concatBytes(data, u32le(crc));
  }

  /**
   * 从通知字节流中解析状态。
   * 设备可能发：
   *   - 0x40 + 4 字节大小（文件导出/探测响应）
   *   - ASCII "310" / "311" / "320" / "321" / "330" / "331" / "340"
   *   - AT 命令文本（START=OK 等）
   * 返回 {kind:'status', code:'310'} 或 {kind:'export', size} 或 {kind:'other', text}
   */
  function parseNotification(bytes) {
    if (!bytes || !bytes.length) return null;
    // 0x40 + 4-byte big-endian size (file export header)
    if (bytes[0] === 0x40 && bytes.length >= 5) {
      var size = ((bytes[1] << 24) | (bytes[2] << 16) | (bytes[3] << 8) | bytes[4]) >>> 0;
      return { kind: 'export', size: size };
    }
    // strip leading 0x40 chunks
    var i = 0;
    while (i + 5 <= bytes.length && bytes[i] === 0x40) i += 5;
    var s = bytesToAscii(bytes.subarray(i));
    // find 3 consecutive ASCII digits
    for (var j = 0; j + 3 <= s.length; j++) {
      if (s.charCodeAt(j) >= 48 && s.charCodeAt(j) <= 57 &&
          s.charCodeAt(j + 1) >= 48 && s.charCodeAt(j + 1) <= 57 &&
          s.charCodeAt(j + 2) >= 48 && s.charCodeAt(j + 2) <= 57) {
        return { kind: 'status', code: s.substr(j, 3), raw: s };
      }
    }
    return { kind: 'other', text: s };
  }

  return {
    SERVICE_UUID: SERVICE_UUID,
    CHAR_UUID: CHAR_UUID,
    CHUNK_DATA_SIZE: CHUNK_DATA_SIZE,
    CHUNK_TOKEN: CHUNK_TOKEN,
    crc32: crc32,
    asciiBytes: asciiBytes,
    bytesToAscii: bytesToAscii,
    concatBytes: concatBytes,
    u32le: u32le,
    readU32le: readU32le,
    validateImage: validateImage,
    makeChunk: makeChunk,
    parseNotification: parseNotification
  };
}));
