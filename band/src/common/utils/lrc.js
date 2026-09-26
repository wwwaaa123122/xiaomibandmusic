/**
 * LRC 歌词解析
 *
 * 支持的语法：
 *   [mm:ss.xx] 文本
 *   [mm:ss]   文本
 *   [00:12.00][02:33.50] 同一行多时间点（和声/重复段）
 *   [ti:] [ar:] [al:] [by:] [length:] [offset:] 等元数据标签
 *   -- 开头的注释行
 *
 * 注意：所有正则必须带 g 标志。在 while+exec 循环里使用非 g 正则
 *      会导致 lastIndex 不推进从而死循环（Vela 运行时无超时保护，会卡死页面）。
 */

// 匹配一个时间标签，如 [01:23.45] 或 [1:23]
var TIME_TAG = /\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g

// 元数据标签（这些行不参与播放时间轴）
var META_RE = /^\[([a-zA-Z]+)\s*:\s*([^\]]*)\]\s*$/
var META_KEYS = { ti: 1, ar: 1, al: 1, by: 1, length: 1, offset: 1, la: 1, re: 1, ve: 1, hash: 1 }

/**
 * 行内是否包含时间标签
 */
function hasTimeTag(line) {
  TIME_TAG.lastIndex = 0
  return TIME_TAG.test(line)
}

/**
 * 解析一行：抽出所有时间标签，剩余文本作为歌词内容
 */
function parseLine(line, offsetMs, out) {
  var text = ''
  var last = 0
  var m
  TIME_TAG.lastIndex = 0
  while ((m = TIME_TAG.exec(line)) !== null) {
    text += line.slice(last, m.index)
    last = m.index + m[0].length

    var ms = 0
    if (m[3] !== undefined) {
      // 兼容 .5 / .50 / .500 三种写法
      ms = parseInt(m[3], 10) * Math.pow(10, 3 - m[3].length)
    }
    var sec = parseInt(m[1], 10) * 60 + parseInt(m[2], 10)
    out.push({ t: (sec * 1000 + ms + offsetMs) / 1000, text: '' })
  }
  text += line.slice(last)

  // 去掉行内所有时间标签后剩下的文本，按出现顺序回填
  var body = text.replace(/^\s+|\s+$/g, '')
  if (body === '') return   // 纯时间标签空行（如副歌分隔），跳过

  // 找到本次 parseLine 新写入的条目，把文本填回去
  var start = out.length - countMatches(line)
  for (var i = start; i < out.length; i++) {
    out[i].text = body
  }
}

function countMatches(line) {
  var n = 0
  var m
  TIME_TAG.lastIndex = 0
  while ((m = TIME_TAG.exec(line)) !== null) n++
  return n
}

/**
 * 解析整段 LRC 文本
 * @param {String} raw
 * @returns {Array} [{t: 秒(Number), text: String}]，按时间升序
 */
export function parseLrc(raw) {
  var out = []
  if (!raw) return out

  var offsetMs = 0
  var lines = raw.split(/\r?\n/)

  for (var i = 0; i < lines.length; i++) {
    var line = lines[i]
    if (line === '') continue
    if (line.charAt(0) === '-' && line.charAt(1) === '-') continue

    if (!hasTimeTag(line)) {
      var meta = line.match(META_RE)
      if (meta && META_KEYS[meta[1].toLowerCase()]) {
        if (meta[1].toLowerCase() === 'offset') {
          offsetMs = parseInt(meta[2], 10) || 0
        }
        continue
      }
      // 无时间戳的纯文本行：忽略
      continue
    }
    parseLine(line, offsetMs, out)
  }

  // 按时间升序（稳定排序：同时间点保持文件内先后顺序）
  for (var j = 0; j < out.length; j++) out[j].order = j
  out.sort(function (a, b) {
    if (a.t !== b.t) return a.t - b.t
    return a.order - b.order
  })
  for (var k = 0; k < out.length; k++) delete out[k].order
  return out
}

/**
 * 二分查找当前时间所在的行号
 * @returns {Number} 行号；无匹配时返回 -1
 */
export function findLineIndex(lines, time) {
  if (!lines || lines.length === 0) return -1
  var lo = 0
  var hi = lines.length - 1
  var result = -1
  while (lo <= hi) {
    var mid = (lo + hi) >> 1
    if (lines[mid].t <= time + 0.001) {
      result = mid
      lo = mid + 1
    } else {
      hi = mid - 1
    }
  }
  return result
}

/**
 * 把秒数格式化为 mm:ss
 */
export function formatTime(sec) {
  if (!isFinite(sec) || sec < 0) sec = 0
  var m = Math.floor(sec / 60)
  var s = Math.floor(sec % 60)
  return (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s
}
