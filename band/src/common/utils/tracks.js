/**
 * 曲库管理
 *
 * 曲库索引存放在 internal://files/velamusic/playlist.json，
 * 由手机端 App 在导入完成后写入。手环端只读，不自己生成。
 *
 * playlist.json 结构见 docs/PROTOCOL.md
 */
import Config from './config.js'
import * as F from './fileApi.js'
import { parseLrc } from './lrc.js'

/**
 * 读取曲库；不存在或为空时返回空数组
 */
export function loadPlaylist() {
  return F.readText(Config.PLAYLIST_URI).then(function (text) {
    if (!text) return []
    var obj = JSON.parse(text)
    return obj && obj.tracks ? obj.tracks : []
  }, function () {
    return []
  })
}

/**
 * 写入曲库
 */
export function savePlaylist(tracks) {
  return F.writeText(Config.PLAYLIST_URI, JSON.stringify({
    version: 1,
    appVersion: Config.APP_VERSION,
    updatedAt: new Date().getTime(),
    tracks: tracks
  }))
}

/**
 * 音频文件的绝对 URI
 */
export function musicUri(name) {
  // 应用内置资源以 '/' 开头，直接透传；导入曲是相对名，拼到导入目录
  if (!name) return ''
  return name.charAt(0) === '/' ? name : Config.MUSIC_DIR + name
}

/**
 * 歌词文件的绝对 URI
 */
export function lrcUri(name) {
  if (!name) return ''
  return name.charAt(0) === '/' ? name : Config.LRC_DIR + name
}

/**
 * 读取并解析某首歌的歌词
 * @returns {Promise<Array>} [{t, text}]
 */
export function loadLyrics(track) {
  if (!track || !track.lrc) return Promise.resolve([])
  return F.readText(lrcUri(track.lrc)).then(function (text) {
    var lines = parseLrc(text || '')
    // 行数上限保护：超长 LRC 直接截断，避免一次性渲染过多节点
    return lines.length > Config.MAX_LYRIC_LINES
      ? lines.slice(0, Config.MAX_LYRIC_LINES)
      : lines
  }, function () {
    return []
  })
}

/**
 * 读取歌词原始文本（供调试 / 编辑）
 */
export function loadLyricsRaw(name) {
  return F.readText(lrcUri(name)).then(function (t) { return t || '' }, function () { return '' })
}

/**
 * 构建用于播放的条目：补全播放 URI
 */
export function buildPlayItems(tracks) {
  var items = []
  for (var i = 0; i < tracks.length; i++) {
    var t = tracks[i]
    items.push({
      id: t.id,
      title: t.title,
      artist: t.artist || '',
      album: t.album || '',
      playUrl: musicUri(t.file),
      lrc: t.lrc || '',
      demo: !!(t.file && t.file.charAt(0) === '/'),
      duration: t.duration || 0,
      size: t.size || 0
    })
  }
  return items
}

/**
 * 空库兜底：首次安装没有任何导入曲目时，用一个内置示例曲让应用可自检
 */
export function demoPlayItems() {
  return [{
    id: 'demo',
    title: Config.DEMO_TRACK.title,
    artist: Config.DEMO_TRACK.artist,
    album: '',
    playUrl: Config.DEMO_TRACK.file,
    lrc: Config.DEMO_TRACK.lrc,
    duration: 0,
    demo: true,
    size: 0
  }]
}

/**
 * 删除一首歌的音频与歌词文件
 */
export function removeTrackFiles(track) {
  var jobs = []
  // 只清理导入目录下的文件，应用内置资源不可删
  if (track.file && track.file.charAt(0) !== '/') {
    jobs.push(F.deleteFile(musicUri(track.file)).catch(function () { return null }))
  }
  if (track.lrc) {
    jobs.push(F.deleteFile(lrcUri(track.lrc)).catch(function () { return null }))
  }
  return Promise.all(jobs)
}
