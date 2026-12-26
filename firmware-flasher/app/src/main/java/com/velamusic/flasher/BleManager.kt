package com.velamusic.flasher

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.ParcelUuid
import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

data class ScanDevice(
    val device: BluetoothDevice,
    val name: String,
    val address: String,
    val rssi: Int,
    val hasService: Boolean
)

/**
 * Android BLE 传输层，实现 lcproto GATT 连接/通知/写队列。
 * 连接流程参考 AzkiDeck 急救实现：
 *   connectGatt(TRANSPORT_LE) -> requestMtu(517) -> discoverServices
 *   -> 找 8ac32d3f 特征 -> 写 CCCD 开启通知 -> 写分片 = clamp(mtu-3, 20, 490)
 */
class BleManager(private val context: Context, private val listener: Listener) {
    interface Listener {
        fun onBleLog(msg: String)
        fun onReady(mtu: Int)
        fun onDisconnected(reason: String)
        fun onChunkSizeChanged(size: Int)
    }

    private enum class WriteResult { OK, REJECTED, TIMEOUT }

    private class PendingWrite(val latch: CountDownLatch, val ok: AtomicBoolean)

    private val mainHandler = Handler(Looper.getMainLooper())
    private val bluetoothManager = context.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
    val adapter: BluetoothAdapter? get() = bluetoothManager.adapter

    private var scanner: android.bluetooth.le.BluetoothLeScanner? = null
    private var scanCallback: ScanCallback? = null
    private var scanning = false
    private val scanTimeout = Runnable { stopScan() }
    private val mtuFallback = Runnable {
        val g = gatt
        if (g != null && connected && !servicesRequested && !discoverScheduled) {
            listener.onBleLog("未收到 MTU 回调，直接发现服务")
            scheduleDiscovery(g, 0)
        }
    }

    private var gatt: BluetoothGatt? = null
    private var characteristic: BluetoothGattCharacteristic? = null
    private val eventQueue = LinkedBlockingQueue<LcEvent>()
    private var pendingWrite: PendingWrite? = null
    private var servicesRequested = false
    private var discoverScheduled = false
    private var cacheRefreshed = false
    private var cccdAttempt = 0
    private var useIndicationValue = false
    @Volatile
    private var connected = false
    @Volatile
    private var ready = false
    @Volatile
    private var writeChunkSize = 20
    @Volatile
    private var mtu = 23

    val transport = object : Transport {
        override fun write(data: ByteArray) = writeBytes(data)

        override fun nextEvent(timeoutMs: Long): LcEvent? {
            return try {
                eventQueue.poll(timeoutMs, TimeUnit.MILLISECONDS)
            } catch (e: InterruptedException) {
                Thread.currentThread().interrupt()
                LcEvent.Error("已中断")
            }
        }

        override fun sleep(ms: Long) {
            Thread.sleep(ms)
        }
    }

    fun isReady(): Boolean = ready && connected
    fun currentChunkSize(): Int = writeChunkSize
    fun currentMtu(): Int = mtu
    fun clearEvents() = eventQueue.clear()

    @SuppressLint("MissingPermission")
    fun startScan(
        scanAll: Boolean,
        onDevice: (ScanDevice) -> Unit,
        onError: (String) -> Unit
    ) {
        stopScan()
        val ad = adapter
        if (ad == null) {
            onError("设备不支持蓝牙")
            return
        }
        try {
            if (!ad.isEnabled) {
                onError("请先打开手机蓝牙")
                return
            }
        } catch (e: SecurityException) {
            onError("缺少蓝牙权限：${e.message}")
            return
        }
        val sc = try {
            ad.bluetoothLeScanner
        } catch (e: Exception) {
            onError("无法获取 BLE 扫描器：${e.message}")
            return
        }
        if (sc == null) {
            onError("无法获取 BLE 扫描器（请确认蓝牙已开启）")
            return
        }
        val filters: List<ScanFilter>? = if (scanAll) {
            null
        } else {
            listOf(ScanFilter.Builder().setServiceUuid(ParcelUuid(LcProto.SERVICE_UUID)).build())
        }
        val settings = ScanSettings.Builder()
            .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
            .build()
        val cb = object : ScanCallback() {
            override fun onScanResult(callbackType: Int, result: ScanResult) {
                val dev = result.device ?: return
                val name = try {
                    dev.name ?: ""
                } catch (e: SecurityException) {
                    ""
                }
                val hasService = result.scanRecord?.serviceUuids?.any { it.uuid == LcProto.SERVICE_UUID } == true
                onDevice(ScanDevice(dev, name, dev.address ?: "", result.rssi, hasService))
            }

            override fun onScanFailed(errorCode: Int) {
                scanning = false
                scanner = null
                scanCallback = null
                onError("BLE 扫描失败（error=$errorCode）")
            }
        }
        scanCallback = cb
        scanner = sc
        scanning = true
        try {
            sc.startScan(filters, settings, cb)
        } catch (e: Exception) {
            scanning = false
            scanner = null
            scanCallback = null
            onError("BLE 扫描异常：${e.message}")
            return
        }
        mainHandler.postDelayed(scanTimeout, 12000)
    }

    @SuppressLint("MissingPermission")
    fun stopScan() {
        mainHandler.removeCallbacks(scanTimeout)
        val cb = scanCallback
        val sc = scanner
        if (scanning && cb != null && sc != null) {
            try {
                sc.stopScan(cb)
            } catch (_: Exception) {
            }
        }
        scanning = false
        scanCallback = null
        scanner = null
    }

    @SuppressLint("MissingPermission")
    fun connect(device: BluetoothDevice) {
        disconnectInternal(false)
        eventQueue.clear()
        servicesRequested = false
        discoverScheduled = false
        cacheRefreshed = false
        cccdAttempt = 0
        useIndicationValue = false
        mtu = 23
        writeChunkSize = 20
        ready = false
        connected = false
        val g = try {
            device.connectGatt(context, false, gattCallback, BluetoothDevice.TRANSPORT_LE)
        } catch (e: SecurityException) {
            listener.onBleLog("连接失败：缺少蓝牙权限（${e.message}）")
            return
        } catch (e: Exception) {
            listener.onBleLog("连接失败：${e.message}")
            return
        }
        if (g == null) {
            listener.onBleLog("连接失败：connectGatt 返回 null")
            return
        }
        gatt = g
        listener.onBleLog("正在连接 ${device.address} ...")
    }

    fun disconnect() {
        disconnectInternal(true)
    }

    private fun disconnectInternal(notify: Boolean) {
        mainHandler.removeCallbacks(mtuFallback)
        ready = false
        connected = false
        val p = pendingWrite
        pendingWrite = null
        if (p != null) {
            p.ok.set(false)
            p.latch.countDown()
        }
        val g = gatt
        gatt = null
        characteristic = null
        servicesRequested = false
        discoverScheduled = false
        cacheRefreshed = false
        if (g != null) {
            try {
                g.disconnect()
            } catch (_: Exception) {
            }
            try {
                g.close()
            } catch (_: Exception) {
            }
        }
        if (notify) {
            eventQueue.offer(LcEvent.Error("连接已断开"))
            listener.onDisconnected("已断开")
        }
    }

    @SuppressLint("PrivateApi")
    private fun refreshGattCache(g: BluetoothGatt) {
        try {
            val m = try {
                g.javaClass.getMethod("refresh")
            } catch (_: NoSuchMethodException) {
                g.javaClass.getDeclaredMethod("refresh").apply { isAccessible = true }
            }
            val result = m.invoke(g)
            listener.onBleLog("已调用 BluetoothGatt.refresh()：$result")
        } catch (e: Throwable) {
            listener.onBleLog("无法调用 BluetoothGatt.refresh()（${e.javaClass.simpleName}）")
        }
    }

    private fun scheduleDiscovery(g: BluetoothGatt, delayMs: Long) {
        if (discoverScheduled) return
        discoverScheduled = true
        if (!cacheRefreshed) {
            cacheRefreshed = true
            refreshGattCache(g)
        }
        mainHandler.postDelayed({
            discoverScheduled = false
            if (gatt === g && connected && !servicesRequested) discoverServices(g)
        }, delayMs)
    }

    private fun discoverServices(g: BluetoothGatt) {
        if (servicesRequested) return
        servicesRequested = true
        val ok = try {
            g.discoverServices()
        } catch (e: Exception) {
            false
        }
        if (!ok) {
            servicesRequested = false
            val msg = "启动服务发现失败"
            eventQueue.offer(LcEvent.Error(msg))
            listener.onBleLog(msg)
        }
    }

    private fun handleCccdFailure(g: BluetoothGatt, reason: String) {
        if (cccdAttempt == 0) {
            cccdAttempt = 1
            listener.onBleLog("$reason；刷新 GATT 缓存并重新发现服务（重试 1/2）")
            servicesRequested = false
            discoverScheduled = false
            cacheRefreshed = false
            mainHandler.removeCallbacks(mtuFallback)
            scheduleDiscovery(g, 250)
            return
        }
        if (cccdAttempt == 1) {
            cccdAttempt = 2
            useIndicationValue = true
            listener.onBleLog("$reason；改用 indication 值并重新发现服务（重试 2/2）")
            servicesRequested = false
            discoverScheduled = false
            cacheRefreshed = false
            mainHandler.removeCallbacks(mtuFallback)
            scheduleDiscovery(g, 250)
            return
        }
        ready = false
        connected = false
        val hint = "$reason。请关闭再打开手机蓝牙，或重启手机后重试；" +
            "也可以换一台没连过该手环的手机再试。"
        eventQueue.offer(LcEvent.Error(hint))
        listener.onBleLog(hint)
        try {
            g.close()
        } catch (_: Exception) {
        }
        if (gatt === g) {
            gatt = null
            characteristic = null
        }
        listener.onDisconnected("lcproto 通知启用失败（$reason）")
    }

    private fun handleNotification(value: ByteArray) {
        val ev = LcProto.parseNotification(value) ?: return
        eventQueue.offer(ev)
    }

    private val gattCallback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            if (g !== gatt) return
            if (status == BluetoothGatt.GATT_SUCCESS && newState == BluetoothProfile.STATE_CONNECTED) {
                connected = true
                listener.onBleLog("GATT 已连接，协商 MTU 517 ...")
                val ok = try {
                    g.requestMtu(517)
                } catch (e: Exception) {
                    false
                }
                if (!ok) {
                    mtu = 23
                    writeChunkSize = 20
                    scheduleDiscovery(g, 100)
                } else {
                    mainHandler.removeCallbacks(mtuFallback)
                    mainHandler.postDelayed(mtuFallback, 1500)
                }
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED || status != BluetoothGatt.GATT_SUCCESS) {
                val reason = if (status == BluetoothGatt.GATT_SUCCESS) {
                    "连接已断开"
                } else {
                    "连接断开/错误 status=$status state=$newState"
                }
                mainHandler.removeCallbacks(mtuFallback)
                ready = false
                connected = false
                servicesRequested = false
                discoverScheduled = false
                val p = pendingWrite
                pendingWrite = null
                if (p != null) {
                    p.ok.set(false)
                    p.latch.countDown()
                }
                eventQueue.offer(LcEvent.Error(reason))
                try {
                    g.close()
                } catch (_: Exception) {
                }
                if (gatt === g) {
                    gatt = null
                    characteristic = null
                }
                listener.onDisconnected(reason)
            }
        }

        override fun onMtuChanged(g: BluetoothGatt, newMtu: Int, status: Int) {
            if (g !== gatt) return
            mainHandler.removeCallbacks(mtuFallback)
            mtu = newMtu
            writeChunkSize = (newMtu - 3).coerceIn(20, 490)
            listener.onChunkSizeChanged(writeChunkSize)
            listener.onBleLog("MTU=$newMtu，BLE 写分片=$writeChunkSize 字节")
            scheduleDiscovery(g, 150)
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            if (g !== gatt) return
            mainHandler.removeCallbacks(mtuFallback)
            if (status != BluetoothGatt.GATT_SUCCESS) {
                val msg = "服务发现失败（status=$status）"
                eventQueue.offer(LcEvent.Error(msg))
                listener.onBleLog(msg)
                return
            }
            var ch: BluetoothGattCharacteristic? = null
            var foundService: android.bluetooth.BluetoothGattService? = null
            for (service in g.services) {
                val c = service.getCharacteristic(LcProto.CHAR_UUID)
                if (c != null) {
                    ch = c
                    foundService = service
                    break
                }
            }
            if (ch == null) {
                val msg = "未找到 lcproto 特征（8ac32d3f...），设备可能未开放该服务"
                eventQueue.offer(LcEvent.Error(msg))
                listener.onBleLog(msg)
                return
            }
            characteristic = ch
            listener.onBleLog(
                "发现 lcproto：service=${foundService?.uuid} char=${ch.uuid} " +
                    "properties=0x${ch.properties.toString(16)} permissions=0x${ch.permissions.toString(16)}"
            )
            val enabled = try {
                g.setCharacteristicNotification(ch, true)
            } catch (e: Exception) {
                false
            }
            if (!enabled) {
                handleCccdFailure(g, "setCharacteristicNotification=false")
                return
            }
            val desc = ch.getDescriptor(LcProto.CCCD_UUID)
            if (desc == null) {
                val msg = "lcproto 特征缺少 CCCD 描述符"
                eventQueue.offer(LcEvent.Error(msg))
                listener.onBleLog(msg)
                return
            }
            listener.onBleLog(
                "CCCD：${desc.uuid} permissions=0x${desc.permissions.toString(16)} " +
                    "尝试=${cccdAttempt + 1} 值=${if (useIndicationValue) "indication" else "notification"}"
            )
            val value = if (useIndicationValue) {
                BluetoothGattDescriptor.ENABLE_INDICATION_VALUE
            } else {
                BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
            }
            val started = try {
                if (Build.VERSION.SDK_INT >= 33) {
                    g.writeDescriptor(desc, value) == 0
                } else {
                    @Suppress("DEPRECATION")
                    desc.value = value
                    @Suppress("DEPRECATION")
                    g.writeDescriptor(desc)
                }
            } catch (e: Exception) {
                false
            }
            if (!started) {
                handleCccdFailure(g, "写入 CCCD 被拒绝")
            }
        }

        override fun onDescriptorWrite(g: BluetoothGatt, descriptor: BluetoothGattDescriptor, status: Int) {
            if (g !== gatt) return
            if (status == BluetoothGatt.GATT_SUCCESS) {
                ready = true
                listener.onBleLog(
                    "lcproto 通知已启用（尝试=${cccdAttempt + 1}，" +
                        "值=${if (useIndicationValue) "indication" else "notification"}）"
                )
                listener.onReady(mtu)
            } else {
                ready = false
                handleCccdFailure(g, "启用 lcproto 通知失败（status=$status）")
            }
        }

        override fun onCharacteristicWrite(
            g: BluetoothGatt,
            ch: BluetoothGattCharacteristic,
            status: Int
        ) {
            if (g !== gatt) return
            val p = pendingWrite
            if (p != null) {
                pendingWrite = null
                p.ok.set(status == BluetoothGatt.GATT_SUCCESS)
                p.latch.countDown()
            }
        }

        override fun onCharacteristicChanged(
            g: BluetoothGatt,
            ch: BluetoothGattCharacteristic,
            value: ByteArray
        ) {
            if (g !== gatt) return
            handleNotification(value)
        }

        @Suppress("DEPRECATION")
        override fun onCharacteristicChanged(g: BluetoothGatt, ch: BluetoothGattCharacteristic) {
            if (g !== gatt) return
            @Suppress("DEPRECATION")
            val value = ch.value ?: return
            handleNotification(value)
        }
    }

    @Throws(IOException::class)
    private fun writeBytes(data: ByteArray) {
        if (!isReady()) throw IOException("手环未连接/未就绪")
        var off = 0
        while (off < data.size) {
            val chunk = writeChunkSize
            val end = minOf(off + chunk, data.size)
            val piece = data.copyOfRange(off, end)
            when (writePiece(piece)) {
                WriteResult.OK -> off = end
                WriteResult.REJECTED -> {
                    if (writeChunkSize > 20) {
                        writeChunkSize = 20
                        listener.onChunkSizeChanged(20)
                        listener.onBleLog("BLE 写分片被拒绝，自动降到 20 字节")
                        continue
                    }
                    throw IOException("BLE 写入被拒绝（chunk=$chunk）")
                }
                WriteResult.TIMEOUT -> throw IOException("BLE 写入超时（chunk=$chunk）")
            }
        }
    }

    private fun writePiece(piece: ByteArray): WriteResult {
        val p = PendingWrite(CountDownLatch(1), AtomicBoolean(false))
        pendingWrite = p
        mainHandler.post {
            val g = gatt
            val ch = characteristic
            if (g == null || ch == null || !connected) {
                if (pendingWrite === p) pendingWrite = null
                p.ok.set(false)
                p.latch.countDown()
                return@post
            }
            val accepted = try {
                if (Build.VERSION.SDK_INT >= 33) {
                    g.writeCharacteristic(
                        ch,
                        piece,
                        BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
                    ) == 0
                } else {
                    @Suppress("DEPRECATION")
                    ch.writeType = BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
                    @Suppress("DEPRECATION")
                    ch.value = piece
                    @Suppress("DEPRECATION")
                    g.writeCharacteristic(ch)
                }
            } catch (e: Exception) {
                false
            }
            if (!accepted) {
                if (pendingWrite === p) pendingWrite = null
                p.ok.set(false)
                p.latch.countDown()
            }
        }
        val finished = try {
            p.latch.await(5000, TimeUnit.MILLISECONDS)
        } catch (e: InterruptedException) {
            Thread.currentThread().interrupt()
            false
        }
        if (!finished) {
            if (pendingWrite === p) pendingWrite = null
            return WriteResult.TIMEOUT
        }
        return if (p.ok.get()) WriteResult.OK else WriteResult.REJECTED
    }
}
