/**
 * @system.file 的 Promise 封装
 *
 * 官方 API 是回调风格，而音乐导入流程（分片接收 → 校验 → 写 playlist）
 * 是严格串行的状态机，用 Promise 串联可读性和容错都更好。
 */
import file from '@system.file'

/**
 * 把回调式 API 包成 Promise。
 *
 * 关键：必须把 params（uri / buffer / append / position ...）原样透传给底层 API，
 * 只额外附加 success/fail。早期版本只传了 success/fail，导致 uri 等参数全部丢失，
 * 写文件看似成功实则写到了 undefined 路径 —— 用 mock 跑端到端流程才暴露出来。
 */
function call(api, params) {
  return new Promise(function (resolve, reject) {
    var o = {}
    for (var k in params) {
      if (Object.prototype.hasOwnProperty.call(params, k)) o[k] = params[k]
    }
    o.success = function (d) { resolve(d) }
    o.fail = function (d, code) { reject({ data: d, code: code }) }
    api(o)
  })
}

export function writeText(uri, text) {
  return call(file.writeText, { uri: uri, text: text, encoding: 'utf-8' })
}

export function readText(uri) {
  return call(file.readText, { uri: uri, encoding: 'utf-8' }).then(function (d) { return d.text })
}

export function writeArrayBuffer(uri, buffer, append) {
  return call(file.writeArrayBuffer, { uri: uri, buffer: buffer, append: !!append })
}

export function readArrayBuffer(uri, position, length) {
  return call(file.readArrayBuffer, { uri: uri, position: position, length: length }).then(function (d) { return d.buffer })
}

export function get(uri) {
  return call(file.get, { uri: uri })
}

export function access(uri) {
  return call(file.access, { uri: uri })
}

export function mkdir(uri, recursive) {
  return call(file.mkdir, { uri: uri, recursive: !!recursive })
}

export function list(uri) {
  return call(file.list, { uri: uri }).then(function (d) { return d.fileList })
}

export function deleteFile(uri) {
  return call(file.delete, { uri: uri })
}

export function copy(srcUri, dstUri) {
  return call(file.copy, { srcUri: srcUri, dstUri: dstUri })
}

/**
 * 确保目录存在（已存在也视为成功）
 */
export function ensureDir(uri) {
  return access(uri).then(function () {
    return true
  }, function () {
    return mkdir(uri, true)
  })
}

/**
 * base64 → Uint8Array
 */
export function base64ToArrayBuffer(b64) {
  var s = atob(b64)
  var n = s.length
  var arr = new Uint8Array(n)
  for (var i = 0; i < n; i++) arr[i] = s.charCodeAt(i)
  return arr
}
