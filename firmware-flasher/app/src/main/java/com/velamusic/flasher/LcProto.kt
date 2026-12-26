package com.velamusic.flasher

import java.util.UUID
import java.util.zip.CRC32

/** lcproto 通知解析结果 / 连接错误事件 */
sealed class LcEvent {
    data class Status(val code: String) : LcEvent()
    data class Export(val size: Long) : LcEvent()
    data class Text(val text: String) : LcEvent()
    data class Error(val message: String) : LcEvent()
}

/**
 * lcproto 协议常量与纯函数：
 *   1. "00AT^START"                    AT 握手
 *   2. "061<path>"                     探测/只读打开，返回 0x40 + 4 字节大端 size
 *   3. "33<token>,<path>,<size>"       写打开，token 固定 "4484"
 *   4. 数据块 = 最多 4480 字节 + 4 字节小端 CRC32
 *   5. 状态：310 成功 / 311 CRC 错 / 320 完成 / 321 大小错 / 330 就绪 / 331 打开失败 / 340 错误或结束
 *   6. "00AT^REBOOT"                   重启
 */
object LcProto {
    val SERVICE_UUID: UUID = UUID.fromString("1b7e8251-2877-41c3-b46e-cf057c562023")
    val CHAR_UUID: UUID = UUID.fromString("8ac32d3f-5cb9-4d44-bec2-ee689169f626")
    val CCCD_UUID: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")

    const val CHUNK_DATA_SIZE = 4480
    const val CHUNK_TOKEN = "4484"
    const val HEADER_MAGIC = 0xDEADDEADL
    const val FLASH_MAGIC = 0xBE57EC1CL

    data class ImageInfo(
        val ok: Boolean,
        val reason: String? = null,
        val magic: Long = 0,
        val storedCrc: Long = 0,
        val calcCrc: Long = 0,
        val size: Long = 0,
        val magic0: Long = 0,
        val isFlashMagic: Boolean = false,
        val isSourceMagic: Boolean = false
    )

    fun u32le(b: ByteArray, off: Int): Long =
        (b[off].toLong() and 0xFF) or
            ((b[off + 1].toLong() and 0xFF) shl 8) or
            ((b[off + 2].toLong() and 0xFF) shl 16) or
            ((b[off + 3].toLong() and 0xFF) shl 24)

    fun crc32(data: ByteArray, offset: Int = 0, length: Int = data.size - offset): Long {
        val c = CRC32()
        c.update(data, offset, length)
        return c.value and 0xFFFFFFFFL
    }

    /**
     * 校验 AP 镜像自检头：
     *   +0x800 = 0xDEADDEAD
     *   +0x804 = CRC32（计算时 0x000..0x003 固定按 ff ff ff ff，0x800..0x80B 清零）
     *   +0x808 = 文件长度
     * 同时识别 flash 变体（0x000 = 1c ec 57 be）。
     */
    fun validateImage(bytes: ByteArray): ImageInfo {
        if (bytes.size < 0x810) {
            return ImageInfo(false, "镜像太小（${bytes.size} 字节）")
        }
        val magic = u32le(bytes, 0x800)
        val stored = u32le(bytes, 0x804)
        val size = u32le(bytes, 0x808)
        val magic0 = u32le(bytes, 0)
        val tmp = bytes.copyOf()
        tmp[0] = 0xFF.toByte()
        tmp[1] = 0xFF.toByte()
        tmp[2] = 0xFF.toByte()
        tmp[3] = 0xFF.toByte()
        for (i in 0x800 until 0x80C) tmp[i] = 0
        val calc = crc32(tmp)
        val ok = magic == HEADER_MAGIC && size == bytes.size.toLong() && stored == calc
        return ImageInfo(
            ok = ok,
            reason = if (ok) null else
                "magic=0x${magic.toString(16)} size=$size/${bytes.size} crc=0x${stored.toString(16)}/0x${calc.toString(16)}",
            magic = magic,
            storedCrc = stored,
            calcCrc = calc,
            size = size,
            magic0 = magic0,
            isFlashMagic = magic0 == FLASH_MAGIC,
            isSourceMagic = magic0 == 0xFFFFFFFFL
        )
    }

    fun makeChunk(data: ByteArray): ByteArray {
        val out = ByteArray(data.size + 4)
        System.arraycopy(data, 0, out, 0, data.size)
        val c = crc32(data)
        out[data.size] = (c and 0xFF).toByte()
        out[data.size + 1] = ((c ushr 8) and 0xFF).toByte()
        out[data.size + 2] = ((c ushr 16) and 0xFF).toByte()
        out[data.size + 3] = ((c ushr 24) and 0xFF).toByte()
        return out
    }

    fun asciiBytes(s: String): ByteArray = s.toByteArray(Charsets.US_ASCII)

    fun parseNotification(bytes: ByteArray): LcEvent? {
        if (bytes.isEmpty()) return null
        if ((bytes[0].toInt() and 0xFF) == 0x40 && bytes.size >= 5) {
            val size = ((bytes[1].toLong() and 0xFF) shl 24) or
                ((bytes[2].toLong() and 0xFF) shl 16) or
                ((bytes[3].toLong() and 0xFF) shl 8) or
                (bytes[4].toLong() and 0xFF)
            return LcEvent.Export(size)
        }
        var i = 0
        while (i + 5 <= bytes.size && (bytes[i].toInt() and 0xFF) == 0x40) i += 5
        val sb = StringBuilder()
        for (j in i until bytes.size) sb.append((bytes[j].toInt() and 0xFF).toChar())
        val s = sb.toString()
        for (j in 0..(s.length - 3)) {
            val c0 = s[j]
            val c1 = s[j + 1]
            val c2 = s[j + 2]
            if (c0 in '0'..'9' && c1 in '0'..'9' && c2 in '0'..'9') {
                return LcEvent.Status(s.substring(j, j + 3))
            }
        }
        return LcEvent.Text(s)
    }
}
