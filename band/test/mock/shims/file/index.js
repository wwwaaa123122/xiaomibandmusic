
import fs from 'fs'
var store = new Map()
// 预置应用内置资源（真实设备由 hap 包提供，这里是模拟）。
// 用 import.meta.url 做基准，保证从任何 cwd 运行都正确。
var RESOURCE_DIR = new URL('../../../../src/common/music/', import.meta.url)
store.set('/common/music/demo.lrc', fs.readFileSync(new URL('demo.lrc', RESOURCE_DIR), 'utf8'))
store.set('/common/music/demo.wav', fs.readFileSync(new URL('demo.wav', RESOURCE_DIR)))
var api = {
  writeText: function(p){ store.set(p.uri, Buffer.from(p.text, 'utf8')); p.success && p.success(); },
  readText: function(p){ var v = store.get(p.uri); if (v === undefined){ p.fail && p.fail({}, 301); return } p.success && p.success({text: (v instanceof Buffer ? v.toString('utf8') : String(v))}); },
  writeArrayBuffer: function(p){ var cur = store.get(p.uri) || ''; var chunk = Buffer.from(p.buffer); var s = p.append ? Buffer.concat([cur, chunk]) : chunk; store.set(p.uri, s); p.success && p.success(); },
  readArrayBuffer: function(p){ var cur = store.get(p.uri) || Buffer.alloc(0); var st=p.position||0; var s = cur.subarray(st, st + (p.length||999999)); p.success && p.success({buffer: new Uint8Array(s)}); },
  get: function(p){ var cur = store.get(p.uri); if (!cur){ p.fail && p.fail({}, 301); return } p.success && p.success({uri: p.uri, length: cur.length, type:'file'}); },
  access: function(p){ var v = store.get(p.uri); if (v && !(v instanceof Buffer && v.length === 0 && !p.__dir)){ p.success && p.success(); return } p.fail && p.fail({}, 301); },
  mkdir: function(p){ store.set(p.uri, store.get(p.uri) || ''); p.success && p.success(); },
  list: function(p){ var files=[]; store.forEach(function(v,k){ if (v && k.indexOf(p.uri)===0) files.push({uri:k, length: v.length}) }); p.success && p.success({fileList: files}); },
  delete: function(p){ store.delete(p.uri); p.success && p.success(); },
  copy: function(p){ store.set(p.dstUri, store.get(p.srcUri) || ''); p.success && p.success(); },
  __store: store
}
export default api
