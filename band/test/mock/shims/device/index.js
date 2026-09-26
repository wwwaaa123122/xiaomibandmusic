
var api = {
  getInfo: function(p){ p.success && p.success({product:'Xiaomi Smart Band 9 Pro', brand:'Xiaomi', deviceType:'band'}); return Promise.resolve() },
  getTotalStorage: function(p){ p.success && p.success({totalStorage: 256*1024*1024}); return Promise.resolve() },
  getAvailableStorage: function(p){ p.success && p.success({availableStorage: 190*1024*1024}); return Promise.resolve() }
}
export default api
