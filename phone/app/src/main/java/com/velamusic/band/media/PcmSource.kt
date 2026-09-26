package com.velamusic.band.media

import java.io.Closeable

/**
 * PCM 原始采样流。由解码器（MediaCodecDecoder）产出，喂给编码器。
 */
interface PcmSource : Closeable {
    val sampleRate: Int
    val channels: Int
    val bitDepth: Int

    /** 读取到 [buffer]，返回实际字节数；-1 表示流结束。 */
    fun read(buffer: ByteArray): Int

    override fun close()
}
