/**
 * 音乐导入接收器（状态机）
 *
 * 手机端是唯一的写入者，手环端只被动接收。协议见 docs/PROTOCOL.md。
 *
 * 单首导入流程：
 *   track_meta → (audio_chunk × N) → (lrc_chunk × M) → track_done
 *
 * 每条消息都走 stop-and-wait 确认（band 回 chunk_ack），
 * 因为带宽是瓶颈，流水线化的收益远低于实现复杂度。
 */
import Config from './config.js'
import * as F from './fileApi.js'
import { fetchDeviceInfo, getReservedStorage } from './storageInfo.js'
import { musicUri, lrcUri, loadPlaylist, savePlaylist, removeTrackFiles } from './tracks.js'
import { send, on } from './transport.js'

var state = {
  // 当前导入目标
  id: null,
  kind: null,
  audioBytes: 0,
  audioGot: 0,
  lrcBytes: 0,
  lrcGot: 0,
  audioUri: null,
  lrcUri: null,
  busy: false,
  // 写队列：保证分片按序落盘
  queue: Promise.resolve()
}

function log(level, msg) {
  send({ type: 'log', level: level, msg: msg }).catch(function () {})
}

/**
 * 把写操作串起来执行，避免并发 append 导致错序
 */
function enqueue(promiseFactory) {
  var run = state.queue.then(promiseFactory, promiseFactory)
  // 不让异常打断队列
  state.queue = run.then(function (v) { return v }, function (e) { return e })
  return run
}

/**
 * 接收一个数据分片
 */
function onChunk(msg) {
  if (!state.id || msg.id !== state.id) {
    send({ type: 'chunk_ack', id: msg.id, seq: msg.seq, kind: msg.kind, ok: false, reason: 'unknown_track' })
      .catch(function () {})
    return
  }
  var kind = msg.kind === 'lrc' ? 'lrc' : 'audio'
  var uri = kind === 'lrc' ? state.lrcUri : state.audioUri
  if (!uri) return

  var job = enqueue(function () {
    // 注意：base64ToArrayBuffer 是同步函数，不是 Promise
    var bytes = F.base64ToArrayBuffer(msg.data)
    return F.writeArrayBuffer(uri, bytes, msg.seq > 0).then(function () {
      if (kind === 'lrc') state.lrcGot += bytes.length
      else state.audioGot += bytes.length
      return { bytes: bytes.length }
    })
  })

  job.then(function () {
    send({ type: 'chunk_ack', id: msg.id, seq: msg.seq, kind: kind, ok: true,
      received: kind === 'lrc' ? state.lrcGot : state.audioGot })
      .catch(function () {})
  }, function (e) {
    log('error', 'chunk write fail: ' + (e && e.code !== undefined ? e.code : e))
    send({ type: 'chunk_ack', id: msg.id, seq: msg.seq, kind: kind, ok: false,
      received: kind === 'lrc' ? state.lrcGot : state.audioGot })
      .catch(function () {})
  })
}

/**
 * 落盘当前导入状态
 */
function upsertTrack(meta, audioOk, lrcOk) {
  return loadPlaylist().then(function (tracks) {
    var found = -1
    for (var i = 0; i < tracks.length; i++) {
      if (tracks[i].id === meta.id) { found = i; break }
    }
    // 只存裸文件名，目录由 musicUri()/lrcUri() 统一拼接，
    // 否则写的是 music/001.mp3、删的是 music/music/001.mp3
    var entry = {
      id: meta.id,
      title: meta.title,
      artist: meta.artist || '',
      album: meta.album || '',
      file: meta.id + '.mp3',
      lrc: meta.lrcName ? meta.id + '.lrc' : '',
      duration: meta.duration || 0,
      size: audioOk ? state.audioGot : 0
    }
    if (found >= 0) tracks[found] = entry
    else tracks.push(entry)
    return savePlaylist(tracks).then(function () {
      return { tracks: tracks, entry: entry }
    })
  })
}

/**
 * 导入开始前的空间预检
 */
/**
 * 导入前空间/体积预检。
 * 无论走哪个分支都必须返回 Promise —— 调用方直接 .then()，
 * 返回裸对象会导致 "precheck(...).then is not a function" 并静默丢消息。
 */
function precheck(meta) {
  if (meta.size > Config.MAX_TRACK_SIZE) {
    return Promise.resolve({ ok: false, reason: 'track_too_large', limit: Config.MAX_TRACK_SIZE })
  }
  if (meta.lrcSize > Config.MAX_LYRIC_SIZE) {
    return Promise.resolve({ ok: false, reason: 'lrc_too_large', limit: Config.MAX_LYRIC_SIZE })
  }
  return fetchDeviceInfo().then(function (info) {
    var s = info.storage
    var need = (meta.size || 0) + (meta.lrcSize || 0) + 512 * 1024
    if (s.actualAvailable < need) {
      return {
        ok: false, reason: 'not_enough_space',
        need: need, usable: s.actualAvailable,
        total: s.totalStorage, reserved: s.reservedStorage
      }
    }
    state.spaceInfo = s
    state.product = info.product
    return { ok: true, storage: s, product: info.product }
  })
}

/**
 * 记录当前导入状态
 */
function initState(meta) {
  state.meta = meta
  state.id = meta.id
  state.audioBytes = meta.size || 0
  state.audioGot = 0
  state.lrcBytes = meta.lrcSize || 0
  state.lrcGot = 0
  state.audioUri = musicUri(meta.id + '.mp3')
  state.lrcUri = meta.lrcName ? lrcUri(meta.id + '.lrc') : null
  state.busy = true
}

/**
 * 校验落盘结果
 */
function verify(meta) {
  var checks = [F.get(state.audioUri).then(function (d) {
    return { got: d.length, expect: state.audioBytes, ok: d.length === state.audioBytes }
  })]
  if (state.lrcUri) {
    checks.push(F.get(state.lrcUri).then(function (d) {
      return { got: d.length, expect: state.lrcBytes, ok: d.length === state.lrcBytes }
    }).catch(function () { return { got: 0, expect: state.lrcBytes, ok: false } }))
  }
  return Promise.all(checks)
}

// ==================== 消息处理器 ====================

on('hello', function (msg) {
  // 版本协商：手机端 version 高于本端支持的最高版本时拒绝握手，
  // 让手机端能看到明确的错误而不是通道静默挂死。
  var v = msg && typeof msg.version === 'number' ? msg.version : 1
  if (v > Config.PROTOCOL_VERSION) {
    send({ type: 'hello_ack', protocol: Config.PROTOCOL_VERSION,
      appVersion: Config.APP_VERSION, product: '',
      error: 'unsupported_version:app_v' + msg.appVersion })
      .catch(function () {})
    return
  }
  fetchDeviceInfo().then(function (info) {
    send({
      type: 'hello_ack',
      protocol: 1,
      appVersion: Config.APP_VERSION,
      product: info.product || '',
      storage: info.storage
    })
  }).catch(function (e) {
    send({ type: 'hello_ack', protocol: 1, appVersion: Config.APP_VERSION,
      product: '', error: String(e && e.code || e) })
  })
})

on('storage_query', function () {
  fetchDeviceInfo().then(function (info) {
    send({ type: 'storage_info', storage: info.storage, product: info.product || '' })
  }).catch(function (e) {
    send({ type: 'storage_info', error: String(e && e.code || e) })
  })
})

on('track_meta', function (msg) {
  var meta = msg.track || msg
  precheck(meta).then(function (r) {
    if (!r.ok) {
      send({ type: 'track_meta_ack', id: meta.id, ok: false,
        reason: r.reason, need: r.need, usable: r.usable, limit: r.limit })
        .catch(function () {})
      return
    }
    F.ensureDir(Config.MUSIC_DIR).then(function () {
      return F.ensureDir(Config.LRC_DIR)
    }).then(function () {
      initState(meta)
      send({ type: 'track_meta_ack', id: meta.id, ok: true,
        chunkBytes: Config.CHUNK_BYTES, storage: r.storage })
        .catch(function () {})
    }, function (e) {
      send({ type: 'track_meta_ack', id: meta.id, ok: false,
        reason: 'mkdir_fail', code: e && e.code })
        .catch(function () {})
    })
  }).catch(function (e) {
    send({ type: 'track_meta_ack', id: meta.id, ok: false, reason: 'precheck_fail' })
      .catch(function () {})
  })
})

on('audio_chunk', onChunk)
on('lrc_chunk', onChunk)

on('track_done', function (msg) {
  var id = msg.id
  if (!state.id || state.id !== id) {
    send({ type: 'track_done_ack', id: id, ok: false, reason: 'unknown_track' })
      .catch(function () {})
    return
  }
  verify(msg).then(function (results) {
    var audioOk = results[0].ok
    var lrcOk = state.lrcUri ? results[1].ok : true
    var reason = audioOk ? (lrcOk ? 'ok' : 'lrc_mismatch') : 'audio_mismatch'
    if (audioOk) {
      upsertTrack(state.meta, audioOk, lrcOk).then(function () {
        send({ type: 'track_done_ack', id: id, ok: true, size: state.audioGot,
          lrcSize: state.lrcGot, reason: 'ok' })
          .catch(function () {})
      })
    } else {
      F.deleteFile(state.audioUri).catch(function () {})
      if (state.lrcUri) F.deleteFile(state.lrcUri).catch(function () {})
      send({ type: 'track_done_ack', id: id, ok: false,
        size: state.audioGot, expect: state.audioBytes, reason: reason })
        .catch(function () {})
    }
    state.id = null
    state.audioUri = null
    state.lrcUri = null
    state.busy = false
  }, function (e) {
    send({ type: 'track_done_ack', id: id, ok: false, reason: 'verify_fail', code: e && e.code })
      .catch(function () {})
    state.id = null
    state.busy = false
  })
})

on('playlist_push', function (msg) {
  savePlaylist(msg.tracks || []).then(function () {
    send({ type: 'playlist_push_ack', ok: true, count: (msg.tracks || []).length })
  }, function (e) {
    send({ type: 'playlist_push_ack', ok: false, code: e && e.code })
  })
})

on('delete_track', function (msg) {
  loadPlaylist().then(function (tracks) {
    var victim = null
    var next = []
    for (var i = 0; i < tracks.length; i++) {
      if (tracks[i].id === msg.id) victim = tracks[i]
      else next.push(tracks[i])
    }
    var p = victim ? removeTrackFiles(victim) : Promise.resolve()
    return p.then(function () { return savePlaylist(next) }).then(function () {
      send({ type: 'delete_track_ack', id: msg.id, ok: true, count: next.length })
    }, function (e) {
      send({ type: 'delete_track_ack', id: msg.id, ok: false, code: e && e.code })
    })
  })
})

on('delete_all', function () {
  loadPlaylist().then(function (tracks) {
    var jobs = []
    for (var i = 0; i < tracks.length; i++) jobs.push(removeTrackFiles(tracks[i]))
    return Promise.all(jobs)
  }).then(function () {
    return F.deleteFile(Config.PLAYLIST_URI).catch(function () { return null })
  }).then(function () {
    send({ type: 'delete_all_ack', ok: true, count: 0 })
  }, function (e) {
    send({ type: 'delete_all_ack', ok: false, code: e && e.code })
  })
})

on('ping', function (msg) {
  send({ type: 'pong', ts: msg.ts, serverTs: new Date().getTime() })
    .catch(function () {})
})
