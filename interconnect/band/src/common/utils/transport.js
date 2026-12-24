/**
 * 设备通信传输层（@system.interconnect 封装）
 *
 * 两端契约：
 *   - 手机端通过 xms-wearable-lib 的 MessageApi.sendMessage(nodeId, byte[]) 发送
 *     UTF-8 编码的 JSON 字符串；
 *   - 手环端 conn.onmessage(res) 收到 res.data（String），JSON.parse 后路由。
 *
 * 两端必须包名一致 + 签名一致，否则通道无法建立。
 */
import interconnect from '@system.interconnect'
import Config from './config.js'

var conn = null
var handlers = {}

/**
 * 发送一条消息到手环对端（手机端）
 * 框架会把 data 序列化为 JSON 字节流。
 */
export function send(msg) {
  if (!conn) conn = interconnect.instance()
  return new Promise(function (resolve, reject) {
    conn.send({
      data: msg,
      success: function () { resolve(true) },
      fail: function (d, code) { reject({ data: d, code: code }) }
    })
  })
}

/**
 * 注册消息处理器
 * @param {String} type 消息类型
 * @param {Function} fn (payload) => void | Promise
 */
export function on(type, fn) {
  handlers[type] = fn
}

/**
 * 注册通道事件
 */
export function setConnHandlers({ onOpen, onClose, onError }) {
  if (!conn) conn = interconnect.instance()
  if (onOpen) conn.onopen = onOpen
  if (onClose) conn.onclose = onClose
  if (onError) conn.onerror = onError
}

/**
 * 解析入站消息。
 * 防御性处理：不同固件对 data 的序列化行为不一致，可能出现双重编码，
 * 这里尝试二次 parse。
 */
function parsePayload(raw) {
  if (raw === null || raw === undefined) return null
  if (typeof raw === 'object') return raw
  var s = String(raw).replace(/^\s+|\s+$/g, '')
  if (s === '') return null
  try {
    var v = JSON.parse(s)
    if (typeof v === 'string') {
      try { v = JSON.parse(v) } catch (e) { /* 保持字符串 */ }
    }
    return v
  } catch (e) {
    return { type: '_raw', data: s }
  }
}

/**
 * 派发一条消息
 */
export function dispatch(raw) {
  var msg = parsePayload(raw)
  if (!msg || typeof msg.type === 'undefined') return
  var fn = handlers[msg.type]
  if (!fn) return
  try {
    fn(msg)
  } catch (e) {
    console.log('[transport] handler error type=' + msg.type + ' err=' + e)
  }
}

/**
 * 初始化通道：绑定事件并启动消息派发
 */
export function init(onOpen, onClose, onError) {
  conn = interconnect.instance()
  conn.onmessage = function (res) {
    dispatch(res && res.data !== undefined ? res.data : res)
  }
  setConnHandlers({ onOpen: onOpen, onClose: onClose, onError: onError })
  return conn
}

/**
 * 查询连接状态：1=已连接 2=已断开
 */
export function getReadyState() {
  if (!conn) conn = interconnect.instance()
  return new Promise(function (resolve) {
    conn.getReadyState({
      success: function (d) { resolve(d.status) },
      fail: function () { resolve(-1) }
    })
  })
}

/**
 * 连接诊断
 */
export function diagnosis(timeout) {
  if (!conn) conn = interconnect.instance()
  return new Promise(function (resolve) {
    conn.diagnosis({
      timeout: timeout || 10000,
      success: function (d) { resolve(d.status) },
      fail: function (d, code) { resolve({ code: code, data: d }) }
    })
  })
}

export { Config }
