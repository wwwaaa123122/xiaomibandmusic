import fs from 'fs'
import { fileURLToPath } from 'url'
// 用 import.meta.url 做基准，从任何 cwd 运行都能找到源码里的内置资源
const RES = new URL('../../src/common/music/', import.meta.url)
import interconnect, { __bus as bus } from '#sys/interconnect'
import * as F from './band/common/utils/fileApi.js'
import { fetchDeviceInfo } from './band/common/utils/storageInfo.js'
import { loadPlaylist } from './band/common/utils/tracks.js'
import { parseLrc, findLineIndex, formatTime } from './band/common/utils/lrc.js'
import { init, send, getReadyState } from './band/common/utils/transport.js'
import './band/common/utils/importer.js'

const wait = ms => new Promise(r => setTimeout(r, ms))
let pass = 0, fail = 0
const ok = (cond, label) => { console.log((cond ? '  PASS  ' : '  FAIL  ') + label); cond ? pass++ : fail++ }
const flush = () => wait(15)

async function phoneSend(msg) {
  bus.outbox = []
  bus.onmessage({ data: JSON.stringify(msg) })
  await flush()
  return bus.outbox
}
const last = (box, type) => {
  for (let i = box.length - 1; i >= 0; i--) if (box[i].type === type) return box[i]
  return null
}

console.log('\n[0] 内置自检音资源与 LRC')
const demoLrc = await F.readText('/common/music/demo.lrc').catch(() => '')
ok(demoLrc.length > 0, 'demo.lrc 可从应用资源路径读取')
const real = parseLrc(fs.readFileSync(new URL('demo.lrc', RES), 'utf8'))
ok(real.length === 6, 'demo.lrc 解析出 6 行（实际 ' + real.length + '）')
ok(Math.abs(real[0].t - 0.8) < 1e-6, '[offset:200] 生效，首行 t=' + real[0].t.toFixed(3))
ok(findLineIndex(real, 4.0) === 2, '二分查找命中第 3 行（t=4.0s）')
ok(formatTime(75.4) === '01:15', '时间格式化 ' + formatTime(75.4))

console.log('\n[1] 通道初始化 + hello 握手')
init(function () {}, function () {}, function () {})
await flush()
ok(await getReadyState() === 1, '连接状态 = 1')
let out = await phoneSend({ type: 'hello', app: 'velamusic', version: 1, appVersion: '1.0.0' })
let ack = last(out, 'hello_ack')
ok(!!ack, '收到 hello_ack')
ok(ack && ack.product === 'Xiaomi Smart Band 9 Pro', 'hello_ack 带设备型号')
ok(ack && ack.protocol === 1, '协议版本 = 1')

console.log('\n[2] 存储计算（9 Pro：256MB 总 / 64MB 预留 / 已用 66MB）')
const dev = await fetchDeviceInfo()
ok(dev.storage.reservedStorage === 64 * 1024 * 1024, '预留 64MB')
ok(dev.storage.usedStorage === 66 * 1024 * 1024, '已用 66MB')
ok(dev.storage.actualAvailable === 126 * 1024 * 1024, '实际可用 = ' + Math.round(dev.storage.actualAvailable / 1048576) + 'MB')

console.log('\n[3] 单曲导入全流程')
const AUDIO = Buffer.alloc(25000)
for (let i = 0; i < AUDIO.length; i++) AUDIO[i] = (i * 7 + 13) & 0xff
const LRC = Buffer.from('[00:00.00]第一句\n[00:03.50]第二句\n[00:07.25]第三句\n', 'utf8')
const CHUNK = 8192
const b64 = b => Buffer.from(b).toString('base64')

out = await phoneSend({ type: 'track_meta', track: {
  id: '001', title: '测试歌曲', artist: '测试歌手', album: '专辑A',
  duration: 42, size: AUDIO.length, lrcSize: LRC.length, lrcName: '001' }})
let tm = last(out, 'track_meta_ack')
ok(!!tm && tm.ok === true, 'track_meta 预检通过')
ok(tm && tm.chunkBytes === CHUNK, '协商分片 = ' + (tm && tm.chunkBytes) + 'B')

let seq = 0
let allOk = true
for (let off = 0; off < AUDIO.length; off += CHUNK) {
  const slice = AUDIO.subarray(off, Math.min(off + CHUNK, AUDIO.length))
  out = await phoneSend({ type: 'audio_chunk', id: '001', seq: seq, kind: 'audio', data: b64(slice) })
  const a = last(out, 'chunk_ack')
  if (!a || a.ok !== true) { ok(false, 'audio 分片 #' + seq + ' 失败: ' + JSON.stringify(a)); allOk = false; break }
  seq++
}
ok(allOk && seq === 4, '4 个音频分片全部确认（seq 0..3）')

out = await phoneSend({ type: 'lrc_chunk', id: '001', seq: 0, kind: 'lrc', data: b64(LRC) })
ok(!!last(out, 'chunk_ack') && last(out, 'chunk_ack').ok && last(out, 'chunk_ack').kind === 'lrc',
   '歌词分片写入成功')

out = await phoneSend({ type: 'track_done', id: '001', track: {
  id: '001', title: '测试歌曲', artist: '测试歌手', album: '专辑A',
  duration: 42, size: AUDIO.length, lrcSize: LRC.length, lrcName: '001' }})
let td = last(out, 'track_done_ack')
ok(!!td && td.ok === true, 'track_done 校验通过')
ok(td && td.size === AUDIO.length, '音频字节数回显一致（' + (td && td.size) + '）')
ok(td && td.lrcSize === LRC.length, '歌词字节数回显一致（' + (td && td.lrcSize) + '）')

console.log('\n[4] 落盘结果')
const pl = await loadPlaylist()
ok(pl.length === 1, 'playlist.json 含 1 首')
ok(pl[0].title === '测试歌曲' && pl[0].artist === '测试歌手', '元数据正确')
ok(pl[0].file === '001.mp3' && pl[0].lrc === '001.lrc', '文件路径正确（裸文件名，目录由 musicUri/lrcUri 统一拼接）')
ok(pl[0].size === AUDIO.length, 'playlist 记录 size')
const got = await F.get('internal://files/velamusic/music/001.mp3')
ok(got.length === AUDIO.length, '磁盘音频大小一致')
const gotBytes = await F.readArrayBuffer('internal://files/velamusic/music/001.mp3')
ok(Buffer.from(gotBytes).equals(AUDIO), '音频字节逐字节一致（' + gotBytes.length + 'B）')
const gotLrc = await F.readText('internal://files/velamusic/lrc/001.lrc')
ok(gotLrc === LRC.toString('utf8'), '歌词内容一致')
ok(parseLrc(gotLrc).length === 3, '导入的 LRC 可解析')

console.log('\n[5] 幂等：重复导入同 id 应覆盖而非新增')
out = await phoneSend({ type: 'track_meta', track: {
  id: '001', title: '改名后的歌', artist: '新歌手', duration: 42,
  size: AUDIO.length, lrcSize: LRC.length, lrcName: '001' }})
ok(last(out, 'track_meta_ack').ok === true, '重复导入预检通过')
for (let off = 0; off < AUDIO.length; off += CHUNK) {
  out = await phoneSend({ type: 'audio_chunk', id: '001', seq: off / CHUNK, kind: 'audio',
    data: b64(AUDIO.subarray(off, Math.min(off + CHUNK, AUDIO.length))) })
}
out = await phoneSend({ type: 'track_done', id: '001', track: {
  id: '001', title: '改名后的歌', artist: '新歌手', duration: 42,
  size: AUDIO.length, lrcSize: LRC.length, lrcName: '001' }})
const pl2 = await loadPlaylist()
ok(pl2.length === 1, '仍是 1 首（覆盖写入）')
ok(pl2[0].title === '改名后的歌', '元数据已更新')

console.log('\n[6] 删除与心跳')
out = await phoneSend({ type: 'delete_track', id: '001' })
ok(last(out, 'delete_track_ack').ok === true && last(out, 'delete_track_ack').count === 0, '删除单首成功')
ok(await F.get('internal://files/velamusic/music/001.mp3').catch(() => null) === null, '音频文件已删除')
ok(await F.get('internal://files/velamusic/lrc/001.lrc').catch(() => null) === null, '歌词文件已删除')
out = await phoneSend({ type: 'ping', ts: 123 })
ok(!!last(out, 'pong'), 'ping/pong 心跳')

console.log('\n[7] 保护性拒绝')
out = await phoneSend({ type: 'track_meta', track: { id: 'big', title: '太大', size: 99 * 1024 * 1024, lrcSize: 0 } })
ok(last(out, 'track_meta_ack').ok === false && last(out, 'track_meta_ack').reason === 'track_too_large', '拒绝 >10MB 音频')
out = await phoneSend({ type: 'track_meta', track: { id: 'lr', title: '大词', size: 1000, lrcSize: 500 * 1024 } })
ok(last(out, 'track_meta_ack').reason === 'lrc_too_large', '拒绝 >256KB 歌词')
out = await phoneSend({ type: 'chunk_ack_probe', id: 'ghost', seq: 0, kind: 'audio', data: b64(Buffer.from('x')) })
out = await phoneSend({ type: 'audio_chunk', id: 'ghost', seq: 0, kind: 'audio', data: b64(Buffer.from('hello')) })
ok(last(out, 'chunk_ack').ok === false && last(out, 'chunk_ack').reason === 'unknown_track', '拒绝未知曲目分片')

console.log('\n=========================================')
console.log('  通过 ' + pass + ' 项，失败 ' + fail + ' 项')
console.log('=========================================')
process.exit(fail === 0 ? 0 : 1)
