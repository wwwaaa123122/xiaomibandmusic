package com.velamusic.flasher

import java.io.IOException

/** BLE 传输层抽象；MockTransport 用于无手环自测。 */
interface Transport {
    @Throws(IOException::class)
    fun write(data: ByteArray)
    fun nextEvent(timeoutMs: Long): LcEvent?
    fun sleep(ms: Long) {
        Thread.sleep(ms)
    }
}

class FlashException(message: String) : Exception(message)

/** 与 tools/flasher.js、tools/flash_ap.py 相同的刷写状态机。 */
object Flasher {
    data class Result(
        val ok: Boolean,
        val bytesSent: Int,
        val chunks: Int,
        val completed: Boolean,
        val lastAck: String?
    )

    private fun waitEvent(
        transport: Transport,
        timeoutMs: Long,
        predicate: (LcEvent) -> Boolean
    ): LcEvent? {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (true) {
            val remaining = deadline - System.currentTimeMillis()
            if (remaining <= 0) return null
            val ev = transport.nextEvent(remaining) ?: return null
            if (ev is LcEvent.Error) throw FlashException(ev.message)
            if (predicate(ev)) return ev
        }
    }

    /** 探测路径；返回 (ok, size 或错误原因) */
    fun probe(transport: Transport, path: String, timeoutMs: Long = 3000): Pair<Boolean, Any> {
        transport.write(LcProto.asciiBytes("061$path"))
        val ev = waitEvent(transport, timeoutMs) {
            it is LcEvent.Export || (it is LcEvent.Status && (it.code == "331" || it.code == "340"))
        } ?: return Pair(false, "timeout")
        return when (ev) {
            is LcEvent.Export -> Pair(true, ev.size)
            is LcEvent.Status -> Pair(false, "status ${ev.code}")
            else -> Pair(false, "unexpected")
        }
    }

    fun flash(
        transport: Transport,
        image: ByteArray,
        path: String = "/dev/flash_ap",
        timeoutMs: Long = 15000,
        onProgress: (Int, Int) -> Unit = { _, _ -> },
        log: (String) -> Unit = {},
        sendAtHandshake: Boolean = true,
        candidatePaths: List<String>? = null
    ): Result {
        val check = LcProto.validateImage(image)
        if (!check.ok) throw FlashException("镜像自检失败：${check.reason}")
        val magicLabel = when {
            check.isFlashMagic -> "1cec57be"
            check.isSourceMagic -> "ffffffff"
            else -> "unknown"
        }
        log("镜像校验通过：size=${image.size} crc=0x${check.storedCrc.toString(16)} magic0=$magicLabel")

        // 1. AT 握手（正常模式需要；FAC 急救模式跳过，与 AzkiDeck 急救流程一致）
        if (sendAtHandshake) {
            transport.write(LcProto.asciiBytes("00AT^START"))
            val hs = waitEvent(transport, 1200) { it is LcEvent.Text || it is LcEvent.Status }
            if (hs is LcEvent.Text) log("AT 握手响应：${hs.text.trim()}")
            transport.sleep(100)
        } else {
            log("急救模式：跳过 00AT^START 握手")
        }

        // 2. 探测路径（急救模式依次尝试 /dev/flash_ap、/dev/flashap、/dev/ap）
        val paths = candidatePaths ?: listOf(path)
        var foundPath: String? = null
        var lastProbeVal: Any = "timeout"
        for (p in paths) {
            log("探测 $p ...")
            val (probeOk, probeVal) = probe(transport, p, 4000)
            if (probeOk) {
                foundPath = p
                log("路径可用：$p，读取到大小字段：$probeVal 字节")
                break
            }
            lastProbeVal = probeVal
            log("探测 $p 失败：$probeVal")
        }
        if (foundPath == null) {
            throw FlashException(
                "无法访问任何候选路径（$lastProbeVal）。手环可能不在急救/工厂模式，或该固件未开放 lcproto 服务。"
            )
        }
        val targetPath = foundPath

        // 3. 打开文件写入
        val size = image.size
        val cmd = "33${LcProto.CHUNK_TOKEN},$targetPath,$size"
        log("发送写入请求：$cmd")
        transport.write(LcProto.asciiBytes(cmd))
        val ready = waitEvent(transport, 5000) {
            it is LcEvent.Status && (it.code == "330" || it.code == "331" || it.code == "310" || it.code == "340")
        } ?: throw FlashException("设备未响应写入请求（等待 330 超时）")
        val readyCode = (ready as LcEvent.Status).code
        if (readyCode == "331" || readyCode == "340") {
            throw FlashException("设备拒绝打开 $targetPath（状态 $readyCode）")
        }
        log("设备已打开文件（状态 $readyCode），开始发送 $size 字节...")

        // 4. 分块发送
        var offset = 0
        var chunkIndex = 0
        var completed = false
        var lastAck: String? = null
        while (offset < size) {
            val end = minOf(offset + LcProto.CHUNK_DATA_SIZE, size)
            val packet = LcProto.makeChunk(image.copyOfRange(offset, end))
            var acked = false
            var attempt = 1
            while (attempt <= 3 && !acked) {
                transport.write(packet)
                val ev = waitEvent(transport, timeoutMs) {
                    it is LcEvent.Status &&
                        (it.code == "310" || it.code == "311" || it.code == "320" || it.code == "321" || it.code == "340")
                } ?: throw FlashException("等待块 $chunkIndex 确认超时（offset=$offset）")
                val code = (ev as LcEvent.Status).code
                if (code == "311") {
                    log("块 $chunkIndex CRC 错（311），重发 $attempt/3")
                    attempt++
                    continue
                }
                when (code) {
                    "321" -> throw FlashException("设备报告大小错误（321），offset=$offset")
                    "340" -> {
                        if (end >= size) {
                            completed = true
                            acked = true
                            lastAck = code
                        } else {
                            throw FlashException("设备报告写入错误（340），offset=$offset")
                        }
                    }
                    "320" -> {
                        completed = true
                        acked = true
                        lastAck = code
                    }
                    else -> {
                        acked = true
                        lastAck = code
                    }
                }
            }
            if (!acked) throw FlashException("块 $chunkIndex 连续 3 次 CRC 失败")
            offset = end
            chunkIndex++
            onProgress(offset, size)
            if (completed) break
            transport.sleep(1)
        }

        // 5. 最后一块若只收到 310，再等 320/340
        if (!completed) {
            val done = waitEvent(transport, 3000) {
                it is LcEvent.Status && (it.code == "320" || it.code == "340")
            }
            if (done is LcEvent.Status) {
                completed = true
                lastAck = done.code
            }
        }
        log("发送结束：offset=$offset/$size chunks=$chunkIndex completed=$completed last=$lastAck")

        // 6. 重启
        log("发送重启命令 00AT^REBOOT")
        try {
            transport.write(LcProto.asciiBytes("00AT^REBOOT"))
        } catch (e: Exception) {
            log("重启命令发送异常：$e")
        }
        transport.sleep(500)
        return Result(true, offset, chunkIndex, completed, lastAck)
    }
}
