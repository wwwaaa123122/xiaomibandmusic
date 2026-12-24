/**
 * 设备可用存储空间计算
 *
 * 背景：@system.device.getAvailableStorage() 返回值只扣除了系统已占用部分，
 *      并**没有**扣除厂商固件预留空间。手环 9 Pro 标称 256MB 闪存，
 *      实测可用只有约 40~60MB，直接用 API 返回值会导致导入到一半失败。
 *
 * 数据源：米坛 com.bandbbs.ebook 项目 storageUtils.js（真机实测表）。
 */
import device from '@system.device'
import Config from './config.js'

/**
 * 各设备型号的系统预留空间（字节）
 */
export function getReservedStorage(product) {
  if (!product) return Config.RESERVED_STORAGE
  if (product === 'REDMI Watch 5' || product === 'REDMI Watch 6') {
    return 120 * 1024 * 1024
  }
  if (product.indexOf('Xiaomi Smart Band 9') >= 0) {
    return 64 * 1024 * 1024
  }
  if (product.indexOf('Xiaomi Smart Band 10') >= 0) {
    return 90 * 1024 * 1024
  }
  if (product === 'Xiaomi Smart Band 8 Pro') return 84 * 1024 * 1024
  return Config.RESERVED_STORAGE
}

/**
 * 计算实际可供应用使用的空间
 */
export function calculateStorageInfo(totalStorage, availableStorage, product) {
  var reserved = getReservedStorage(product)
  var used = totalStorage - availableStorage
  var actual = totalStorage - reserved - used
  if (actual < 0) actual = 0
  return {
    totalStorage: totalStorage,
    availableStorage: availableStorage,
    reservedStorage: reserved,
    usedStorage: used,
    actualAvailable: actual,
    low: actual < Config.LOW_STORAGE_BYTES
  }
}

/**
 * 异步读取设备存储信息
 * @returns {Promise<{product: String, storage: Object}>}
 */
export function fetchDeviceInfo() {
  return new Promise(function (resolve, reject) {
    device.getInfo({
      success: function (info) {
        var product = info.product || ''
        device.getTotalStorage({
          success: function (total) {
            device.getAvailableStorage({
              success: function (avail) {
                resolve({
                  product: product,
                  storage: calculateStorageInfo(
                    total.totalStorage || 0,
                    avail.availableStorage || 0,
                    product
                  )
                })
              },
              fail: function () {
                device.getTotalStorage({
                  success: function (t2) {
                    resolve({ product: product, storage: calculateStorageInfo(t2.totalStorage || 0, 0, product) })
                  },
                  fail: reject
                })
              }
            })
          },
          fail: reject
        })
      },
      fail: reject
    })
  })
}
