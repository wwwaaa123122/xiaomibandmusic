package com.velamusic.band.transfer

import android.util.Base64

/**
 * 字节切片 + base64 编码。
 *
 * base64 膨胀 4/3：8192 字节原始数据 -> 约 11KB 文本。
 * interconnect 帧过大容易丢，8192 是保守取值，和手环端 CHUNK_BYTES 对齐。
 */
object Chunker {

    /** 把 [data] 切成 [chunkBytes] 大小的分片，seq 从 0 开始。 */
    fun split(data: ByteArray, chunkBytes: Int, id: String, kind: String): List<ChunkRef> {
        require(chunkBytes > 0) { "chunkBytes must be > 0" }
        if (data.isEmpty()) return emptyList()

        val out = ArrayList<ChunkRef>((data.size + chunkBytes - 1) / chunkBytes)
        var seq = 0
        var off = 0
        while (off < data.size) {
            val end = minOf(off + chunkBytes, data.size)
            val slice = data.copyOfRange(off, end)
            out.add(ChunkRef(id, seq, kind, Base64.encodeToString(slice, Base64.NO_WRAP), slice.size))
            off = end
            seq++
        }
        return out
    }

    /** 整文件读入内存。手环端 10MB 上限保证不会 OOM。 */
    fun readAll(path: String, maxBytes: Long = 11L * 1024 * 1024): ByteArray {
        val b = java.io.File(path).readBytes()
        require(b.size.toLong() <= maxBytes) { "文件过大: ${b.size}B > ${maxBytes}B" }
        return b
    }
}

/** 一个待发送分片的描述。 */
data class ChunkRef(
    val id: String,
    val seq: Int,
    val kind: String,
    val base64: String,
    val bytes: Int
)
