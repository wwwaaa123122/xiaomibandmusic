/*
 * flasher.js — 通过 lcproto 传输层把固件镜像写入手环 /dev/flash_ap 的高层流程
 *
 * 传输层由调用方提供（Web Bluetooth / bleak / 测试 mock）：
 *   transport.write(bytes)            async 写入一段字节（内部可自行分片）
 *   transport.nextEvent(timeoutMs)    async 返回下一个事件（{kind:'status',code:'310'} 等）或 null
 *   transport.log(msg)                可选日志回调
 *   transport.sleep(ms)               可选
 *
 * 该流程与 AzkiDeck 急救流程保持一致：
 *   AT^START -> 061 探测路径 -> 33 打开文件 -> 4484 字节块(4480 数据+4 CRC) -> 等待 310/320/340 -> 重启
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('./lcproto.js'));
  } else {
    root.LCFlasher = factory(root.LCProto);
  }
}(typeof self !== 'undefined' ? self : this, function (L) {
  'use strict';

  function sleep(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  async function defaultLog(msg) {
    if (typeof console !== 'undefined') console.log('[LCFlash] ' + msg);
  }

  /**
   * 发送一条 ASCII 命令（不等待）。
   */
  async function sendCommand(transport, cmd) {
    await transport.write(L.asciiBytes(cmd));
  }

  /**
   * 等待满足条件的事件。会把不匹配的事件丢弃。
   */
  async function waitEvent(transport, predicate, timeoutMs) {
    var deadline = Date.now() + timeoutMs;
    while (true) {
      var remaining = deadline - Date.now();
      if (remaining <= 0) return null;
      var ev = await transport.nextEvent(remaining);
      if (ev === null || ev === undefined) return null;
      if (predicate(ev)) return ev;
      // 丢弃不相关的事件（比如 AT 文本、其他状态）
    }
  }

  /**
   * 探测路径是否可读（"061<path>" 返回 0x40+size）。
   */
  async function probePath(transport, path, timeoutMs) {
    await sendCommand(transport, '061' + path);
    var ev = await waitEvent(transport, function (e) {
      return e.kind === 'export' || (e.kind === 'status' && (e.code === '331' || e.code === '340'));
    }, timeoutMs || 3000);
    if (!ev) return { ok: false, reason: 'timeout' };
    if (ev.kind === 'export') return { ok: true, size: ev.size };
    return { ok: false, reason: 'status ' + ev.code };
  }

  /**
   * 写入文件。
   * @param transport 传输层
   * @param imageBytes Uint8Array
   * @param options {path, onProgress, log, timeoutMs, chunkDataSize}
   */
  async function flashImage(transport, imageBytes, options) {
    options = options || {};
    var path = options.path || '/dev/flash_ap';
    var log = options.log || defaultLog;
    var onProgress = options.onProgress || function () {};
    var timeoutMs = options.timeoutMs || 15000;
    var chunkDataSize = options.chunkDataSize || L.CHUNK_DATA_SIZE;
    var size = imageBytes.length;

    // 0. 校验镜像
    var check = L.validateImage(imageBytes);
    if (!check.ok) {
      if (check.reason) throw new Error('镜像自检失败：' + check.reason + '（长度 ' + size + '）');
      throw new Error('镜像自检失败：magic=' + check.magic.toString(16) +
        ' size=' + check.size + '/' + size +
        ' crc=' + check.storedCrc.toString(16) + '/' + check.calcCrc.toString(16));
    }
    log('镜像校验通过：size=' + size + ' crc=0x' + check.storedCrc.toString(16) +
      ' magic0=' + (check.isFlashMagic ? '1cec57be' : (check.isSourceMagic ? 'ffffffff' : 'unknown')));

    // 1. AT 握手（设备可能不回，忽略超时）
    await sendCommand(transport, '00AT^START');
    var hs = await waitEvent(transport, function (e) { return e.kind === 'other' || e.kind === 'status'; }, 1200);
    if (hs && hs.kind === 'other') log('AT 握手响应：' + (hs.text || '').trim());
    await sleep(100);

    // 2. 探测 /dev/flash_ap
    log('探测 ' + path + ' ...');
    var probe = await probePath(transport, path, 3000);
    if (!probe.ok) {
      throw new Error('无法访问 ' + path + '（' + probe.reason +
        '）。手环可能不在急救/工厂模式，或该固件未开放 lcproto 服务。');
    }
    log('路径可用，读取到大小字段：' + probe.size + ' 字节');

    // 3. 打开文件写入
    var cmd = '33' + L.CHUNK_TOKEN + ',' + path + ',' + size;
    log('发送写入请求：' + cmd);
    await sendCommand(transport, cmd);
    var ready = await waitEvent(transport, function (e) {
      return e.kind === 'status' && (e.code === '330' || e.code === '331' || e.code === '310' || e.code === '340');
    }, 5000);
    if (!ready) throw new Error('设备未响应写入请求（等待 330 超时）');
    if (ready.code === '331' || ready.code === '340') {
      throw new Error('设备拒绝打开 ' + path + '（状态 ' + ready.code + '）');
    }
    log('设备已打开文件（状态 ' + ready.code + '），开始发送 ' + size + ' 字节...');

    // 4. 分块发送
    var offset = 0;
    var chunkIndex = 0;
    var lastAck = null;
    var completed = false;
    while (offset < size) {
      var end = Math.min(offset + chunkDataSize, size);
      var data = imageBytes.subarray(offset, end);
      var packet = L.makeChunk(data);
      var acked = false;
      for (var attempt = 1; attempt <= 3 && !acked; attempt++) {
        await transport.write(packet);
        var ev = await waitEvent(transport, function (e) {
          return e.kind === 'status' && (e.code === '310' || e.code === '311' || e.code === '320' ||
            e.code === '321' || e.code === '340');
        }, timeoutMs);
        if (!ev) throw new Error('等待块 ' + chunkIndex + ' 确认超时（offset=' + offset + '）');
        if (ev.code === '311') {
          log('块 ' + chunkIndex + ' CRC 错（311），重发 ' + attempt + '/3');
          continue;
        }
        if (ev.code === '321') throw new Error('设备报告大小错误（321），offset=' + offset);
        if (ev.code === '340') {
          if (end >= size) {
            // 某些急救固件用 340 表示全部完成
            completed = true;
            acked = true;
            lastAck = ev.code;
            break;
          }
          throw new Error('设备报告写入错误（340），offset=' + offset);
        }
        if (ev.code === '320') {
          completed = true;
          acked = true;
          lastAck = ev.code;
          break;
        }
        // 310
        acked = true;
        lastAck = ev.code;
      }
      if (!acked) throw new Error('块 ' + chunkIndex + ' 连续 3 次 CRC 失败');
      offset = end;
      chunkIndex++;
      onProgress(offset, size);
      if (completed) break;
      // 避免把 BLE 发送队列打爆
      await sleep(1);
    }

    // 5. 如果最后一块只收到 310，再等一小会儿 320/340
    if (!completed) {
      var done = await waitEvent(transport, function (e) {
        return e.kind === 'status' && (e.code === '320' || e.code === '340');
      }, 3000);
      if (done) {
        completed = true;
        lastAck = done.code;
      }
    }
    log('发送结束：offset=' + offset + '/' + size + ' chunks=' + chunkIndex +
      ' completed=' + completed + ' last=' + lastAck);

    // 6. 重启
    log('发送重启命令 00AT^REBOOT');
    try { await sendCommand(transport, '00AT^REBOOT'); } catch (e) { log('重启命令发送异常：' + e); }
    await sleep(500);
    return { ok: true, bytesSent: offset, chunks: chunkIndex, completed: completed, lastAck: lastAck };
  }

  return {
    flashImage: flashImage,
    probePath: probePath,
    sendCommand: sendCommand,
    waitEvent: waitEvent,
    sleep: sleep
  };
}));
