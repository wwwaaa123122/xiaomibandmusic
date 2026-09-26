
var bus = { outbox: [], onmessage: null, onopen: null, onclose: null, onerror: null }
var inst = {
  send: function(p){ p.success && p.success(); bus.outbox.push(p.data); return Promise.resolve() },
  set onmessage(fn){ bus.onmessage = fn }, get onmessage(){ return bus.onmessage },
  set onopen(fn){ bus.onopen = fn },
  set onclose(fn){ bus.onclose = fn },
  set onerror(fn){ bus.onerror = fn },
  getReadyState: function(p){ p.success && p.success({status:1}); return Promise.resolve({data:{status:1}}) },
  diagnosis: function(p){ p.success && p.success({status:0}); return Promise.resolve({data:{status:0}}) }
}
var api = { instance: function(){ return inst } }
export default api
export var __bus = bus
