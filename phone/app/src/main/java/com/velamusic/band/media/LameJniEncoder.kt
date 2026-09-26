package com.velamusic.band.media

import java.io.OutputStream

/**
 * 基于 libmp3lame 的 JNI 编码器。
 *
 * 需要在 app/src/main/jniLibs/<abi>/ 下放 libmp3lame.so。
 * 构建方法见 phone/app/jni/README.md：
 *   https://github.com/clkouzos/MP3-LAME-Android 或自行编译 LAME + lame_jni。
 *
 * 未提供 .so 时 isAvailable() 返回 false，MusicConverter 会给出明确提示，
 * 而不是让用户面对一个静默失败。
 */
class LameJniEncoder : AudioEncoder {

    override val name = "LAME (libmp3lame.so)"

    private var loaded = false
    private var loadError: String? = null

    override fun isAvailable(): Boolean {
        if (!loaded) {
            try {
                System.loadLibrary("mp3lame")
                loaded = true
            } catch (e: UnsatisfiedLinkError) {
                loadError = e.message
            }
        }
        return loaded
    }

    override fun encode(pcm: PcmSource, out: OutputStream, bitRateKbps: Int): Boolean {
        if (!isAvailable()) {
            System.err.println("LAME 不可用: $loadError")
            return false
        }
        return try {
            val handle = lame_init_params()
            if (handle == 0L) return false
            try {
                lame_set_in_samplerate(handle, pcm.sampleRate)
                lame_set_num_channels(handle, pcm.channels)
                lame_set_bitrate(handle, bitRateKbps)
                lame_set_quality(handle, 2)
                lame_set_mode(handle, if (pcm.channels > 1) 1 else 0)

                val buf = ByteArray(16 * 1024)
                var totalIn = 0L
                while (true) {
                    val n = pcm.read(buf)
                    if (n <= 0) break
                    totalIn += n
                    val samples = n / 2 / pcm.channels
                    val left = channelOf(buf, samples, 0, pcm.channels)
                    val right = if (pcm.channels > 1) channelOf(buf, samples, 1, pcm.channels) else null
                    val wrote = lame_encode_buffer(handle, left, right, samples, buf, buf.size)
                    if (wrote > 0) out.write(buf, 0, wrote)
                }
                // 冲刷尾部
                var flushed = true
                while (flushed) {
                    val wrote = lame_encode_flush(handle, buf, buf.size)
                    if (wrote > 0) out.write(buf, 0, wrote)
                    flushed = wrote > 0
                }
                true
            } finally {
                lame_close(handle)
            }
        } catch (e: Exception) {
            System.err.println("LAME 编码异常: ${e.message}")
            false
        }
    }

    // ---- JNI 声明（对应 lame_jni.c 的标准导出符号）----

    private external fun lame_init_params(): Long
    private external fun lame_set_in_samplerate(h: Long, rate: Int)
    private external fun lame_set_num_channels(h: Long, n: Int)
    private external fun lame_set_bitrate(h: Long, kbps: Int)
    private external fun lame_set_quality(h: Long, q: Int)
    private external fun lame_set_mode(h: Long, mode: Int)
    private external fun lame_encode_buffer(
        h: Long, l: ShortArray?, r: ShortArray?,
        nsamples: Int, mp3buf: ByteArray, mp3bufsize: Int
    ): Int
    private external fun lame_encode_flush(h: Long, mp3buf: ByteArray, mp3bufsize: Int): Int
    private external fun lame_close(h: Long)

    /**
     * 从交错的 16bit PCM 中取出指定声道。
     * 采样 n 的声道 c 位于字节偏移 (n * channels + c) * 2。
     */
    private fun channelOf(
        data: ByteArray, nSamples: Int, channel: Int, channels: Int
    ): ShortArray {
        val out = ShortArray(nSamples)
        for (n in 0 until nSamples) {
            val i = (n * channels + channel) * 2
            if (i + 1 >= data.size) break
            out[n] = (data[i].toInt() or (data[i + 1].toInt() shl 8)).toShort()
        }
        return out
    }
}
