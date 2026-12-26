package com.velamusic.flasher

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/**
 * 无蓝牙 mock 设备：模拟 lcproto 固件端，验证镜像校验、命令解析、
 * 4484 字节分块 CRC、311 重发、320 完成与重启命令。
 * 默认在第 7 块注入一次 CRC 错误，验证重发路径。
 */
class MockTransport(private val corruptOnceAt: Int = 7) : Transport {
    private val events = LinkedBlockingQueue<LcEvent>()
    private var state = STATE_IDLE
    private var cmdBuf = ByteArrayOutputStream()
    private var dataBuf = ByteArrayOutputStream()
    private var fileSize = 0
    private var written = 0
    private var chunkIndex = 0
    private var corrupted = false

    var received: ByteArray? = null
        private set
    var rebooted: Boolean = false
        private set
    var probedPath: String? = null
        private set
    var openedPath: String? = null
        private set
    val commands = ArrayList<String>()

    companion object {
        private const val STATE_IDLE = 0
        private const val STATE_RECEIVING = 1
        private val RESCUE_PATHS = listOf("/dev/flash_ap", "/dev/flashap", "/dev/ap")
    }

    override fun write(data: ByteArray) {
        // 切成 97 字节小片喂入，模拟 BLE 分片并验证命令/数据流累积逻辑
        var off = 0
        while (off < data.size) {
            val end = minOf(off + 97, data.size)
            feed(data.copyOfRange(off, end))
            off = end
        }
    }

    private fun feed(piece: ByteArray) {
        if (state == STATE_RECEIVING) {
            dataBuf.write(piece)
            consumeChunks()
            return
        }
        cmdBuf.write(piece)
        val s = String(cmdBuf.toByteArray(), Charsets.US_ASCII)
        when {
            s.startsWith("00AT^START") -> {
                cmdBuf.reset()
                commands.add("START")
                events.offer(LcEvent.Text("START=OK\r\n"))
            }
            s.startsWith("00AT^REBOOT") -> {
                cmdBuf.reset()
                commands.add("REBOOT")
                rebooted = true
                events.offer(LcEvent.Text("REBOOT\r\n"))
            }
            s.startsWith("061") -> {
                val p = RESCUE_PATHS.firstOrNull { s == "061$it" }
                if (p != null) {
                    cmdBuf.reset()
                    commands.add("PROBE")
                    probedPath = p
                    events.offer(LcEvent.Export(0x770000L))
                }
            }
            s.startsWith("33") -> {
                val m = Regex("^33(\\d+),([^,]+),(\\d+)$").matchEntire(s) ?: return
                cmdBuf.reset()
                commands.add("OPEN")
                val path = m.groupValues[2]
                if (path !in RESCUE_PATHS) {
                    events.offer(LcEvent.Status("331"))
                    return
                }
                openedPath = path
                val size = m.groupValues[3].toIntOrNull()
                if (size == null || size <= 0) {
                    events.offer(LcEvent.Status("321"))
                    return
                }
                fileSize = size
                written = 0
                chunkIndex = 0
                dataBuf = ByteArrayOutputStream()
                received = ByteArray(size)
                state = STATE_RECEIVING
                events.offer(LcEvent.Status("330"))
            }
        }
    }

    private fun consumeChunks() {
        val all = dataBuf.toByteArray()
        var pos = 0
        while (state == STATE_RECEIVING) {
            val remaining = fileSize - written
            val expect = minOf(LcProto.CHUNK_DATA_SIZE + 4, remaining + 4)
            if (all.size - pos < expect) break
            val packet = all.copyOfRange(pos, pos + expect)
            pos += expect
            val dataLen = expect - 4
            val payload = packet.copyOfRange(0, dataLen)
            val crc = LcProto.u32le(packet, dataLen)
            val badCrc = crc != LcProto.crc32(payload)
            val inject = chunkIndex == corruptOnceAt && !corrupted
            if (badCrc || inject) {
                if (inject) corrupted = true
                events.offer(LcEvent.Status("311"))
                continue
            }
            System.arraycopy(payload, 0, received!!, written, payload.size)
            written += payload.size
            events.offer(LcEvent.Status("310"))
            if (written >= fileSize) {
                state = STATE_IDLE
                events.offer(LcEvent.Status("320"))
                break
            }
            chunkIndex++
        }
        dataBuf = ByteArrayOutputStream()
        if (pos < all.size) {
            dataBuf.write(all, pos, all.size - pos)
        }
    }

    override fun nextEvent(timeoutMs: Long): LcEvent? {
        return try {
            events.poll(timeoutMs, TimeUnit.MILLISECONDS)
        } catch (e: InterruptedException) {
            Thread.currentThread().interrupt()
            LcEvent.Error("已中断")
        }
    }

    override fun sleep(ms: Long) {
        Thread.sleep(ms)
    }
}
