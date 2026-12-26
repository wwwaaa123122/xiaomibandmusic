#!/usr/bin/env node
/*
 * test_flasher.js — lcproto / flasher.js 的无蓝牙自测
 *
 * 用法：node tools/test_flasher.js
 * 覆盖：
 *   - CRC32 / 镜像自检 / 分块 CRC / 通知解析
 *   - 模拟 BLE 分片写入、4484 字节协议块、310/311(CRC重发)/320 状态、重启命令
 *   - 镜像损坏 / 路径探测失败的拒绝路径
 */
'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const L = require('./lcproto.js');
const F = require('./flasher.js');

const ROOT = path.resolve(__dirname, '..');
const IMAGES = {
  stock: path.join(ROOT, 'firmware/vela_ap_3.1.190_stock.bin'),
  stock_flash: path.join(ROOT, 'firmware/vela_ap_3.1.190_stock_flash.bin'),
  src: path.join(ROOT, 'firmware/vela_ap_3.1.190_btfix_src.bin'),
  flash: path.join(ROOT, 'firmware/vela_ap_3.1.190_btfix_flash.bin')
};
const EXPECTED = {
  stock: '3e264bc267431ec71843cc7c2e4acd928b9280ea39ee1cd888636adcebabf82f',
  stock_flash: '9029e47f06648a549107ad057c86e83e6a6dc3b4c5df4b403fad6aa00a1341bd',
  src: 'd0477c0e6f37081e460b127544e504667602b910a5c01ddc9c501be15def4a53',
  flash: 'ac498e1b01d8c5e3d05a29041a11b0ebd9ca99d3539d88f697d23513542e8944'
};

function testPureFunctions() {
  assert.strictEqual(L.crc32(L.asciiBytes('123456789')), 0xCBF43926, 'crc32 check vector');

  const img = new Uint8Array(fs.readFileSync(IMAGES.flash));
  const v = L.validateImage(img);
  assert.strictEqual(v.ok, true);
  assert.strictEqual(v.isFlashMagic, true);
  assert.strictEqual(v.size, 0x76A438);
  assert.strictEqual(v.storedCrc, 0x223405F3);

  const chunk = L.makeChunk(L.asciiBytes('hello'));
  assert.strictEqual(chunk.length, 9);
  assert.strictEqual(L.readU32le(chunk, 5), L.crc32(L.asciiBytes('hello')));

  const exp = L.parseNotification(new Uint8Array([0x40, 0x00, 0x77, 0x00, 0x00]));
  assert.deepStrictEqual(exp, { kind: 'export', size: 0x770000 });
  assert.strictEqual(L.parseNotification(L.asciiBytes('310')).code, '310');
  assert.strictEqual(L.parseNotification(L.asciiBytes('331')).code, '331');
  assert.strictEqual(L.parseNotification(L.asciiBytes('START=OK\r\n')).kind, 'other');
  console.log('ok  pure functions');
}

function testImages() {
  for (const [name, file] of Object.entries(IMAGES)) {
    const bytes = fs.readFileSync(file);
    const sha = crypto.createHash('sha256').update(bytes).digest('hex');
    assert.strictEqual(sha, EXPECTED[name], name + ' sha256');
    const v = L.validateImage(new Uint8Array(bytes));
    assert.strictEqual(v.ok, true, name + ' validate');
    if (name === 'stock' || name === 'stock_flash') {
      assert.strictEqual(v.storedCrc, 0xE650964A);
      assert.strictEqual(v.isFlashMagic, name === 'stock_flash');
    } else {
      assert.strictEqual(v.storedCrc, 0x223405F3);
      assert.strictEqual(v.isSourceMagic, name === 'src');
      assert.strictEqual(v.isFlashMagic, name === 'flash');
    }
  }
  console.log('ok  firmware images');
}

class MockTransport {
  constructor(opts) {
    opts = opts || {};
    this.events = [];
    this.waiters = [];
    this.cmdBuf = Buffer.alloc(0);
    this.state = 'idle';
    this.fileSize = 0;
    this.written = 0;
    this.dataBuf = Buffer.alloc(0);
    this.chunkIndex = 0;
    this.corruptOnceAt = opts.corruptOnceAt === undefined ? -1 : opts.corruptOnceAt;
    this.corrupted = false;
    this.probeFail = !!opts.probeFail;
    this.commands = [];
    this.writes = 0;
    this.maxWriteBytes = 0;
    this.rebooted = false;
    this.received = null;
  }

  push(ev) {
    if (this.waiters.length) this.waiters.shift()(ev);
    else this.events.push(ev);
  }

  nextEvent(timeoutMs) {
    if (this.events.length) return Promise.resolve(this.events.shift());
    return new Promise((resolve) => {
      let done = false;
      const timer = setTimeout(() => {
        if (done) return;
        done = true;
        const i = this.waiters.indexOf(fn);
        if (i >= 0) this.waiters.splice(i, 1);
        resolve(null);
      }, timeoutMs);
      const fn = (ev) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        resolve(ev);
      };
      this.waiters.push(fn);
    });
  }

  // 模拟 BLE 20..300 字节分片：一次 transport.write 会拆成多次小片喂给设备
  async write(bytes) {
    const buf = Buffer.from(bytes);
    this.writes++;
    this.maxWriteBytes = Math.max(this.maxWriteBytes, buf.length);
    let off = 0;
    while (off < buf.length) {
      const n = 20 + ((off * 37 + this.writes * 13) % 280);
      const piece = buf.subarray(off, Math.min(buf.length, off + n));
      off += piece.length;
      this.feed(piece);
    }
  }

  feed(piece) {
    if (this.state === 'receiving') {
      this.dataBuf = Buffer.concat([this.dataBuf, piece]);
      this.consumeChunks();
      return;
    }
    this.cmdBuf = Buffer.concat([this.cmdBuf, piece]);
    const s = this.cmdBuf.toString('latin1');
    if (s.startsWith('00AT^START')) {
      this.cmdBuf = Buffer.alloc(0);
      this.commands.push('START');
      this.push({ kind: 'other', text: 'START=OK\r\n' });
    } else if (s.startsWith('00AT^REBOOT')) {
      this.cmdBuf = Buffer.alloc(0);
      this.commands.push('REBOOT');
      this.rebooted = true;
      this.push({ kind: 'other', text: 'REBOOT\r\n' });
    } else if (s.startsWith('061')) {
      if (s.includes('/dev/flash_ap')) {
        this.cmdBuf = Buffer.alloc(0);
        this.commands.push('PROBE');
        if (this.probeFail) this.push({ kind: 'status', code: '331' });
        else this.push({ kind: 'export', size: 0x770000 });
      }
    } else if (s.startsWith('33')) {
      const m = /^33(\d+),([^,]+),(\d+)$/.exec(s);
      if (!m) return;
      this.cmdBuf = Buffer.alloc(0);
      this.commands.push('OPEN');
      if (m[2] !== '/dev/flash_ap') {
        this.push({ kind: 'status', code: '331' });
        return;
      }
      this.state = 'receiving';
      this.fileSize = parseInt(m[3], 10);
      this.written = 0;
      this.chunkIndex = 0;
      this.dataBuf = Buffer.alloc(0);
      this.received = Buffer.alloc(this.fileSize);
      this.push({ kind: 'status', code: '330' });
    }
  }

  consumeChunks() {
    while (this.state === 'receiving') {
      const remaining = this.fileSize - this.written;
      const expect = Math.min(L.CHUNK_DATA_SIZE + 4, remaining + 4);
      if (this.dataBuf.length < expect) return;
      const packet = this.dataBuf.subarray(0, expect);
      this.dataBuf = this.dataBuf.subarray(expect);
      const data = packet.subarray(0, expect - 4);
      const crc = L.readU32le(packet, expect - 4);
      const badCrc = crc !== L.crc32(data);
      const inject = this.chunkIndex === this.corruptOnceAt && !this.corrupted;
      if (badCrc || inject) {
        if (inject) this.corrupted = true;
        this.push({ kind: 'status', code: '311' });
        continue;
      }
      data.copy(this.received, this.written);
      this.written += data.length;
      this.push({ kind: 'status', code: '310' });
      if (this.written >= this.fileSize) {
        this.state = 'idle';
        this.push({ kind: 'status', code: '320' });
        return;
      }
      this.chunkIndex++;
    }
  }
}

async function testFlash() {
  const image = new Uint8Array(fs.readFileSync(IMAGES.flash));
  const t = new MockTransport({ corruptOnceAt: 7 });
  let progressCalls = 0;
  let lastProgress = 0;
  const logs = [];
  const res = await F.flashImage(t, image, {
    log: (m) => logs.push(m),
    onProgress: (off, total) => {
      progressCalls++;
      lastProgress = off;
      assert.ok(off <= total);
    },
    timeoutMs: 5000
  });
  assert.strictEqual(res.ok, true);
  assert.strictEqual(res.bytesSent, image.length);
  assert.strictEqual(res.chunks, Math.ceil(image.length / 4480));
  assert.strictEqual(res.completed, true);
  assert.strictEqual(res.lastAck, '320');
  assert.strictEqual(t.written, image.length);
  assert.ok(t.received.equals(Buffer.from(image)), 'received image must match byte-for-byte');
  assert.strictEqual(t.rebooted, true, 'reboot command must be sent');
  assert.deepStrictEqual(t.commands, ['START', 'PROBE', 'OPEN', 'REBOOT']);
  assert.ok(progressCalls >= res.chunks, 'progress callback invoked');
  assert.strictEqual(lastProgress, image.length);
  assert.ok(logs.some((m) => m.includes('重发')), 'CRC retry must be logged');
  assert.ok(t.maxWriteBytes <= 4484, 'write packet size must not exceed 4484 bytes');
  console.log('ok  flash (mock BLE, 311 retry, ' + res.chunks + ' chunks, ' + image.length + ' bytes)');
}

async function testRejects() {
  // 1) 损坏镜像：不能进入发送流程
  const image = new Uint8Array(fs.readFileSync(IMAGES.flash));
  const bad = image.slice();
  bad[0x1000] ^= 0xFF;
  const t1 = new MockTransport();
  await assert.rejects(() => F.flashImage(t1, bad, { timeoutMs: 1000 }), /镜像自检失败/);
  assert.strictEqual(t1.writes, 0, 'must not write anything for invalid image');

  // 2) 探测失败：不能发送 33 打开文件命令
  const t2 = new MockTransport({ probeFail: true });
  await assert.rejects(() => F.flashImage(t2, image, { timeoutMs: 1000 }), /无法访问/);
  assert.ok(!t2.commands.includes('OPEN'), 'must not open file when probe fails');

  console.log('ok  rejection paths');
}

(async () => {
  testPureFunctions();
  testImages();
  await testFlash();
  await testRejects();
  console.log('ALL TESTS PASSED');
})().catch((e) => {
  console.error('TEST FAILED:', e && e.stack ? e.stack : e);
  process.exit(1);
});
